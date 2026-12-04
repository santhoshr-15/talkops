"""Builds the pipecat pipeline: mic -> STT -> LLM -> TTS -> speaker."""

import time
from collections.abc import Callable

from pipecat.audio.vad.silero import SileroVADAnalyzer
from pipecat.audio.vad.vad_analyzer import VADParams
from pipecat.frames.frames import TTSStartedFrame, UserStartedSpeakingFrame, UserStoppedSpeakingFrame
from pipecat.observers.loggers.debug_log_observer import DebugLogObserver
from pipecat.observers.loggers.transcription_log_observer import TranscriptionLogObserver
from pipecat.pipeline.pipeline import Pipeline
from pipecat.pipeline.task import PipelineParams, PipelineTask
from pipecat.processors.aggregators.llm_context import LLMContext
from pipecat.processors.aggregators.llm_response_universal import (
    LLMContextAggregatorPair,
    LLMUserAggregatorParams,
)
from pipecat.transports.base_transport import BaseTransport
from pipecat.turns.user_stop import SpeechTimeoutUserTurnStopStrategy
from pipecat.turns.user_turn_strategies import UserTurnStrategies

from voice_agent import config
from voice_agent.booking_db import BookingDB
from voice_agent.events import emit_event
from voice_agent.metrics.observer import TurnLatencyObserver
from voice_agent.rag import HybridKnowledgeBase, RAGContextProcessor
from voice_agent.services import build_llm, build_stt, build_tts
from voice_agent.tools import BOOKING_TOOLS_SCHEMA, PolicyFirewall


def _turn_strategies() -> UserTurnStrategies | None:
    if config.STT_MODE != "nova":
        return None  # the STT service recommends its own strategies; pipecat applies them
    if config.TURN_STOP == "smart_turn":
        return None  # pipecat's default: Smart Turn v3 end-of-turn model
    if config.TURN_STOP == "speech_timeout":
        return UserTurnStrategies(
            stop=[SpeechTimeoutUserTurnStopStrategy(user_speech_timeout=config.USER_SPEECH_TIMEOUT)]
        )
    raise ValueError(f"TURN_STOP must be 'smart_turn' or 'speech_timeout', got {config.TURN_STOP!r}")


def _output_latency(transport: BaseTransport) -> Callable[[], float]:
    """Seconds of latency PortAudio reports for the output stream (0 if unavailable)."""

    def read() -> float:
        stream = getattr(transport.output(), "_out_stream", None)
        return stream.get_output_latency() if stream else 0.0

    return read


def build_task(transport: BaseTransport, audio_rate: int | None = None) -> PipelineTask:
    """Build the pipeline task. `audio_rate` fixes both pipeline sample rates (8000 for telephony)."""
    rates = {} if audio_rate is None else {"audio_in_sample_rate": audio_rate, "audio_out_sample_rate": audio_rate}
    stt = build_stt(config.STT_MODE)
    firewall = PolicyFirewall(BookingDB(config.BOOKING_DB_PATH))
    llm = build_llm(firewall=firewall)
    tts = build_tts(config.TTS_PROVIDER)
    rag = RAGContextProcessor(
        HybridKnowledgeBase(config.KNOWLEDGE_DIR),
        top_k=3,
        firewall=firewall,
        on_retrieve=lambda q, chunks: emit_event(
            "rag_citations",
            {
                "query": q,
                "citations": [
                    {
                        "source": c.source,
                        "section": c.section,
                        "snippet": c.text[:160],
                        "text": c.text,
                        "score": round(c.score, 3),
                    }
                    for c in chunks
                ],
            },
        ),
    )

    context = LLMContext(
        [{"role": "system", "content": config.SYSTEM_PROMPT}],
        tools=BOOKING_TOOLS_SCHEMA,
    )
    aggregators = LLMContextAggregatorPair(
        context,
        user_params=LLMUserAggregatorParams(
            vad_analyzer=SileroVADAnalyzer(params=VADParams(stop_secs=config.VAD_STOP_SECS)),
            user_turn_strategies=_turn_strategies(),
        ),
    )

    pipeline = Pipeline(
        [
            transport.input(),
            stt,
            aggregators.user(),
            rag,
            llm,
            tts,
            transport.output(),
            aggregators.assistant(),
        ]
    )
    return PipelineTask(
        pipeline,
        observers=[
            TurnLatencyObserver(
                config.LOG_DIR / f"turns-{time.strftime('%Y%m%d-%H%M%S')}.jsonl",
                label=config.EXPERIMENT,
                output_latency=_output_latency(transport),
                settings={
                    "stt": config.STT_MODE,
                    "llm": f"{config.LLM_PROVIDER}:{config.LLM_NAME}",
                    "tts": config.TTS_PROVIDER,
                    "turn_stop": config.TURN_STOP if config.STT_MODE == "nova" else "service",
                    "vad_stop_secs": config.VAD_STOP_SECS,
                },
            ),
            TranscriptionLogObserver(),
            DebugLogObserver(
                frame_types=(UserStartedSpeakingFrame, UserStoppedSpeakingFrame, TTSStartedFrame)
            ),
        ],
        params=PipelineParams(
            enable_metrics=True,
            enable_usage_metrics=True,
            allow_interruptions=True,
            **rates,
        ),
    )
