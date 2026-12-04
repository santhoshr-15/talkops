"""List audio devices, or show a live input level meter for one.

    uv run python scripts/audio_devices.py          # list devices
    uv run python scripts/audio_devices.py 3        # meter for device index 3
"""

import array
import sys

import pyaudio

RATE = 16000
CHUNK = 1024


def list_devices(p: pyaudio.PyAudio) -> None:
    default_in = p.get_default_input_device_info()["index"]
    default_out = p.get_default_output_device_info()["index"]
    for i in range(p.get_device_count()):
        d = p.get_device_info_by_index(i)
        flags = ("in-default " if i == default_in else "") + ("out-default" if i == default_out else "")
        print(
            f"{i:>2}  {d['name']:<32} in={d['maxInputChannels']:<3} "
            f"out={d['maxOutputChannels']:<3} {int(d['defaultSampleRate'])} Hz  {flags}"
        )


def meter(p: pyaudio.PyAudio, index: int) -> None:
    stream = p.open(
        format=pyaudio.paInt16,
        channels=1,
        rate=RATE,
        input=True,
        input_device_index=index,
        frames_per_buffer=CHUNK,
    )
    print(f"Metering input device {index}. Speak; Ctrl-C to stop.")
    try:
        while True:
            samples = array.array("h", stream.read(CHUNK, exception_on_overflow=False))
            peak = max(map(abs, samples)) / 32768
            print(f"\r{'#' * int(peak * 60):<60} {peak:6.3f}", end="", flush=True)
    except KeyboardInterrupt:
        print()
    finally:
        stream.close()


if __name__ == "__main__":
    pa = pyaudio.PyAudio()
    try:
        if len(sys.argv) > 1:
            meter(pa, int(sys.argv[1]))
        else:
            list_devices(pa)
    finally:
        pa.terminate()
