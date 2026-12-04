import asyncio
import json

from pipecat.frames.frames import (
    BotStartedSpeakingFrame,
    BotStoppedSpeakingFrame,
    InterruptionFrame,
    LLMContextFrame,
    LLMFullResponseEndFrame,
    LLMTextFrame,
    TranscriptionFrame,
    TTSAudioRawFrame,
    TTSStoppedFrame,
    UserStoppedSpeakingFrame,
    VADUserStoppedSpeakingFrame,
)
from pipecat.observers.base_observer import FramePushed
from pipecat.processors.aggregators.llm_context import LLMContext
from pipecat.processors.frame_processor import FrameDirection

from voice_agent.metrics.observer import TurnLatencyObserver

DOWN, UP = FrameDirection.DOWNSTREAM, FrameDirection.UPSTREAM


def push(observer, frame, t_ms, direction=DOWN):
    data = FramePushed(
        source=None,
        destination=None,
        frame=frame,
        direction=direction,
        timestamp=int(t_ms * 1_000_000),
    )
    return observer.on_push_frame(data)


def vad_stop():
    return VADUserStoppedSpeakingFrame(stop_secs=0.2)


def transcript(text):
    return TranscriptionFrame(text=text, user_id="u", timestamp="")


def llm_request(speculation=False):
    return LLMContextFrame(context=LLMContext([]), speculation=speculation)


def audio():
    return TTSAudioRawFrame(audio=b"\x00\x00", sample_rate=24000, num_channels=1)


async def finish_response(obs, t_ms):
    """The LLM and TTS finish, then the bot falls silent."""
    await push(obs, LLMFullResponseEndFrame(), t_ms)
    await push(obs, TTSStoppedFrame(), t_ms + 50)
    await push(obs, BotStoppedSpeakingFrame(), t_ms + 100)


def read(path):
    return [json.loads(line) for line in path.read_text().splitlines()]


def test_complete_turn_records_each_boundary(tmp_path):
    path = tmp_path / "turns.jsonl"

    async def run():
        obs = TurnLatencyObserver(path, output_latency=lambda: 0.02)
        await push(obs, transcript("hello there"), 1000)
        await push(obs, vad_stop(), 1200)  # speech ended at 1000
        await push(obs, llm_request(), 1300)
        await push(obs, UserStoppedSpeakingFrame(), 1301)
        await push(obs, LLMTextFrame(text="Hi"), 1500)
        await push(obs, audio(), 1700)
        await push(obs, BotStartedSpeakingFrame(), 1750)
        await finish_response(obs, 2000)

    asyncio.run(run())
    (turn,) = read(path)
    assert turn["complete"] and not turn["interrupted"]
    assert turn["user_text"] == "hello there"
    assert turn["output_latency_ms"] == 20.0
    assert turn["ms"] == {
        "stt": 0.0,
        "turn_wait": 300.0,
        "llm_ttft": 200.0,
        "tts_ttfb": 200.0,
        "handoff": 50.0,
        "device": 20.0,
        "total": 770.0,
    }


def test_barge_in_marks_the_unfinished_turn_interrupted(tmp_path):
    path = tmp_path / "turns.jsonl"

    async def run():
        obs = TurnLatencyObserver(path)
        await push(obs, transcript("tell me a story"), 1100)
        await push(obs, vad_stop(), 1200)
        await push(obs, llm_request(), 1250)
        await push(obs, UserStoppedSpeakingFrame(), 1251)
        await push(obs, LLMTextFrame(text="Once"), 1300)
        await push(obs, audio(), 1500)
        await push(obs, BotStartedSpeakingFrame(), 1550)
        await push(obs, InterruptionFrame(), 2500)  # the user starts talking; the reply is unfinished

    asyncio.run(run())
    (turn,) = read(path)
    assert turn["interrupted"] and turn["complete"]
    assert turn["ms"]["total"] == 550.0


def test_a_pause_between_sentences_does_not_end_the_turn(tmp_path):
    path = tmp_path / "turns.jsonl"

    async def run():
        obs = TurnLatencyObserver(path)
        await push(obs, vad_stop(), 1000)
        await push(obs, llm_request(), 1100)
        await push(obs, UserStoppedSpeakingFrame(), 1101)
        await push(obs, LLMTextFrame(text="One."), 1200)
        await push(obs, audio(), 1300)
        await push(obs, BotStartedSpeakingFrame(), 1310)
        await push(obs, BotStoppedSpeakingFrame(), 2000)  # gap while the LLM is still talking
        await push(obs, BotStartedSpeakingFrame(), 2400)
        await push(obs, InterruptionFrame(), 3000)

    asyncio.run(run())
    (turn,) = read(path)
    assert turn["interrupted"]


def test_a_vad_stop_inside_the_users_utterance_is_not_a_turn(tmp_path):
    """Reproduces the barge-in bug: a mid-utterance pause must not close the bot's turn."""
    path = tmp_path / "turns.jsonl"

    async def run():
        obs = TurnLatencyObserver(path)
        await push(obs, vad_stop(), 1000)
        await push(obs, llm_request(), 1100)
        await push(obs, UserStoppedSpeakingFrame(), 1101)
        await push(obs, LLMTextFrame(text="Long answer"), 1200)
        await push(obs, audio(), 1300)
        await push(obs, BotStartedSpeakingFrame(), 1310)
        # The caller cuts in with "Stop. Forget that. ...": a VAD stop after "Stop.",
        # then the turn-taking service announces the interruption.
        await push(obs, vad_stop(), 4000)
        await push(obs, InterruptionFrame(), 4300)
        await push(obs, vad_stop(), 6000)  # another pause, before the reply to the interruption
        await push(obs, transcript("what is two plus two"), 7000)
        await push(obs, llm_request(), 7001)
        await push(obs, UserStoppedSpeakingFrame(), 7002)
        await push(obs, LLMTextFrame(text="Four."), 7100)
        await push(obs, audio(), 7200)
        await push(obs, BotStartedSpeakingFrame(), 7210)
        await finish_response(obs, 7500)

    asyncio.run(run())
    first, second = read(path)
    assert first["interrupted"] and first["complete"]
    assert not second["interrupted"] and second["complete"]
    assert second["user_text"] == "what is two plus two"


def test_a_new_user_turn_after_a_finished_reply_is_not_an_interruption(tmp_path):
    path = tmp_path / "turns.jsonl"

    async def run():
        obs = TurnLatencyObserver(path)
        await push(obs, vad_stop(), 1000)
        await push(obs, llm_request(), 1100)
        await push(obs, UserStoppedSpeakingFrame(), 1101)
        await push(obs, LLMTextFrame(text="Hi"), 1200)
        await push(obs, audio(), 1300)
        await push(obs, BotStartedSpeakingFrame(), 1310)
        await finish_response(obs, 2000)  # the turn is closed here
        await push(obs, InterruptionFrame(), 9000)  # broadcast at the start of every user turn

    asyncio.run(run())
    (turn,) = read(path)
    assert not turn["interrupted"]


def test_turn_without_a_response_is_incomplete(tmp_path):
    path = tmp_path / "turns.jsonl"

    async def run():
        obs = TurnLatencyObserver(path)
        await push(obs, UserStoppedSpeakingFrame(), 1000)
        await push(obs, UserStoppedSpeakingFrame(), 5000)

    asyncio.run(run())
    (turn,) = read(path)
    assert not turn["complete"] and not turn["interrupted"]
    assert "total" not in turn["ms"]


def test_upstream_broadcast_copies_do_not_open_a_second_turn(tmp_path):
    path = tmp_path / "turns.jsonl"

    async def run():
        obs = TurnLatencyObserver(path)
        await push(obs, vad_stop(), 1000)
        await push(obs, vad_stop(), 1000, UP)
        await push(obs, llm_request(), 1100)
        await push(obs, UserStoppedSpeakingFrame(), 1101)
        await push(obs, UserStoppedSpeakingFrame(), 1101, UP)
        await push(obs, transcript("hi"), 1050)
        await push(obs, LLMTextFrame(text="Hello"), 1300)
        await push(obs, audio(), 1400)
        await push(obs, BotStartedSpeakingFrame(), 1450)
        await finish_response(obs, 2000)

    asyncio.run(run())
    (turn,) = read(path)
    assert turn["complete"] and turn["ms"]["total"] == 650.0


def test_kept_speculation_requests_llm_before_the_committed_transcript(tmp_path):
    path = tmp_path / "turns.jsonl"

    async def run():
        obs = TurnLatencyObserver(path)
        await push(obs, vad_stop(), 1000)
        await push(obs, llm_request(speculation=True), 1100)
        await push(obs, transcript("hi there"), 1300)
        await push(obs, UserStoppedSpeakingFrame(), 1320)
        await push(obs, LLMTextFrame(text="Hello"), 1350)
        await push(obs, audio(), 1450)
        await push(obs, BotStartedSpeakingFrame(), 1500)
        await finish_response(obs, 2500)

    asyncio.run(run())
    (turn,) = read(path)
    assert turn["speculative"] and not turn["eager_missed"]
    assert turn["ms"]["turn_wait"] == -200.0  # request preceded the committed transcript
    assert turn["ms"]["llm_ttft"] == 250.0


def test_discarded_speculation_counts_the_second_request(tmp_path):
    path = tmp_path / "turns.jsonl"

    async def run():
        obs = TurnLatencyObserver(path)
        await push(obs, vad_stop(), 1000)
        await push(obs, llm_request(speculation=True), 1100)
        await push(obs, transcript("hi there friend"), 1300)
        await push(obs, llm_request(), 1320)
        await push(obs, UserStoppedSpeakingFrame(), 1321)
        await push(obs, LLMTextFrame(text="Hello"), 1500)
        await push(obs, audio(), 1600)
        await push(obs, BotStartedSpeakingFrame(), 1650)
        await finish_response(obs, 2500)

    asyncio.run(run())
    (turn,) = read(path)
    assert turn["speculative"] and turn["eager_missed"]
    assert turn["ms"]["turn_wait"] == 20.0
    assert turn["ms"]["llm_ttft"] == 180.0
