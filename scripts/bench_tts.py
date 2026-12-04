"""Benchmark TTS time-to-first-audio for each provider, through the real pipecat services.

    uv run python scripts/bench_tts.py [provider ...] [-n 5]

Each provider runs in its own pipeline on one warm connection. The first request
is discarded: it pays the connection setup, which the agent pays once per session.
"""

import argparse
import asyncio
import statistics
import time

from pipecat.frames.frames import EndFrame, Frame, TTSAudioRawFrame, TTSSpeakFrame, TTSStoppedFrame
from pipecat.pipeline.pipeline import Pipeline
from pipecat.pipeline.runner import PipelineRunner
from pipecat.pipeline.task import PipelineTask
from pipecat.processors.frame_processor import FrameDirection, FrameProcessor

from voice_agent.services import TTS_PROVIDERS, build_tts

PHRASES = [
    "Sure, I can help with that.",
    "It depends on the season, but spring is usually lovely.",
    "Two plus two is four.",
    "That sounds like a great idea, let's try it.",
    "I'm not certain, but I can look into it for you.",
    "Of course, give me a moment.",
]


class Timer(FrameProcessor):
    """Records time to first audio per request, and signals when each finishes."""

    def __init__(self):
        super().__init__()
        self.sent_at = 0.0
        self.first_audio: list[float] = []
        self._got_first = False
        self.done = asyncio.Event()

    def start_request(self) -> None:
        self.sent_at = time.perf_counter()
        self._got_first = False
        self.done.clear()

    async def process_frame(self, frame: Frame, direction: FrameDirection):
        await super().process_frame(frame, direction)
        if isinstance(frame, TTSAudioRawFrame) and not self._got_first:
            self._got_first = True
            self.first_audio.append((time.perf_counter() - self.sent_at) * 1000)
        elif isinstance(frame, TTSStoppedFrame):
            self.done.set()
        await self.push_frame(frame, direction)


async def bench(provider: str, n: int) -> list[float]:
    timer = Timer()
    task = PipelineTask(Pipeline([build_tts(provider), timer]))

    async def drive():
        await asyncio.sleep(1.5)  # let the service connect
        for i in range(n + 1):
            timer.start_request()
            await task.queue_frame(TTSSpeakFrame(PHRASES[i % len(PHRASES)]))
            await asyncio.wait_for(timer.done.wait(), 20)
            await asyncio.sleep(0.5)
        await task.queue_frame(EndFrame())

    driver = asyncio.create_task(drive())
    await PipelineRunner().run(task)
    await driver
    return timer.first_audio[1:]  # drop the warm-up request


async def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("providers", nargs="*", default=list(TTS_PROVIDERS))
    parser.add_argument("-n", type=int, default=5, help="measured requests per provider")
    args = parser.parse_args()

    print(f"{'provider':<10} {'n':>3} {'p50':>7} {'min':>7} {'max':>7}   (ms to first audio)")
    for provider in args.providers:
        try:
            samples = await bench(provider, args.n)
        except Exception as e:  # a provider may be unavailable on the account
            print(f"{provider:<10} failed: {type(e).__name__}: {e}")
            continue
        if not samples:
            print(f"{provider:<10} no audio received")
            continue
        print(
            f"{provider:<10} {len(samples):>3} {statistics.median(samples):>7.0f} "
            f"{min(samples):>7.0f} {max(samples):>7.0f}"
        )


if __name__ == "__main__":
    asyncio.run(main())
