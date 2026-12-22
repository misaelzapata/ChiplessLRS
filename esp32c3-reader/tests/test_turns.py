import itertools
import random
import unittest

from elrs_bench import packets
from elrs_bench.turns import TurnFinder


def listen(values, alignment, count, seed=1):
    """Hear random packets from a radio whose eight turns carry the given values."""
    finder, choose = TurnFinder(), random.Random(seed)
    for _ in range(count):
        number = choose.randrange(1000)
        finder.observe(number, values[packets.switch_index(number + alignment)])
    return finder


class TurnFinderTest(unittest.TestCase):
    def test_finds_every_combination_of_switches(self):
        for switches in itertools.product((0, 64, 127), repeat=3):
            values = [*switches, 0, 0, 0, 0, 0]
            if any(switches):
                for alignment in (0, 4, 8, 12):
                    self.assertEqual(listen(values, alignment, 200).alignment(), alignment, switches)

    def test_stays_undecided_rather_than_guessing(self):
        for count in range(0, 60, 5):
            for seed in range(20):
                for values in ([127, 127, 0, 0, 0, 0, 0, 0], [0, 127, 0, 0, 0, 0, 0, 0], [64, 0, 127, 0, 0, 0, 0, 0]):
                    self.assertIn(listen(values, 8, count, seed).alignment(), (None, 8))

    def test_equal_switches_need_no_alignment(self):
        finder = listen([0] * 8, 4, 60)
        self.assertIsNone(finder.alignment())
        self.assertTrue(finder.all_equal())


if __name__ == "__main__":
    unittest.main()
