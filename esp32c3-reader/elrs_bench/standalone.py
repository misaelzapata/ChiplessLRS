"""Readings from an ESP32-C3 that receives and decodes the radio by itself (firmware/standalone/)."""
import threading
import time

import serial

from . import packets
from .follower import SWITCH_COUNT, Reading

RUN_S = 3600
LOW_VOLTAGE = "BOOT 9"  # ESP_RST_BROWNOUT
UNKNOWN_CHECKSUM = b"\0"  # the board does not send it, because it identifies the link


def parse(line):
    """Return the Reading in a line such as "P <us> <counter> <hop> <9 channels> <6 bytes>", or None."""
    words = line.split()
    if len(words) != 14 or words[0] != "P":
        return None
    try:
        time_us, counter, _, *channels = map(int, words[1:13])
        data = UNKNOWN_CHECKSUM + bytes.fromhex(words[13]) + UNKNOWN_CHECKSUM
    except ValueError:
        return None
    if len(data) != 8:
        return None
    known = counter >= 0
    first, *others = channels[4:4 + SWITCH_COUNT]
    switches = (first, *(value if known and value else None for value in others))
    turn = packets.switch_index(counter) if known else None
    return Reading(time_us, 0, tuple(channels[:4]), switches, max(counter, 0), turn, 0, data, None)


class StandaloneReceiver:
    def __init__(self, port):
        self.port = serial.Serial(port, 115200, timeout=0.2, exclusive=True)
        self.received = 0
        self.low_voltage_at = None  # when the board last restarted because its supply dropped
        self.pairing = False
        self._pair_wanted = threading.Event()

    def pair(self):
        """Ask the board to learn the link of the radio that is on. Its BOOT button does the same."""
        self._pair_wanted.set()

    def readings(self, stopped=lambda: False):
        """Yield readings until asked to stop. The board looks for the radio again whenever it is lost."""
        self.port.reset_input_buffer()
        while not stopped():
            command = b"ELRSPAIR" if self._pair_wanted.is_set() else b"ELRSRX"
            self._pair_wanted.clear()
            self.port.write(b"%s %d\n" % (command, RUN_S))
            yield from self._run(stopped)

    def _run(self, stopped):
        started, answered, ending = time.monotonic(), False, False
        while not stopped() and time.monotonic() - started < RUN_S:
            if self._pair_wanted.is_set() and not ending:
                self.port.write(b"\n")  # any input ends the run
                ending = True
            line = self.port.readline().decode(errors="replace").strip()
            if line.startswith("ERR uid"):
                raise LookupError("the board has no stored link")
            if line.startswith("RXEND"):
                return
            if line.startswith("BOOT"):
                # The first one answers the command and tells of an older restart.
                if answered and line == LOW_VOLTAGE:
                    self.low_voltage_at = time.monotonic()
                answered = True
            elif line in ("PAIR", "PAIRED"):
                self.pairing = line == "PAIR"
            elif reading := parse(line):
                self.received += 1
                yield reading

    def close(self):
        """End the run. The board then goes on by itself after ten quiet seconds."""
        self.port.write(b"\n")
        self.port.close()
