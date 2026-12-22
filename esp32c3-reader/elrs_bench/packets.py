"""ELRS over-the-air packets: checksum key recovery, sticks, switches and sync data."""
from typing import NamedTuple

import numpy as np

CRC_POLY = 0x2E57
KEY_COUNT = 1 << 14
RC_DATA, SYNC = 0, 2
SWITCH_LOW_US, SWITCH_HIGH_US = 1000, 2000
POWER_INDEX = 7  # this turn carries the transmit power instead of a switch
TELEMETRY_INTERVALS = (0, 128, 64, 32, 16, 8, 4, 2)  # every how many packets the receiver replies


class Sync(NamedTuple):
    sequence_index: int
    nonce: int
    telemetry_interval: int


def _crc_for_every_key(data):
    crc = np.arange(KEY_COUNT)
    for byte in data:
        crc = crc ^ (byte << 6)
        for _ in range(8):
            crc = np.where(crc & 0x2000, (crc << 1) ^ CRC_POLY, crc << 1) & 0x3FFF
    return crc


def hop_slot(packet, key):
    """Return the position (0-3) of a stick packet within its hop, or None when it is not valid."""
    if packet[0] & 3 != RC_DATA:
        return None
    expected = (packet[0] >> 2) << 8 | packet[7]
    slots = [s for s in range(4) if _crc_for_every_key(bytes([(s + 1) << 2]) + packet[1:7])[key] == expected]
    return slots[0] if len(slots) == 1 else None


def matching_keys(packet):
    """Mark each checksum key under which the packet is valid."""
    kind = packet[0] & 3
    expected = (packet[0] >> 2) << 8 | packet[7]
    # Stick packets mix the hop slot (1-4) into the checksum; the slot is not known here.
    slots = range(1, 5) if kind == RC_DATA else (0,)
    valid = np.zeros(KEY_COUNT, bool)
    for slot in slots:
        valid |= _crc_for_every_key(bytes([kind | slot << 2]) + packet[1:7]) == expected
    return valid


class KeyFinder:
    """Accumulates packets until one checksum key explains them."""

    MIN_VOTES = 4

    def __init__(self):
        self.votes = np.zeros(KEY_COUNT, int)
        self.key = None

    def accepts(self, packet):
        """Return True or False once the key is known, None while still learning."""
        valid = matching_keys(packet)
        self.votes += valid
        best = int(self.votes.argmax())
        lead = self.votes[best] - np.partition(self.votes, -2)[-2]
        self.key = best if self.votes[best] >= self.MIN_VOTES and lead > 0 else None
        return None if self.key is None else bool(valid[self.key])


def sticks(packet):
    """Return (roll, pitch, throttle, yaw) in microseconds, or None for other packet kinds."""
    if packet[0] & 3 != RC_DATA:
        return None
    bits = int.from_bytes(packet[1:6], "little")
    return tuple(round(988 + (bits >> 10 * i & 1023) * 1024 / 1023) for i in range(4))


def sync(packet):
    """Return the radio's own counters, or None for other packet kinds."""
    if packet[0] & 3 != SYNC:
        return None
    return Sync(packet[1], packet[2], TELEMETRY_INTERVALS[packet[3] >> 1 & 7])


def switch_bits(packet):
    """Return the raw bits of the switch turn in a stick packet."""
    return packet[6] & 0x7F


def switch_index(nonce):
    """Return which switch a packet carries: 0 is AUX2. The order shifts by one every 8 packets."""
    return ((nonce & 7) + (nonce >> 3 & 1)) % 8


def first_switch(packet):
    """Return AUX1, which travels in every stick packet, in microseconds."""
    return SWITCH_HIGH_US if packet[6] & 0x80 else SWITCH_LOW_US


def switch(packet, telemetry_interval):
    """Return the value of the switch a stick packet carries, in microseconds."""
    # With frequent replies one bit is taken from the switch.
    top = 63 if 1 < telemetry_interval < 8 else 127
    return round(SWITCH_LOW_US + (packet[6] & top) * (SWITCH_HIGH_US - SWITCH_LOW_US) / top)
