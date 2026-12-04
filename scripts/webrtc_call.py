"""Simulated caller: speaks a WAV file to the agent over WebRTC and listens for the reply.

    uv run python scripts/webrtc_call.py question.wav [--url http://localhost:7860] [--listen 12]

Start the server first with `uv run python -m voice_agent.bot`. The WAV is padded with
silence so the agent's VAD sees the end of the utterance. Per-stage timing for the
turn is written by the server to its JSONL log; the client-side figure printed here
is a coarse cross-check from the caller's point of view.
"""

import argparse
import asyncio
import time
import wave

import httpx
import numpy as np
from aiortc import RTCPeerConnection, RTCSessionDescription
from aiortc.contrib.media import MediaPlayer

VOICED_PEAK = 500  # int16 peak that counts as the agent speaking


def utterance_end_seconds(path: str) -> float:
    """Time of the last non-silent sample: where the caller stops speaking."""
    with wave.open(path) as w:
        samples = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16)
        loud = np.flatnonzero(np.abs(samples) >= VOICED_PEAK)
        return (loud[-1] + 1) / w.getframerate() if loud.size else 0.0


async def call(path: str, url: str, listen: float) -> None:
    pc = RTCPeerConnection()
    player = MediaPlayer(path)
    pc.addTrack(player.audio)
    rx = {"frames": 0, "first_voiced": None, "voiced_frames": 0}

    @pc.on("track")
    def on_track(track):
        async def drain():
            while True:
                try:
                    frame = await track.recv()
                except Exception:
                    return
                rx["frames"] += 1
                if np.abs(frame.to_ndarray()).max() >= VOICED_PEAK:
                    rx["voiced_frames"] += 1
                    rx["first_voiced"] = rx["first_voiced"] or time.monotonic()

        asyncio.ensure_future(drain())

    await pc.setLocalDescription(await pc.createOffer())
    async with httpx.AsyncClient() as client:
        resp = await client.post(
            f"{url}/api/offer",
            json={"sdp": pc.localDescription.sdp, "type": pc.localDescription.type},
        )
        resp.raise_for_status()
        answer = resp.json()
    await pc.setRemoteDescription(RTCSessionDescription(sdp=answer["sdp"], type=answer["type"]))

    t0 = time.monotonic()
    await asyncio.sleep(listen)
    await pc.close()

    print(f"received {rx['frames']} audio frames, {rx['voiced_frames']} voiced")
    if rx["first_voiced"]:
        reply = rx["first_voiced"] - t0 - utterance_end_seconds(path)
        print(f"first voiced audio {reply * 1000:.0f} ms after the end of the utterance (coarse)")
    else:
        print("the agent produced no audible reply")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("wav")
    parser.add_argument("--url", default="http://localhost:7860")
    parser.add_argument("--listen", type=float, default=12.0, help="seconds to stay connected")
    args = parser.parse_args()
    asyncio.run(call(args.wav, args.url, args.listen))
