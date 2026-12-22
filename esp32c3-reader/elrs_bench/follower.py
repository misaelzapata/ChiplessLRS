"""Find an ELRS radio, learn its hop sequence and receive nearly every packet asked for."""
import time
from collections import deque
from concurrent.futures import ProcessPoolExecutor
from typing import NamedTuple

import numpy as np

from . import hopping, lora, packets
from .turns import TurnFinder

BAND_CENTERS_MHZ = (2408, 2424, 2440, 2456, 2472)
FIRST_ATTEMPT = 8  # sightings before looking for the sequence
ATTEMPT_EVERY = 4
MAX_SIGHTINGS = 60
LISTEN_AFTER_START_US = 780  # keeps enough preamble to lock and the whole packet inside 2 ms
LOST_AFTER_S = 1.5
WORKERS = 4
MAX_PENDING = 8
PHASE_PATIENCE = 25  # recordings without a packet before the assumed timing is dropped
SILENCE_NOTICE_S = 10
SWITCH_COUNT = 4
SWITCH_REFRESH_S = 0.15
LOOK_AHEAD = 8  # packets to wait at most for one with something still missing


class Reading(NamedTuple):
    time_us: float
    channel: int
    sticks: tuple
    switches: tuple  # AUX1 onwards in microseconds; None until first heard
    number: int  # counts packets from the start of the schedule
    turn: int | None  # which switch it carries, as in packets.switch_index
    telemetry_interval: int
    data: bytes
    raw: np.ndarray  # the recording it was decoded from


class Link(NamedTuple):
    key: int
    inverted: bool
    schedule: hopping.Schedule


class Switches:
    """The latest position of each switch. AUX1 comes in every packet and the others take turns."""

    def __init__(self):
        self._values = [None] * SWITCH_COUNT
        self._heard_at = [float("-inf")] * SWITCH_COUNT
        self._turns = TurnFinder()

    def update(self, data, number, schedule, now):
        self._values[0] = packets.first_switch(data)
        if not schedule.synchronized:
            self._turns.observe(number, packets.switch_bits(data))
            schedule.assume_counter(self._turns.alignment())
        value, nonce = packets.switch(data, schedule.telemetry_interval), schedule.nonce(number)
        if nonce is None:
            if self._turns.all_equal():
                self._values[1:] = [value] * (SWITCH_COUNT - 1)
        elif (position := packets.switch_index(nonce) + 1) < SWITCH_COUNT:
            self._values[position] = value
            self._heard_at[position] = now

    def is_due(self, nonce, now):
        """Tell whether a packet carries a switch that has not been heard lately."""
        position = packets.switch_index(nonce) + 1
        return position < SWITCH_COUNT and now - self._heard_at[position] > SWITCH_REFRESH_S

    def values(self):
        return tuple(self._values)


class Follower:
    def __init__(self, recorder, on_status=print):
        self.recorder, self.on_status = recorder, on_status
        self.requested = self.received = 0
        self._finders = {}
        self._stopped = lambda: False

    def readings(self, deadline, stopped=lambda: False):
        """Yield readings until a time.monotonic() deadline or a stop request.

        Searches again whenever the radio is lost.
        """
        self._stopped = stopped
        with ProcessPoolExecutor(WORKERS) as pool:
            while self._active(deadline):
                if link := self._acquire(pool, deadline):
                    yield from self._follow(link, deadline)

    def link_seed(self):
        """Return the checksum key and the row of the hop sequence of the radio found last."""
        (key, finder), = self._finders.items()
        return key, finder.known_row

    def _active(self, deadline):
        return time.monotonic() < deadline and not self._stopped()

    def _sightings(self, pool, deadline):
        """Yield (key, valid stick packets) as they accumulate from wide recordings.

        Once a packet is seen, the recordings are timed to match it.
        """
        finder, seen, pending, phase, count = packets.KeyFinder(), [], deque(), None, 0
        heard_at, silent_since, attempt_at = 0, time.monotonic(), FIRST_ATTEMPT
        while self._active(deadline):
            tuned = BAND_CENTERS_MHZ[count % len(BAND_CENTERS_MHZ)]
            count += 1
            # The first packet may be a false detection or the drone's reply, which have other timing.
            if count - heard_at > PHASE_PATIENCE:
                phase = None
            if time.monotonic() - silent_since > SILENCE_NOTICE_S:
                silent_since = time.monotonic()
                self.on_status(f"Still searching: {len(seen)} packets heard. Is the radio on, on battery, at 250 Hz?")
            when = 0
            if phase is not None:
                periods = np.ceil((self.recorder.earliest_us() - phase) / hopping.PACKET_US)
                when = phase + periods * hopping.PACKET_US + LISTEN_AFTER_START_US
            if recording := self.recorder.wide(tuned, when):
                pending.append(pool.submit(lora.decode_wide, recording[0], tuned, recording[1]))
            while pending and (pending[0].done() or len(pending) > MAX_PENDING):
                for packet in pending.popleft().result():
                    finder.accepts(packet.data)
                    seen.append(packet)
                    phase, heard_at = packet.start_us, count
            if finder.key is not None:
                slots = [(packet, packets.hop_slot(packet.data, finder.key)) for packet in seen]
                valid = [(packet, slot) for packet, slot in slots if slot is not None]
                if len(valid) >= attempt_at:
                    attempt_at = len(valid) + ATTEMPT_EVERY
                    yield finder.key, valid
            if len(seen) > MAX_SIGHTINGS:
                finder, seen, phase, attempt_at = packets.KeyFinder(), [], None, FIRST_ATTEMPT

    def _acquire(self, pool, deadline):
        self.on_status("Searching for the radio...")
        for key, valid in self._sightings(pool, deadline):
            origin, period = hopping.fit_clock([(packet.start_us, slot) for packet, slot in valid])
            hop_us = period * hopping.PACKETS_PER_HOP
            hops = [(round((packet.start_us - slot * period - origin) / hop_us), packet.channel)
                    for packet, slot in valid]
            if key not in self._finders:
                self._finders = {key: hopping.SequenceFinder(key)}
            if match := self._finders[key].find(hops):
                self.on_status("Following the radio.")
                return Link(key, valid[-1][0].inverted, hopping.Schedule(origin, period, *match))
        return None

    @staticmethod
    def _choose(schedule, switches, first, now):
        """Pick the next packet to record: one with something missing if it comes soon, or else the first."""
        ahead = [n for n in range(first, first + LOOK_AHEAD) if not schedule.is_reply_slot(n)]
        wanted = (n for n in ahead if not schedule.synchronized and schedule.on_sync_hop(n)
                  or schedule.nonce(n) is not None and switches.is_due(schedule.nonce(n), now))
        return next(wanted, ahead[0])

    def _follow(self, link, deadline):
        schedule, last_seen, switches = link.schedule, time.monotonic(), Switches()
        while self._active(deadline) and time.monotonic() - last_seen < LOST_AFTER_S:
            first = schedule.packet_at(self.recorder.earliest_us() - LISTEN_AFTER_START_US)
            number = self._choose(schedule, switches, first, time.monotonic())
            channel = schedule.channel(number)
            self.requested += 1
            recording = self.recorder.channel(channel, schedule.start_us(number) + LISTEN_AFTER_START_US)
            if not recording:
                continue
            for packet in lora.decode_channel(recording[0], channel, recording[1], (link.inverted,)):
                if not packets.matching_keys(packet.data)[link.key]:
                    continue
                # The position in the hop proves that the packet is the one asked for, and so which switch it has.
                if packets.sticks(packet.data) and packets.hop_slot(packet.data, link.key) != number % hopping.PACKETS_PER_HOP:
                    continue
                self.received += 1
                last_seen = time.monotonic()
                schedule.correct(number, packet.start_us)
                if sync := packets.sync(packet.data):
                    schedule.synchronize(number, sync)
                if sticks := packets.sticks(packet.data):
                    switches.update(packet.data, number, schedule, last_seen)
                    nonce = schedule.nonce(number)
                    turn = None if nonce is None else packets.switch_index(nonce)
                    yield Reading(packet.start_us, channel, sticks, switches.values(), number, turn,
                                  schedule.telemetry_interval, packet.data, recording[1])
                break
