"""Colors and text drawing shared by the window's parts."""
import json
from pathlib import Path

import pygame

BACKGROUND, PANEL, LINE = (16, 20, 25), (24, 30, 38), (70, 82, 96)
TEXT, MUTED, ACCENT, WARNING = (232, 236, 240), (150, 162, 174), (77, 163, 255), (255, 178, 92)
CHANNEL_COLORS = {"roll": (77, 163, 255), "pitch": (124, 205, 160), "throttle": (255, 178, 92),
                  "yaw": (196, 150, 255)}
STRINGS = json.loads((Path(__file__).parent / "strings.en.json").read_text(encoding="utf-8"))


class Pen:
    """Writes text on a surface."""

    def __init__(self, surface):
        self.surface = surface
        self.regular = pygame.font.SysFont("helveticaneue,arial", 16)
        self.small = pygame.font.SysFont("helveticaneue,arial", 13)
        self.mono = pygame.font.SysFont("menlo,dejavusansmono,couriernew", 14)

    def write(self, text, position, color=TEXT, font=None, centered=False):
        image = (font or self.regular).render(text, True, color)
        self.surface.blit(image, image.get_rect(center=position) if centered else position)
