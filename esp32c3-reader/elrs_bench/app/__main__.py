"""Window with live joysticks and a simulated drone, driven by the radio or the mouse."""
import argparse
import json
import math
from pathlib import Path

import pygame

from . import view
from .simulator import Drone, Sticks, deflection
from .sources import MouseSource, RadioSource

SIZE = (1120, 700)
FRAMES_PER_SECOND = 60
BACKGROUND, PANEL, LINE = (16, 20, 25), (24, 30, 38), (70, 82, 96)
TEXT, MUTED, ACCENT, WARNING = (232, 236, 240), (150, 162, 174), (77, 163, 255), (255, 178, 92)
SCENE = pygame.Rect(400, 70, 700, 540)
PADS = {("yaw", "throttle"): pygame.Rect(30, 120, 160, 160), ("roll", "pitch"): pygame.Rect(215, 120, 160, 160)}
PAD_TITLES = ("left_stick", "right_stick")
BUTTONS = {"radio": pygame.Rect(30, 20, 170, 34), "mouse": pygame.Rect(210, 20, 90, 34),
           "reset": pygame.Rect(960, 20, 140, 34)}
CHANNELS = ("roll", "pitch", "throttle", "yaw")
SWITCHES = [pygame.Rect(30 + i * 88, 500, 80, 84) for i in range(4)]
SWITCH_NAMES = ("SA", "SB", "SC", "SD")
SWITCH_POSITIONS = ("low", "middle", "high")
STRINGS = json.loads((Path(__file__).parent / "strings.en.json").read_text(encoding="utf-8"))


class App:
    def __init__(self, source):
        pygame.init()
        pygame.display.set_caption(STRINGS["title"])
        self.screen = pygame.display.set_mode(SIZE)
        self.font = pygame.font.SysFont("helveticaneue,arial", 16)
        self.drone = Drone()
        self.held = None
        self.source = None
        self.select(source)

    def select(self, name):
        if self.source and name == self.source_name:
            return
        if self.source:
            self.source.close()
        self.source_name, self.held = name, None
        self.source = RadioSource() if name == "radio" else MouseSource()
        self.drone.reset()

    def handle(self, event):
        """Return False when the window should close."""
        if event.type == pygame.QUIT or event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
            return False
        if event.type == pygame.KEYDOWN and event.key == pygame.K_r:
            self.select("mouse" if self.source_name == "radio" else "radio")
        elif event.type == pygame.KEYDOWN and event.key == pygame.K_SPACE:
            self.drone.reset()
        elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            self._press(event.pos)
        elif event.type == pygame.MOUSEMOTION and self.held:
            self._drag(event.pos)
        elif event.type == pygame.MOUSEBUTTONUP and event.button == 1 and self.held:
            for axis in self.held:
                self.source.release(axis)
            self.held = None
        return True

    def _press(self, position):
        for name, area in BUTTONS.items():
            if area.collidepoint(position):
                self.drone.reset() if name == "reset" else self.select(name)
                return
        if self.source_name == "mouse":
            for i, area in enumerate(SWITCHES):
                if area.collidepoint(position):
                    self.source.press(i)
            self.held = next((axes for axes, pad in PADS.items() if pad.collidepoint(position)), None)
            if self.held:
                self._drag(position)

    def _drag(self, position):
        pad = PADS[self.held]
        self.source.move(self.held[0], (position[0] - pad.centerx) / (pad.width / 2))
        self.source.move(self.held[1], (pad.centery - position[1]) / (pad.height / 2))

    def draw(self):
        sticks = self.source.sticks()
        self.screen.fill(BACKGROUND)
        for name, area in BUTTONS.items():
            pygame.draw.rect(self.screen, ACCENT if name == self.source_name else PANEL, area, border_radius=8)
            self._text(STRINGS[name], area.center, BACKGROUND if name == self.source_name else TEXT, centered=True)
        for title, (axes, pad) in zip(PAD_TITLES, PADS.items()):
            self._draw_pad(title, axes, pad, sticks)
        self._draw_values(sticks)
        self._draw_switches(sticks)
        view.draw(self.screen, SCENE, self.drone)
        self._draw_messages(sticks)
        pygame.display.flip()

    def _text(self, text, position, color=TEXT, centered=False):
        image = self.font.render(text, True, color)
        self.screen.blit(image, image.get_rect(center=position) if centered else position)

    def _draw_pad(self, title, axes, pad, sticks):
        self._text(STRINGS[title], (pad.x, pad.y - 26), MUTED)
        pygame.draw.rect(self.screen, PANEL, pad, border_radius=12)
        pygame.draw.rect(self.screen, LINE, pad, 1, border_radius=12)
        pygame.draw.line(self.screen, LINE, pad.midtop, pad.midbottom)
        pygame.draw.line(self.screen, LINE, pad.midleft, pad.midright)
        x, y = (deflection(getattr(sticks or Sticks(), axis)) for axis in axes)
        reach = pad.width / 2 - 16
        center = pad.centerx + x * reach, pad.centery - y * reach
        pygame.draw.circle(self.screen, ACCENT if sticks else LINE, center, 15)

    def _draw_values(self, sticks):
        for i, name in enumerate(CHANNELS):
            y = 320 + i * 40
            self._text(STRINGS[name], (30, y))
            bar = pygame.Rect(120, y + 4, 190, 12)
            pygame.draw.rect(self.screen, PANEL, bar, border_radius=6)
            if not sticks:
                continue
            value = getattr(sticks, name)
            x = bar.centerx + deflection(value) * bar.width / 2
            start = bar.x if name == "throttle" else bar.centerx
            pygame.draw.rect(self.screen, ACCENT, (min(start, x), bar.y, abs(x - start) + 2, bar.height), border_radius=6)
            self._text(str(round(value)), (325, y))

    def _draw_switches(self, sticks):
        for i, (name, area) in enumerate(zip(SWITCH_NAMES, SWITCHES)):
            value = sticks.switches[i] if sticks else None
            position = None if value is None else min(2, int(deflection(value) * 1.5 + 1.5))
            lit = position is not None and position > 0
            pygame.draw.rect(self.screen, ACCENT if lit else PANEL, area, border_radius=10)
            pygame.draw.rect(self.screen, LINE, area, 1, border_radius=10)
            color = BACKGROUND if lit else TEXT
            self._text(name, (area.centerx, area.y + 26), color, centered=True)
            label = "unknown" if position is None else SWITCH_POSITIONS[position]
            self._text(STRINGS[label], (area.centerx, area.y + 56), color if lit else MUTED, centered=True)
            if i == 0:
                self._text(STRINGS["arm"], (area.centerx, area.bottom + 12), MUTED, centered=True)

    def _draw_messages(self, sticks):
        name, values = self.source.status()
        good = name in ("following", "mouse_ready")
        self._text(STRINGS[name].format(**values), (30, 645), TEXT if good else WARNING)
        self._text(STRINGS["keys"], (30, 670), MUTED)
        drone = self.drone
        self._text(STRINGS["flight"].format(height=drone.z, speed=math.hypot(drone.vx, drone.vy, drone.vz),
                                            heading=math.degrees(drone.heading)), (SCENE.x, SCENE.bottom + 8))
        if not drone.running:
            reason = "no_signal" if not sticks else "lower_throttle" if sticks.armed else "arm_first"
            self._text(STRINGS[reason], (SCENE.centerx, SCENE.y + 30), WARNING, True)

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
    parser.add_argument("--source", choices=("radio", "mouse"), default="radio")
    App(parser.parse_args().source).run()


if __name__ == "__main__":
    main()
