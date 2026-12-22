import time
import unittest
from concurrent.futures import Future
from unittest import mock

from elrs_bench import follower, lora

FALSE_START, TRUE_PHASE = 1700, 300


class InlinePool:
    def submit(self, function, *arguments):
        future = Future()
        future.set_result(function(*arguments))
        return future


class FakeRecorder:
    """A radio heard only in recordings that start in step with it, or by chance when untimed."""

    def __init__(self):
        self.now, self.count = 0, 0

    def earliest_us(self):
        return self.now

    def wide(self, tuned, when=0):
        self.now += 50000
        self.count += 1
        return (when or self.now + 137 * self.count), b""


class FollowerTest(unittest.TestCase):
    def test_recovers_from_a_false_first_detection(self):
        heard = []

        def decode(start, tuned, _):
            if not heard:
                heard.append("false")
                return [lora.Packet(FALSE_START, 5, bytes([2]) + bytes(7), True)]
            offset = (start - TRUE_PHASE - follower.LISTEN_AFTER_START_US) % 4000
            if min(offset, 4000 - offset) > 100:
                return []
            heard.append("true")
            return [lora.Packet(start - follower.LISTEN_AFTER_START_US, 5, bytes([2]) + bytes(7), True)]

        subject = follower.Follower(FakeRecorder(), on_status=lambda _: None)
        with mock.patch.object(lora, "decode_wide", decode):
            list(subject._sightings(InlinePool(), time.monotonic() + 0.5))
        self.assertGreater(heard.count("true"), 20)


if __name__ == "__main__":
    unittest.main()
