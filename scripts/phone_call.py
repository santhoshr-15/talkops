"""Simulated phone call: a Twilio-style media stream client for the telephony endpoint.

    uv run python scripts/phone_call.py question.wav [--url ws://localhost:7860/ws] [--listen 12]

Speaks the Twilio Media Streams protocol: a `connected` and a `start` message, then a
continuous stream of 20 ms frames of base64 8 kHz mu-law, paced in real time. The WAV is
converted to 8 kHz mu-law the way the phone network would deliver it. Replies come back as
mu-law media events. Start the server first with `uv run python -m voice_agent.bot`.
"""

import argparse
import asyncio
import time

from voice_agent.simcall import PhoneCall, load_ulaw


async def call(path: str, url: str, listen: float) -> None:
    ulaw, speech_end = await load_ulaw(path)
    async with PhoneCall(url) as phone:
        started = await phone.say(ulaw)
        await asyncio.sleep(max(0.0, listen - (time.monotonic() - started)))

    rx = phone.rx
    voiced = sum(1 for _, v in rx.frames if v)
    print(f"received {len(rx.frames)} media frames, {voiced} voiced, {len(rx.clears)} clear events")
    first = rx.first_voiced_after(started)
    if first:
        print(f"first voiced audio {(first - started - speech_end) * 1000:.0f} ms after the end of the utterance (on the wire)")
    else:
        print("the agent produced no audible reply")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("wav")
    parser.add_argument("--url", default="ws://localhost:7860/ws")
    parser.add_argument("--listen", type=float, default=12.0, help="seconds to stay on the call")
    args = parser.parse_args()
    asyncio.run(call(args.wav, args.url, args.listen))
