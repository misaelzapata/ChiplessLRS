"""Show the stick and switch positions a radio is transmitting, live, as heard by the ESP32-C3."""
import argparse
import sys
import time

from . import capture, lora
from .follower import Follower

NAMES = ("roll", "pitch", "throttle", "yaw")
SWITCH_NAMES = ("SA", "SB", "SC", "SD")
BAR_WIDTH = 11
LOW_US, SPAN_US = 988, 1024


def bar(value):
    position = round((value - LOW_US) / SPAN_US * (BAR_WIDTH - 1))
    return "".join("#" if i == position else "-" for i in range(BAR_WIDTH))


def line(reading, rate):
    sticks = "  ".join(f"{name} {value:4d} [{bar(value)}]" for name, value in zip(NAMES, reading.sticks))
    switches = " ".join(f"{name} {value or '----'}" for name, value in zip(SWITCH_NAMES, reading.switches))
    return f"{sticks}  {switches}  {rate:3.0f}/s"


def run(seconds):
    port = capture.find_port()
    if not port:
        sys.exit("ESP32-C3 not found on USB")
    lora.build()
    live = sys.stdout.isatty()
    recorder = capture.Recorder(port)
    follower = Follower(recorder, on_status=lambda text: print(("\n" if live else "") + text, flush=True))
    times = []
    try:
        for reading in follower.readings(time.monotonic() + seconds):
            now = time.monotonic()
            times = [t for t in times if now - t < 1] + [now]
            print(line(reading, len(times)), end="\r" if live else "\n", flush=True)
    finally:
        recorder.close()
    print(f"\n{follower.received} of {follower.requested} packets received")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seconds", type=float, default=float("inf"))
    try:
        run(parser.parse_args().seconds)
    except KeyboardInterrupt:
        print()


if __name__ == "__main__":
    main()
