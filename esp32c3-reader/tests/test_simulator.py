import math
import unittest

from elrs_bench.app.simulator import Drone
from elrs_bench.app.sticks import Sticks


def fly(drone, seconds, armed=True, **sticks):
    switches = [2000 if armed else 1000, None, None, None]
    for _ in range(round(seconds * 60)):
        drone.update(Sticks(switches=switches, **sticks), 1 / 60)


class SimulatorTest(unittest.TestCase):
    def setUp(self):
        self.drone = Drone()

    def test_does_not_start_with_the_throttle_up(self):
        fly(self.drone, 2, throttle=1800)
        self.assertEqual(self.drone.z, 0)
        fly(self.drone, 0.1)
        fly(self.drone, 2, throttle=1800)
        self.assertGreater(self.drone.z, 1)

    def test_the_arm_switch_starts_and_stops_it(self):
        fly(self.drone, 0.1, armed=False)
        fly(self.drone, 1, armed=False, throttle=1800)
        self.assertEqual(self.drone.z, 0)
        fly(self.drone, 0.1)
        fly(self.drone, 1, throttle=1800)
        self.assertGreater(self.drone.z, 0)
        fly(self.drone, 0.1, armed=False, throttle=1800)
        self.assertFalse(self.drone.running)

    def test_sticks_move_it_the_expected_way(self):
        for sticks, check in (({"pitch": 1800}, lambda d: d.y > 0.5 and abs(d.x) < 0.01),
                              ({"roll": 1800}, lambda d: d.x > 0.5 and abs(d.y) < 0.01),
                              ({"yaw": 1600}, lambda d: 0.1 < d.heading < math.pi)):
            self.drone.reset()
            fly(self.drone, 0.1)
            fly(self.drone, 1, throttle=1700)
            fly(self.drone, 1, throttle=1600, **sticks)
            self.assertTrue(check(self.drone), sticks)

    def test_falls_when_the_signal_is_lost(self):
        fly(self.drone, 0.1)
        fly(self.drone, 2, throttle=1700)
        for _ in range(300):
            self.drone.update(None, 1 / 60)
        self.assertEqual(self.drone.z, 0)
        self.assertFalse(self.drone.running)


if __name__ == "__main__":
    unittest.main()
