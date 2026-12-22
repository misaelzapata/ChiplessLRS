import unittest

import numpy as np

from elrs_bench import hopping, packets


class HoppingTest(unittest.TestCase):
    KEY, HIGH_BITS, OFFSET = 9876, 54321, 137

    def setUp(self):
        self.sequence = hopping.sequences([self.HIGH_BITS << hopping.KEY_BITS | self.KEY])[0]

    def test_each_block_visits_every_channel_from_the_sync_channel(self):
        for block in self.sequence.reshape(-1, hopping.CHANNELS):
            self.assertEqual(block[0], hopping.SYNC_CHANNEL)
            self.assertEqual(sorted(block), list(range(hopping.CHANNELS)))

    def test_finds_the_sequence_despite_aliases_and_artefacts(self):
        random = np.random.default_rng(1)
        hops = random.choice(400, 22, replace=False)
        channels = [int(self.sequence[(hop + self.OFFSET) % 240]) for hop in hops]
        channels = [c % 16 + 16 * int(random.integers(5)) for c in channels]
        channels[:4] = [(c + 5) % 80 for c in channels[:4]]
        finder = hopping.SequenceFinder(self.KEY)
        sequence, offset = finder.find(list(zip(map(int, hops), channels)))
        self.assertEqual(offset, self.OFFSET)
        self.assertTrue((sequence == self.sequence).all())
        self.assertEqual(offset, finder.find([(h, int(self.sequence[(h + 60) % 240])) for h in range(0, 80, 9)])[1] + 77)

    def test_schedule_tracks_a_drifting_clock(self):
        period = 3999.8
        starts = [(5000 + n * period, n % 4) for n in (0, 9, 30, 77)]
        origin, fitted = hopping.fit_clock(starts)
        self.assertAlmostEqual(origin, 5000, places=3)
        schedule = hopping.Schedule(origin, fitted + 0.05, self.sequence, self.OFFSET)
        for number in range(100, 20000, 9):
            schedule.correct(number, 5000 + number * period)
        self.assertAlmostEqual(schedule.start_us(20010), 5000 + 20010 * period, delta=5)
        self.assertEqual(schedule.channel(8), self.sequence[(2 + self.OFFSET) % 240])

    def test_learns_the_packet_counter_only_from_a_consistent_sync(self):
        schedule = hopping.Schedule(0, 4000, self.sequence, 0)
        schedule.synchronize(321, packets.Sync(81, 5, 8))
        self.assertIsNone(schedule.nonce(321))
        schedule.synchronize(321, packets.Sync(80, 5, 8))
        self.assertEqual(schedule.nonce(321), 5)
        self.assertEqual([n for n in range(321, 340) if schedule.is_reply_slot(n)], [324, 332])


if __name__ == "__main__":
    unittest.main()
