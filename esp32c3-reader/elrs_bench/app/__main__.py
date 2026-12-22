"""Window with an ExpressLRS radio's sticks and switches live, a simulated drone and the raw packets."""
import argparse
import time

import pygame

from . import controls_panel, drone_view, trail_panel
from .raw_panel import RawPanel
from .simulator import Drone
from .sources import RadioSource
from .theme import BACKGROUND, STRINGS, TEXT, WARNING, Pen

SIZE = (1400, 800)
FRAMES_PER_SECOND = 30
STATUS_AT = (30, 22)


class App:
    def __init__(self, source, show_link_id=False):
        pygame.init()
        pygame.display.set_caption(STRINGS["title"])
        self.screen = pygame.display.set_mode(SIZE)
        self.pen = Pen(self.screen)
        self.raw_panel = RawPanel(self.pen, show_link_id)
        self.source = source
        self.drone = Drone()

    def draw(self):
        sticks = self.source.sticks()
        self.screen.fill(BACKGROUND)
        name, values = self.source.status()
        self.pen.write(STRINGS[name].format(**values), STATUS_AT, TEXT if name == "following" else WARNING)
        controls_panel.draw(self.pen, sticks)
        trail_panel.draw(self.pen, self.source.trail(), time.monotonic())
        drone_view.draw(self.pen, self.drone, sticks)
        self.raw_panel.draw(self.source.history(), self.source.counts())
        pygame.display.flip()

    def handle(self, event):
        """Return False when the window should close."""
        if event.type == pygame.KEYDOWN and event.key == pygame.K_SPACE:
            self.drone.reset()
        return not (event.type == pygame.QUIT or event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE)

    def run(self):
        clock = pygame.time.Clock()
        try:
            while all([self.handle(event) for event in pygame.event.get()]):
                self.drone.update(self.source.sticks(), clock.tick(FRAMES_PER_SECOND) / 1000)
                self.draw()
        finally:
            self.source.close()
            pygame.quit()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--show-link-id", action="store_true",
                        help="also show checksums and channels, which identify the radio's link")
    App(RadioSource().start(), parser.parse_args().show_link_id).run()


if __name__ == "__main__":
    main()
