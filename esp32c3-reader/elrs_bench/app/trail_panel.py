"""Draws the last seconds of each stick as a chart."""
import pygame

from .sources import TRAIL_S
from .sticks import deflection
from .theme import CHANNEL_COLORS, LINE, MUTED, PANEL, STRINGS

AREA = pygame.Rect(30, 622, 345, 136)
MARGIN = 8
LEGEND_STEP = 70
MAX_GAP_S = 0.5  # a longer silence breaks the line


def draw(pen, trail, now):
    pen.write(STRINGS["trail"].format(seconds=TRAIL_S), (AREA.x, AREA.y - 46), MUTED)
    pygame.draw.rect(pen.surface, PANEL, AREA)
    pygame.draw.line(pen.surface, LINE, AREA.midleft, AREA.midright)
    for i, (name, color) in enumerate(CHANNEL_COLORS.items()):
        pen.write(STRINGS[name], (AREA.x + i * LEGEND_STEP, AREA.y - 20), color, pen.small)
        for (before, start), (after, end) in zip(trail, trail[1:]):
            if after - before < MAX_GAP_S:
                pygame.draw.line(pen.surface, color, _point(before, start[i], now), _point(after, end[i], now), 2)
    pygame.draw.rect(pen.surface, LINE, AREA, 1)


def _point(time, value, now):
    x = AREA.right - max(0.0, min(1.0, (now - time) / TRAIL_S)) * AREA.width
    return x, AREA.centery - deflection(value) * (AREA.height / 2 - MARGIN)
