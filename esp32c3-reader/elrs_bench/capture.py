"""Timed recordings from an ESP32-C3 running the firmware described in firmware/."""
import time

import numpy as np
import serial
from serial.tools import list_ports

ESPRESSIF_VENDOR = 0x303A
# Keeps the channel away from the receiver's own artefact at the tuned frequency. Negative because
# the board's samples are mirrored: the channel is 3.4 MHz above the tuned frequency.
CHANNEL_OFFSET_TENTHS = -34
CLOCK_RANGE = 1 << 32
LATE_LIMIT_US = 40
LATE_STEP_US = 1000
EARLY_STEP_US = 40
MIN_MARGIN_US, MAX_MARGIN_US = 5000, 80000


def find_port():
    return next((p.device for p in list_ports.comports() if p.vid == ESPRESSIF_VENDOR), None)


class Recorder:
    def __init__(self, port):
        self.port = serial.Serial(port, 115200, timeout=0.3, exclusive=True)
        time.sleep(0.3)
        self._drain()
        self.port.write(b"\n")
        self._drain()
        self._clock = None
        self._margin_us = 15000

    def _drain(self):
        while self.port.read(65536):
            pass

    def _unwrap(self, low_bits):
        """Extend the board's 32-bit microsecond counter."""
        if self._clock is None:
            self._clock = low_bits
        self._clock += (low_bits - self._clock + CLOCK_RANGE // 2) % CLOCK_RANGE - CLOCK_RANGE // 2
        return self._clock

    def _record(self, name, *arguments, when_us):
        when = max(1, int(when_us) % CLOCK_RANGE) if when_us else 0
        self.port.write(" ".join(map(str, (name, *arguments, when))).encode() + b"\n")
        header = self.port.readline().split()
        if len(header) != 3 or header[0] != name.encode():
            self._drain()
            return None
        start, size = self._unwrap(int(header[1])), 2 * int(header[2])
        self._seen = start, time.monotonic()
        if when_us:
            self._adjust_margin(late_us=(start - when + CLOCK_RANGE // 2) % CLOCK_RANGE - CLOCK_RANGE // 2)
        raw = self.port.read(size)
        return (start, np.frombuffer(raw, np.int8)) if size and len(raw) == size else None

    def _adjust_margin(self, late_us):
        """Leave just enough time for the board to receive a command and retune."""
        change = LATE_STEP_US if late_us > LATE_LIMIT_US else -EARLY_STEP_US
        self._margin_us = min(MAX_MARGIN_US, max(MIN_MARGIN_US, self._margin_us + change))

    def earliest_us(self):
        """Return the soonest board time for which a recording can still be requested."""
        start, seen = self._seen
        return start + (time.monotonic() - seen) * 1e6 + self._margin_us

    def wide(self, tuned_mhz, when_us=0):
        """Return (start us, IQ) with 16 MHz around a frequency."""
        return self._record("HOPWIDE", tuned_mhz, when_us=when_us)

    def channel(self, channel, when_us=0):
        """Return (start us, IQ) with a single ELRS channel."""
        return self._record("HOP", 2397 + channel, CHANNEL_OFFSET_TENTHS, when_us=when_us)

    def store_uid(self, uid):
        """Store bytes 2 to 5 of a binding UID on the board."""
        self.port.write(b"ELRSUID %08x\n" % uid)
        if (answer := self.port.readline().strip()) != b"OK":
            raise OSError(f"the board answered {answer!r}")

    def close(self):
        self.port.close()
