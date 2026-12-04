"""Entrypoint: talk to the agent over the local mic and speakers."""

import asyncio

from pipecat.pipeline.runner import PipelineRunner
from pipecat.transports.local.audio import LocalAudioTransport, LocalAudioTransportParams

from voice_agent import config
from voice_agent.pipeline import build_task


async def run() -> None:
    transport = LocalAudioTransport(
        LocalAudioTransportParams(
            audio_in_enabled=True,
            audio_out_enabled=True,
            input_device_index=config.INPUT_DEVICE_INDEX,
            output_device_index=config.OUTPUT_DEVICE_INDEX,
        )
    )
    task = build_task(transport)
    await PipelineRunner().run(task)


def main() -> None:
    asyncio.run(run())


if __name__ == "__main__":
    main()
