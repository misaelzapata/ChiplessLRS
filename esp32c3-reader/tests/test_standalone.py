import unittest
from unittest import mock

from elrs_bench.app.sources import StandaloneSource
from elrs_bench.standalone import StandaloneReceiver, parse

PACKET = b"P 1 9 17 1501 1501 989 1501 2000 1000 1503 0 0 0102030405ff\n"


class FakePort:
    def __init__(self, *lines):
        self.lines, self.written = list(lines), []

    def readline(self):
        return self.lines.pop(0) if self.lines else b""

    def write(self, data):
        self.written.append(data)

    def reset_input_buffer(self):
        pass


def receive(*lines, pair=False):
    with mock.patch("serial.Serial", return_value=FakePort(*lines)):
        receiver = StandaloneReceiver("a port")
    if pair:
        receiver.pair()
    readings = list(receiver.readings(lambda: not receiver.port.lines))
    return receiver, readings


class ParseTest(unittest.TestCase):
    def test_reads_a_packet(self):
        reading = parse("P 123456 9 17 1501 1501 989 1501 2000 1000 1503 0 0 0102030405ff\n")
        self.assertEqual((reading.sticks, reading.switches), ((1501, 1501, 989, 1501), (2000, 1000, 1503, None)))
        self.assertEqual(reading.data[1:7], bytes([1, 2, 3, 4, 5, 255]))

    def test_other_switches_are_unknown_without_the_counter(self):
        reading = parse("P 1 -1 17 1501 1501 989 1501 2000 1000 1503 0 0 0102030405ff")
        self.assertEqual((reading.switches, reading.turn), ((2000, None, None, None), None))

    def test_ignores_anything_else(self):
        for line in ("", "LOCK 1200", "RXEND 1 2 3 4 5", "P 1 2 3", "P 1 9 17 1 1 1 1 1 1 1 1 1 xx"):
            self.assertIsNone(parse(line))



class PairTest(unittest.TestCase):
    def test_asks_the_board_and_tells_while_it_pairs(self):
        receiver, _ = receive(b"BOOT 1\n", b"PAIR\n", pair=True)
        self.assertEqual((receiver.port.written, receiver.pairing), ([b"ELRSPAIR 3600\n"], True))
        receiver, readings = receive(b"PAIR\n", b"PAIRED\n", PACKET)
        self.assertEqual((len(readings), receiver.pairing), (1, False))


class LowVoltageTest(unittest.TestCase):
    def test_an_older_restart_is_not_reported(self):
        receiver, readings = receive(b"BOOT 9\n", PACKET)
        self.assertEqual((len(readings), receiver.low_voltage_at), (1, None))

    def test_a_restart_while_receiving_is_reported_for_a_while(self):
        receiver, readings = receive(b"BOOT 11\n", PACKET, b"BOOT 9\n", PACKET)
        self.assertEqual(len(readings), 2)
        source = StandaloneSource()
        source._receiver = receiver
        self.assertEqual(source.status(receiver.low_voltage_at + 1)[0], "low_voltage")
        self.assertEqual(source.status(receiver.low_voltage_at + 11)[0], "searching")


if __name__ == "__main__":
    unittest.main()
