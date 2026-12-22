import unittest

from elrs_bench import packets


def synthetic(values, key, slot, switches=0):
    bits = sum(round((value - 988) * 1023 / 1024) << 10 * i for i, value in enumerate(values))
    body = bits.to_bytes(5, "little") + bytes([switches])
    crc = int(packets._crc_for_every_key(bytes([slot << 2]) + body)[key])
    return bytes([(crc >> 8) << 2]) + body + bytes([crc & 0xFF])


class PacketTest(unittest.TestCase):
    STICKS = [(1500, 1200, 1000, 1800), (1100, 1500, 1300, 1500), (1900, 1700, 1001, 1450),
              (1500, 1500, 1000, 1500), (1234, 1876, 1050, 1600), (1650, 1350, 1444, 1555)]

    def test_learns_the_key_and_reads_the_sticks(self):
        finder = packets.KeyFinder()
        sent = [synthetic(values, 4321, 1 + i % 4) for i, values in enumerate(self.STICKS)]
        for packet in sent:
            finder.accepts(packet)
        self.assertEqual(finder.key, 4321)
        for packet, values in zip(sent, self.STICKS):
            for got, want in zip(packets.sticks(packet), values):
                self.assertAlmostEqual(got, want, delta=1)

    def test_rejects_a_corrupted_packet(self):
        good = synthetic(self.STICKS[0], 77, 2)
        bad = bytes([good[0], good[1] ^ 0x10]) + good[2:]
        self.assertTrue(packets.matching_keys(good)[77])
        self.assertFalse(packets.matching_keys(bad)[77])

    def test_reads_switches(self):
        packet = synthetic(self.STICKS[0], 77, 2, switches=0x80 | 127)
        self.assertEqual(packets.first_switch(packet), 2000)
        self.assertEqual(packets.switch(packet, 8), 2000)
        self.assertEqual(packets.switch(synthetic(self.STICKS[0], 77, 2, switches=0x40 | 32), 2), 1508)
        self.assertEqual([packets.switch_index(n) for n in range(16)], [0, 1, 2, 3, 4, 5, 6, 7, 1, 2, 3, 4, 5, 6, 7, 0])

    def test_reads_the_radio_counters(self):
        self.assertEqual(packets.sync(bytes([2, 160, 77, 1 | 5 << 1, 0, 0, 0, 0])), (160, 77, 8))
        self.assertIsNone(packets.sync(synthetic(self.STICKS[0], 77, 2)))

    def test_other_packet_kinds_have_no_sticks(self):
        self.assertIsNone(packets.sticks(b"\x02" + bytes(7)))


if __name__ == "__main__":
    unittest.main()
