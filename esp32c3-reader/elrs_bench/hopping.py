"""Recover a radio's hop sequence from a few valid packets, and predict its channels."""
import numpy as np

CHANNELS = 80
SEQUENCE_LENGTH = 240
SYNC_CHANNEL = 41
PACKET_US = 4000
PACKETS_PER_HOP = 4
KEY_BITS = 14
SEED_BITS = 31  # the generator works modulo 2^31


def sequences(seeds):
    """Return the ELRS 3.x 2.4 GHz hop sequence for each seed, one row per seed."""
    state = np.asarray(seeds, np.uint64)
    block = np.arange(CHANNELS, dtype=np.uint8)
    block[0], block[SYNC_CHANNEL] = SYNC_CHANNEL, 0
    table = np.tile(block, (len(state), SEQUENCE_LENGTH // CHANNELS))
    rows = np.arange(len(state))
    for i in range(SEQUENCE_LENGTH):
        if i % CHANNELS == 0:
            continue
        state = (state * np.uint64(214013) + np.uint64(2531011)) & np.uint64(0x7FFFFFFF)
        swap = i // CHANNELS * CHANNELS + (state >> np.uint64(16)).astype(np.int64) % (CHANNELS - 1) + 1
        table[rows, i], table[rows, swap] = table[rows, swap].copy(), table[rows, i].copy()
    return table


class SequenceFinder:
    """Finds the sequence, and the place in it, that explains a set of (hop number, channel) sightings.

    The checksum key gives the low bits of the seed, so only 2^17 sequences are possible. Once one
    has been found it is remembered, and finding the place in it again takes far fewer sightings.
    """

    # A strong radio also shows up at multiples of the 16 MHz sample rate, so channels are only
    # trusted modulo 16. Some sightings are other artefacts, so the best match wins by a margin.
    ALIAS = 16
    NEW_MATCHES, NEW_LEAD = 10, 4
    KNOWN_MATCHES, KNOWN_LEAD = 6, 3

    def __init__(self, key):
        unknown = np.arange(1 << SEED_BITS - KEY_BITS, dtype=np.uint64) << np.uint64(KEY_BITS)
        self.table = sequences(unknown | np.uint64(key))
        self._aliased = np.ascontiguousarray((self.table % self.ALIAS).T)
        self.known_row = None

    def find(self, sightings):
        """Return (sequence, offset), or None while no answer is clearly the best."""
        if self.known_row is not None:
            rows = slice(self.known_row, self.known_row + 1)
            if match := self._best(rows, sightings, self.KNOWN_MATCHES, self.KNOWN_LEAD):
                return match
        return self._best(slice(None), sightings, self.NEW_MATCHES, self.NEW_LEAD)

    def _best(self, rows, sightings, min_matches, min_lead):
        if len(sightings) < min_matches:
            return None
        candidates = self._aliased[:, rows]
        ranking = []
        for offset in range(SEQUENCE_LENGTH):
            score = np.zeros(candidates.shape[1], np.uint8)
            for hop, channel in sightings:
                score += candidates[(hop + offset) % SEQUENCE_LENGTH] == channel % self.ALIAS
            top = np.argpartition(score, -2)[-2:] if len(score) > 1 else [0]
            ranking += [(int(score[row]), int(row), offset) for row in top]
        ranking.sort(reverse=True)
        (best, row, offset), (second, *_) = ranking[:2]
        if best < min_matches or best - second < min_lead:
            return None
        self.known_row = row + (rows.start or 0)
        return self.table[self.known_row], offset


def fit_clock(sightings):
    """Fit hop 0 and the packet period to [(start us, slot within the hop)], in board time."""
    starts = np.array([start for start, _ in sightings])
    origin = starts[0] - sightings[0][1] * PACKET_US
    numbers = np.round((starts - origin) / PACKET_US)
    period, origin = np.polyfit(numbers, starts, 1)
    return origin, period


class Schedule:
    """Maps packet numbers to times on the board's clock and to channels."""

    PHASE_GAIN = 0.3
    PERIOD_GAIN = 0.002

    def __init__(self, origin_us, period_us, sequence, offset):
        self.sequence, self.offset = sequence, offset
        self.period_us = period_us
        self._packet, self._start_us = 0, origin_us  # reference point, moved forward as packets arrive
        self._nonce_offset = None
        self.synchronized = False
        self.telemetry_interval = 0

    def packet_at(self, time_us):
        """Return the number of the first packet that starts at or after a time."""
        return self._packet + int(np.ceil((time_us - self._start_us) / self.period_us))

    def start_us(self, packet):
        return self._start_us + (packet - self._packet) * self.period_us

    def channel(self, packet):
        return int(self.sequence[self.sequence_index(packet)])

    def sequence_index(self, packet):
        return (packet // PACKETS_PER_HOP + self.offset) % SEQUENCE_LENGTH

    def on_sync_hop(self, packet):
        return self.sequence_index(packet) % CHANNELS == 0

    def synchronize(self, packet, sync):
        """Learn the radio's packet counter from a sync packet that agrees with this schedule."""
        if sync.sequence_index == self.sequence_index(packet) and (sync.nonce - packet) % PACKETS_PER_HOP == 0:
            self._nonce_offset = sync.nonce - packet
            self.telemetry_interval = sync.telemetry_interval
            self.synchronized = True

    def assume_counter(self, offset):
        """Use a deduced packet counter, right modulo 16 only, until a sync packet gives the real one."""
        if not self.synchronized:
            self._nonce_offset = offset

    def nonce(self, packet):
        """Return the radio's 8-bit packet counter, or None while it is not known."""
        return None if self._nonce_offset is None else (packet + self._nonce_offset) % 256

    def is_reply_slot(self, packet):
        """Tell whether the radio stays silent to let the receiver answer."""
        nonce = self.nonce(packet)
        return bool(self.telemetry_interval > 1 and nonce is not None and nonce % self.telemetry_interval == 0)

    def correct(self, packet, seen_us):
        """Follow the drift between the radio's clock and the board's."""
        error = seen_us - self.start_us(packet)
        self._start_us = self.start_us(packet) + self.PHASE_GAIN * error
        self._packet = packet
        self.period_us += self.PERIOD_GAIN * error
