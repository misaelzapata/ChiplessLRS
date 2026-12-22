"""Learn which link a radio uses and store it on the board, which can then receive without a computer."""
import sys
import time

from . import capture, hopping, lora
from .follower import Follower

SEARCH_S = 120
READINGS = 10  # enough to know that the sequence found is the right one
OTA_VERSION = 3  # ExpressLRS 3.x mixes it into the checksum key


def link_uid(key, sequence_row):
    """Return bytes 2 to 5 of the binding UID. The highest bit is unknown and has no effect."""
    return (sequence_row << hopping.KEY_BITS | key) ^ OTA_VERSION


def pair(recorder, seconds=SEARCH_S):
    """Return whether the radio was found and its link stored."""
    follower = Follower(recorder, on_status=lambda text: print(text, flush=True))
    readings = follower.readings(time.monotonic() + seconds)
    if sum(1 for _, _ in zip(range(READINGS), readings)) < READINGS:
        return False
    recorder.store_uid(link_uid(*follower.link_seed()))
    return True


def main():
    port = capture.find_port()
    if not port:
        sys.exit("ESP32-C3 not found on USB")
    lora.build()
    recorder = capture.Recorder(port)
    try:
        if not pair(recorder):
            sys.exit("Radio not found. Turn it on, on battery, at 250 Hz")
    finally:
        recorder.close()
    print("Paired: the board now receives this radio by itself")


if __name__ == "__main__":
    main()
