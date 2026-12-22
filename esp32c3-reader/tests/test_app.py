import math
import os
import unittest

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")

import pygame

from elrs_bench.app.__main__ import PADS, SWITCHES, App
from elrs_bench.app.simulator import Drone, Sticks
from elrs_bench.app.sources import RadioSource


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


class RadioSourceTest(unittest.TestCase):
    def setUp(self):
        self.source = RadioSource.__new__(RadioSource)
        import threading
        self.source._lock, self.source._latest, self.source._times = threading.Lock(), None, []
        self.source._state = "searching"

    def test_forgets_old_positions(self):
        self.source.accept(Sticks(roll=1700), 10.0)
        self.assertEqual(self.source.sticks(10.1).roll, 1700)
        self.assertEqual(self.source.status(10.1), ("following", {"rate": 1}))
        self.assertIsNone(self.source.sticks(11.0))
        self.assertEqual(self.source.status(11.0)[0], "searching")

    def test_recognises_a_radio_that_is_not_reading_its_sticks(self):
        self.source.accept(Sticks(1499, 1499, 1499, 1499), 10.0)
        self.assertEqual(self.source.status(10.1)[0], "placeholder")


class WindowTest(unittest.TestCase):
    def test_mouse_moves_the_sticks_and_releases_all_but_the_throttle(self):
        app = App("mouse")
        pad = PADS[("yaw", "throttle")]
        app.handle(pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=1, pos=(pad.right - 1, pad.top + 1)))
        self.assertGreater(app.source.sticks().yaw, 1950)
        app.handle(pygame.event.Event(pygame.MOUSEBUTTONUP, button=1, pos=(0, 0)))
        self.assertEqual(app.source.sticks().yaw, 1500)
        self.assertGreater(app.source.sticks().throttle, 1950)
        app.handle(pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=1, pos=SWITCHES[0].center))
        self.assertTrue(app.source.sticks().armed)
        app.draw()
        pygame.quit()


if __name__ == "__main__":
    unittest.main()
