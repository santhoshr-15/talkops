"""Simulated Twilio media-stream caller, shared by the phone-call script and the integration tests.

The caller sends a continuous 20 ms mu-law stream: silence by default, with utterances
spliced in when `say` is called. A real phone line never goes quiet on the wire, and the
agent's VAD needs that stream to see the end of an utterance. Everything the agent sends
back is timestamped so tests can reason about when it was talking.
"""

import asyncio
import base64
import json
import time
import wave
from dataclasses import dataclass, field

import numpy as np
import websockets
from pipecat.audio.utils import create_stream_resampler, pcm_to_ulaw, ulaw_to_pcm

WIRE_RATE = 8000
FRAME_BYTES = 160  # 20 ms of 8 kHz mu-law
FRAME_SECS = 0.02
SILENCE = b"\xff"  # mu-law zero
VOICED_PEAK = 500  # int16 peak that counts as speech
STREAM_SID = "MZ00000000000000000000000000000000"
CALL_SID = "CA00000000000000000000000000000000"


@dataclass
class Rx:
    """What the agent sent back: (monotonic time, voiced) per media frame, and clear events."""

    frames: list[tuple[float, bool]] = field(default_factory=list)
    clears: list[float] = field(default_factory=list)

    def voiced_between(self, start: float, end: float) -> int:
        return sum(1 for t, voiced in self.frames if voiced and start <= t < end)

    def first_voiced_after(self, start: float) -> float | None:
        return next((t for t, voiced in self.frames if voiced and t >= start), None)


async def load_ulaw(path: str) -> tuple[bytes, float]:
    """Read a WAV and return (8 kHz mu-law bytes, seconds until the speech ends)."""
    with wave.open(path) as w:
        rate, pcm = w.getframerate(), w.readframes(w.getnframes())
    samples = np.frombuffer(pcm, dtype=np.int16)
    loud = np.flatnonzero(np.abs(samples) >= VOICED_PEAK)
    speech_end = (loud[-1] + 1) / rate if loud.size else 0.0
    return await pcm_to_ulaw(pcm, rate, WIRE_RATE, create_stream_resampler()), speech_end


class PhoneCall:
    def __init__(self, url: str = "ws://localhost:7860/ws"):
        self._url = url
        self.rx = Rx()
        self._queue: asyncio.Queue[tuple[bytes, asyncio.Future]] = asyncio.Queue()
        self._tasks: list[asyncio.Task] = []

    async def __aenter__(self) -> "PhoneCall":
        self._ws = await websockets.connect(self._url)
        await self._ws.send(json.dumps({"event": "connected", "protocol": "Call", "version": "1.0.0"}))
        await self._ws.send(
            json.dumps(
                {
                    "event": "start",
                    "sequenceNumber": "1",
                    "streamSid": STREAM_SID,
                    "start": {
                        "streamSid": STREAM_SID,
                        "callSid": CALL_SID,
                        "accountSid": "AC00000000000000000000000000000000",
                        "tracks": ["inbound"],
                        "mediaFormat": {"encoding": "audio/x-mulaw", "sampleRate": 8000, "channels": 1},
                        "customParameters": {},
                    },
                }
            )
        )
        self._tasks = [asyncio.create_task(self._send_loop()), asyncio.create_task(self._receive_loop())]
        return self

    async def __aexit__(self, *exc) -> None:
        for task in self._tasks:
            task.cancel()
        await self._ws.close()

    def say(self, ulaw: bytes) -> "asyncio.Future[float]":
        """Queue an utterance. The future resolves to the time its first frame went out."""
        started: asyncio.Future[float] = asyncio.get_running_loop().create_future()
        self._queue.put_nowait((ulaw, started))
        return started

    async def _send_loop(self) -> None:
        start, tick = time.monotonic(), 0
        pending = bytearray()
        announce: asyncio.Future | None = None
        while True:
            await asyncio.sleep(max(0.0, start + tick * FRAME_SECS - time.monotonic()))
            if not pending and not self._queue.empty():
                data, announce = self._queue.get_nowait()
                pending.extend(data)
            if pending:
                chunk = bytes(pending[:FRAME_BYTES]).ljust(FRAME_BYTES, SILENCE)
                del pending[:FRAME_BYTES]
                if announce and not announce.done():
                    announce.set_result(time.monotonic())
            else:
                chunk = SILENCE * FRAME_BYTES
            await self._ws.send(
                json.dumps(
                    {
                        "event": "media",
                        "streamSid": STREAM_SID,
                        "media": {
                            "track": "inbound",
                            "chunk": str(tick + 1),
                            "timestamp": str(tick * 20),
                            "payload": base64.b64encode(chunk).decode(),
                        },
                    }
                )
            )
            tick += 1

    async def _receive_loop(self) -> None:
        resampler = create_stream_resampler()
        async for message in self._ws:
            event = json.loads(message)
            now = time.monotonic()
            if event.get("event") == "media":
                pcm = await ulaw_to_pcm(
                    base64.b64decode(event["media"]["payload"]), WIRE_RATE, WIRE_RATE, resampler
                )
                voiced = bool(np.abs(np.frombuffer(pcm, dtype=np.int16)).max() >= VOICED_PEAK)
                self.rx.frames.append((now, voiced))
            elif event.get("event") == "clear":
                self.rx.clears.append(now)
