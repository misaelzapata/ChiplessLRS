"""Draws the sticks, their values and the switches."""
import pygame

from .sticks import Sticks, deflection
from .theme import ACCENT, BACKGROUND, LINE, MUTED, PANEL, STRINGS, TEXT

PADS = (("left_stick", ("yaw", "throttle"), pygame.Rect(30, 100, 160, 160)),
        ("right_stick", ("roll", "pitch"), pygame.Rect(215, 100, 160, 160)))
CHANNELS = ("roll", "pitch", "throttle", "yaw")
VALUES_TOP, VALUE_STEP = 300, 40
SWITCHES = [pygame.Rect(30 + i * 88, 480, 80, 84) for i in range(4)]
SWITCH_NAMES = ("SA", "SB", "SC", "SD")
SWITCH_POSITIONS = ("low", "middle", "high")
KNOB_RADIUS = 15


def draw(pen, sticks):
    for title, axes, pad in PADS:
        _draw_pad(pen, title, axes, pad, sticks)
    for i, name in enumerate(CHANNELS):
        _draw_value(pen, name, VALUES_TOP + i * VALUE_STEP, sticks)
    for i, (name, area) in enumerate(zip(SWITCH_NAMES, SWITCHES)):
        _draw_switch(pen, name, area, sticks.switches[i] if sticks else None)


def _draw_pad(pen, title, axes, pad, sticks):
    pen.write(STRINGS[title], (pad.x, pad.y - 26), MUTED)
    pygame.draw.rect(pen.surface, PANEL, pad, border_radius=12)
    pygame.draw.rect(pen.surface, LINE, pad, 1, border_radius=12)
    pygame.draw.line(pen.surface, LINE, pad.midtop, pad.midbottom)
    pygame.draw.line(pen.surface, LINE, pad.midleft, pad.midright)
    x, y = (deflection(getattr(sticks or Sticks(), axis)) for axis in axes)
    reach = pad.width / 2 - KNOB_RADIUS - 1
    pygame.draw.circle(pen.surface, ACCENT if sticks else LINE,
                       (pad.centerx + x * reach, pad.centery - y * reach), KNOB_RADIUS)


def _draw_value(pen, name, y, sticks):
    pen.write(STRINGS[name], (30, y))
    bar = pygame.Rect(120, y + 4, 190, 12)
    pygame.draw.rect(pen.surface, PANEL, bar, border_radius=6)
    if not sticks:
        return
    value = getattr(sticks, name)
    x = bar.centerx + deflection(value) * bar.width / 2
    start = bar.x if name == "throttle" else bar.centerx
    pygame.draw.rect(pen.surface, ACCENT, (min(start, x), bar.y, abs(x - start) + 2, bar.height), border_radius=6)
    pen.write(str(round(value)), (325, y))


def _draw_switch(pen, name, area, value):
    position = None if value is None else min(2, int(deflection(value) * 1.5 + 1.5))
    lit = bool(position)
    pygame.draw.rect(pen.surface, ACCENT if lit else PANEL, area, border_radius=10)
    pygame.draw.rect(pen.surface, LINE, area, 1, border_radius=10)
    pen.write(name, (area.centerx, area.y + 26), BACKGROUND if lit else TEXT, centered=True)
    label = "unknown" if position is None else SWITCH_POSITIONS[position]
    pen.write(STRINGS[label], (area.centerx, area.y + 56), BACKGROUND if lit else MUTED, centered=True)
