import os
import time
import unittest

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")

import numpy as np
import pygame

from elrs_bench.app.__main__ import App
from elrs_bench.app.raw_panel import packet_text, spectrogram
from elrs_bench.app.sources import RadioSource
from elrs_bench.follower import Reading

DATA = bytes([0xAB, 1, 2, 3, 4, 5, 0x80, 0xCD])


def reading(sticks=(1700, 1500, 989, 1500), switches=(2000, None, None, None), turn=None):
    raw = np.random.default_rng(1).integers(-60, 60, 7996).astype(np.int8)
    return Reading(1e6, 41, sticks, switches, 5, turn, 64, DATA, raw)


class RadioSourceTest(unittest.TestCase):
    def setUp(self):
        self.source = RadioSource()

    def test_forgets_old_positions(self):
        self.source.accept(reading(), 10.0)
        self.assertEqual(self.source.sticks(10.1).roll, 1700)
        self.assertEqual(self.source.status(10.1), ("following", {"rate": 1}))
        self.assertIsNone(self.source.sticks(11.0))
        self.assertEqual(self.source.status(11.0)[0], "searching")

    def test_trail_keeps_only_the_last_seconds(self):
        for now in (10.0, 15.0, 21.0):
            self.source.accept(reading(), now)
        self.assertEqual([time for time, _ in self.source.trail()], [15.0, 21.0])

    def test_recognises_a_radio_that_is_not_reading_its_sticks(self):
        self.source.accept(reading(sticks=(1499,) * 4), 10.0)
        self.assertEqual(self.source.status(10.1)[0], "placeholder")


class RawPanelTest(unittest.TestCase):
    def test_hides_the_checksum_unless_asked(self):
        self.assertEqual(packet_text(DATA, False), "•• 01 02 03 04 05 80 ••")
        self.assertEqual(packet_text(DATA, True), "ab 01 02 03 04 05 80 cd")

    def test_spectrogram_puts_low_frequencies_first(self):
        # The board negates Q, so a tone above the center arrives as one below it.
        phase = -2 * np.pi * 0.3e6 / 2e6 * np.arange(4000)
        raw = np.empty(8000, np.int8)
        raw[::2], raw[1::2] = 100 * np.cos(phase), 100 * np.sin(phase)
        level = spectrogram(raw).mean(axis=0)
        self.assertAlmostEqual((level.argmax() / len(level) - 0.5) * 1.2, 0.3, delta=0.02)


class WindowTest(unittest.TestCase):
    def test_draws_with_and_without_a_signal(self):
        source = RadioSource()
        app = App(source)
        app.draw()
        source.accept(reading(), time.monotonic())
        source.accept(reading(switches=(2000, 1500, 1000, 1000), turn=0), time.monotonic())
        app.draw()
        pygame.quit()


if __name__ == "__main__":
    unittest.main()
