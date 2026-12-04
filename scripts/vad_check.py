"""Show live Silero confidence and smoothed volume for an input device.

Compare the numbers against the VAD thresholds (confidence 0.7, min_volume 0.6 by default).

    uv run python scripts/vad_check.py [device_index]
"""

import sys

import numpy as np
import pyaudio
from pipecat.audio.vad.silero import SileroVADAnalyzer

RATE = 16000

vad = SileroVADAnalyzer()
vad.set_sample_rate(RATE)
chunk = vad.num_frames_required()

index = int(sys.argv[1]) if len(sys.argv) > 1 else None
pa = pyaudio.PyAudio()
stream = pa.open(
    format=pyaudio.paInt16,
    channels=1,
    rate=RATE,
    input=True,
    input_device_index=index,
    frames_per_buffer=chunk,
)
print("Speak normally; Ctrl-C to stop.")
try:
    while True:
        audio = stream.read(chunk, exception_on_overflow=False)
        confidence = np.asarray(vad.voice_confidence(audio)).item()
        volume = np.asarray(vad._get_smoothed_volume(audio)).item()
        vad._prev_volume = volume
        flag = "SPEECH" if confidence >= 0.7 and volume >= 0.6 else ""
        print(f"\rconfidence {confidence:5.2f}   volume {volume:5.2f}   {flag:<6}", end="", flush=True)
except KeyboardInterrupt:
    print()
finally:
    stream.close()
    pa.terminate()
