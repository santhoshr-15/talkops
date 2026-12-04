"""Barge-in, end to end: the caller interrupts the agent mid-reply over the telephony path.

Opt-in because it spends hosted-API quota and needs macOS speech synthesis for test audio:

    RUN_INTEGRATION=1 uv run pytest tests/integration -s

The server runs as a subprocess with Flux STT (reliable turn boundaries on 8 kHz) and a
system prompt that makes the agent talk long enough to interrupt.
"""

import asyncio
import json
import os
import re
import shutil
import subprocess
import sys
import time

import httpx
import pytest

from voice_agent.simcall import PhoneCall, load_ulaw

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(not os.getenv("RUN_INTEGRATION"), reason="set RUN_INTEGRATION=1 to run"),
    pytest.mark.skipif(not shutil.which("say"), reason="needs macOS `say` for test audio"),
]

PORT = 7871
LONG_PROMPT = (
    "You are a voice assistant in a spoken conversation. Always answer at length, in at least "
    "eight full sentences, in plain spoken language with no markdown, lists, or emoji."
)
QUESTION = "Tell me about the history of Portugal."
INTERRUPTION = "Stop. Forget that. What is two plus two? Please answer quickly."


def synthesize(text: str, directory) -> str:
    aiff, wav = directory / "say.aiff", directory / f"{abs(hash(text))}.wav"
    subprocess.run(["say", "-o", str(aiff), text], check=True)
    subprocess.run(["afconvert", "-f", "WAVE", "-d", "LEI16@48000", "-c", "1", str(aiff), str(wav)], check=True)
    return str(wav)


@pytest.fixture
def server(tmp_path):
    log_dir = tmp_path / "logs"
    env = {
        **os.environ,
        "STT_MODE": "flux",
        "SYSTEM_PROMPT": LONG_PROMPT,
        "LOG_DIR": str(log_dir),
        "EXPERIMENT": "barge-in-test",
    }
    # SERVER_LOG=<path> keeps the server's output for debugging a failure.
    sink = open(os.environ["SERVER_LOG"], "w") if os.getenv("SERVER_LOG") else subprocess.DEVNULL
    proc = subprocess.Popen(
        [sys.executable, "-m", "voice_agent.bot", "--port", str(PORT)],
        env=env,
        stdout=sink,
        stderr=subprocess.STDOUT if sink is not subprocess.DEVNULL else subprocess.DEVNULL,
    )
    try:
        for _ in range(60):
            try:
                if httpx.get(f"http://localhost:{PORT}/status", timeout=1).status_code == 200:
                    break
            except httpx.HTTPError:
                time.sleep(0.5)
        else:
            pytest.fail("server did not start")
        yield log_dir
    finally:
        proc.kill()
        proc.wait()


def turns(log_dir) -> list[dict]:
    return [json.loads(line) for f in sorted(log_dir.glob("*.jsonl")) for line in f.read_text().splitlines()]


def test_caller_can_interrupt_the_agent(server, tmp_path):
    question, speech_end_q = asyncio.run(load_ulaw(synthesize(QUESTION, tmp_path)))
    interruption, interruption_end = asyncio.run(load_ulaw(synthesize(INTERRUPTION, tmp_path)))
    del speech_end_q

    async def scenario():
        async with PhoneCall(f"ws://localhost:{PORT}/ws") as phone:
            await phone.say(question)
            deadline = time.monotonic() + 30
            while not any(v for _, v in phone.rx.frames):
                assert time.monotonic() < deadline, "the agent never started speaking"
                await asyncio.sleep(0.05)
            await asyncio.sleep(2.5)  # let the agent get well into its answer
            barge_in = await phone.say(interruption)
            await asyncio.sleep(14)  # the rest of the interruption, then the agent's new reply
            return phone.rx, barge_in

    rx, barge_in = asyncio.run(scenario())
    time.sleep(2)  # hanging up ends the pipeline, which closes and logs any turn still open
    interruption_ends = barge_in + interruption_end
    first_speech = next(t for t, v in rx.frames if v)

    # The agent really was mid-answer when the caller cut in.
    assert rx.voiced_between(first_speech, barge_in) >= 50, "agent was not speaking before barge-in"

    # It told the carrier to drop buffered audio, and went quiet while the caller kept talking.
    assert any(barge_in <= t < barge_in + 2.0 for t in rx.clears), "no clear event after barge-in"
    assert rx.voiced_between(barge_in + 1.5, interruption_ends) == 0, "agent kept talking over the caller"

    # It then answered the new question.
    assert rx.first_voiced_after(interruption_ends) is not None, "no reply to the interruption"

    # The latency log agrees: first turn interrupted, a later turn answered the new question.
    logged = turns(server)
    assert any(t["interrupted"] for t in logged), f"no interrupted turn in {logged}"
    answered = [t for t in logged if t["complete"] and re.search(r"two plus two|2 ?\+ ?2", t["user_text"], re.I)]
    assert answered, "no turn answered the interruption:\n" + "\n".join(json.dumps(t) for t in logged)
