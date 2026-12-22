import unittest

import numpy as np

from elrs_bench import hopping, packets
from elrs_bench.pair import link_uid

UID = 0x12345678  # invented


class LinkUidTest(unittest.TestCase):
    def test_gives_back_the_uid_behind_a_key_and_a_sequence(self):
        seed = UID ^ 3
        key, row = seed & packets.KEY_COUNT - 1, seed >> hopping.KEY_BITS
        self.assertEqual(link_uid(key, row), UID)
        expected = hopping.sequences(np.array([seed], np.uint64))[0]
        self.assertTrue((hopping.SequenceFinder(key).table[row] == expected).all())


if __name__ == "__main__":
    unittest.main()
