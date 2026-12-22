"""Draws the raw side of the reception: the recorded signal, the packet's bits and the latest packets.

The checksum and the channels identify the radio's link, so they are hidden unless asked for.
"""
import numpy as np
import pygame

from .. import lora, packets
from .theme import ACCENT, BACKGROUND, CHANNEL_COLORS, LINE, MUTED, PANEL, STRINGS, TEXT

SIGNAL = pygame.Rect(900, 66, 470, 300)
BITS = pygame.Rect(410, 416, 960, 30)
PACKETS_TOP, PACKET_STEP = 510, 19
COLUMNS = {"time": 410, "channel": 540, "slot": 670, "bytes": 780, "carries": 1080}
SAMPLE_RATE = 2e6
SHOWN_SAMPLES = 2400  # preamble, sync word and first data; the checksum comes later
WINDOW, STEP = 64, 6
SHOWN_BANDWIDTH = 1.2e6
RANGE_DB = 26
COLOR_STOPS = np.array([PANEL, (28, 72, 122), ACCENT, (240, 248, 255)], float)
FIELDS = (*((name, 10, color) for name, color in CHANNEL_COLORS.items()), ("switch_turn", 7, (240, 120, 130)),
          ("arm", 1, (240, 224, 120)))
TURN_NAMES = ("SB", "SC", "SD", "AUX5", "AUX6", "AUX7", "AUX8", None)
HIDDEN = "••"


def spectrogram(raw):
    """Return decibels by (time, frequency), lowest frequency first."""
    signal = lora.to_complex(raw)[:SHOWN_SAMPLES]
    frames = np.lib.stride_tricks.sliding_window_view(signal, WINDOW)[::STEP] * np.hanning(WINDOW)
    spectrum = np.fft.fftshift(np.fft.fft(frames, 4 * WINDOW, axis=1), axes=1)
    keep = round(spectrum.shape[1] * SHOWN_BANDWIDTH / SAMPLE_RATE / 2)
    middle = spectrum.shape[1] // 2
    return 20 * np.log10(abs(spectrum[:, middle - keep:middle + keep]) + 1e-3)


def _picture(raw):
    level = spectrogram(raw)
    level = np.clip((level - level.max()) / RANGE_DB + 1, 0, 1) * (len(COLOR_STOPS) - 1)
    pixels = np.stack([np.interp(level, range(len(COLOR_STOPS)), COLOR_STOPS[:, c]) for c in range(3)], axis=2)
    return pygame.transform.smoothscale(pygame.surfarray.make_surface(pixels[:, ::-1].astype(np.uint8)), SIGNAL.size)


def packet_text(data, show_link_id):
    """Write a packet in hexadecimal, hiding the checksum in the first and last bytes."""
    if show_link_id:
        return data.hex(" ")
    return f"{HIDDEN} {data[1:7].hex(' ')} {HIDDEN}"


class RawPanel:
    def __init__(self, pen, show_link_id=False):
        self.pen, self.show_link_id = pen, show_link_id
        self._shown, self._image = None, None
        self._first_us = None

    def draw(self, history, counts):
        self._draw_signal(history)
        self._draw_bits(history)
        self._draw_packets(history)
        asked, received = counts
        if asked:
            text = STRINGS["totals"].format(received=received, asked=asked, percent=100 * received / asked)
            self.pen.write(text, (COLUMNS["time"], PACKETS_TOP + 13 * PACKET_STEP + 8), MUTED, self.pen.small)

    def _draw_signal(self, history):
        self.pen.write(STRINGS["signal"], (SIGNAL.x, SIGNAL.y - 26), MUTED)
        if history and history[-1].raw is not None and history[-1] is not self._shown:
            self._shown, self._image = history[-1], _picture(history[-1].raw)
        if self._image:
            self.pen.surface.blit(self._image, SIGNAL)
        else:
            pygame.draw.rect(self.pen.surface, PANEL, SIGNAL)
            if history:
                self.pen.write(STRINGS["no_recording"], SIGNAL.center, MUTED, centered=True)
        pygame.draw.rect(self.pen.surface, LINE, SIGNAL, 1)

    def _draw_bits(self, history):
        self.pen.write(STRINGS["bits"], (BITS.x, BITS.y - 26), MUTED)
        value = int.from_bytes(history[-1].data[1:7], "little") if history else 0
        width, position = BITS.width / sum(size for _, size, _ in FIELDS), 0
        for name, size, color in FIELDS:
            left = BITS.x + position * width
            for i in range(size):
                # Most significant bit first within each field.
                bit = value >> (position + size - 1 - i) & 1
                cell = pygame.Rect(round(left + i * width), BITS.y, round(width) - 1, BITS.height)
                pygame.draw.rect(self.pen.surface, color if bit and history else PANEL, cell)
                if history:
                    self.pen.write(str(bit), cell.center, BACKGROUND if bit else MUTED, self.pen.small, centered=True)
            center = (left + size * width / 2, BITS.bottom + 14)
            self.pen.write(STRINGS[f"field_{name}"], center, color, self.pen.small, centered=True)
            position += size

    def _draw_packets(self, history):
        self.pen.write(STRINGS["packets"], (COLUMNS["time"], PACKETS_TOP - 30), MUTED)
        for name, x in COLUMNS.items():
            self.pen.write(STRINGS[f"column_{name}"], (x, PACKETS_TOP - 4), MUTED, self.pen.small)
        for row, reading in enumerate(reversed(history)):
            if self._first_us is None:
                self._first_us = reading.time_us
            y = PACKETS_TOP + (row + 1) * PACKET_STEP
            channel = f"{lora.FIRST_CHANNEL_MHZ + reading.channel:.1f}" if self.show_link_id else HIDDEN
            cells = {"time": f"{(reading.time_us - self._first_us) / 1e6:.3f}", "channel": channel,
                     "slot": f"{reading.number % 4 + 1}/4", "bytes": packet_text(reading.data, self.show_link_id),
                     "carries": self._carried(reading)}
            for name, text in cells.items():
                self.pen.write(text, (COLUMNS[name], y), TEXT if row == 0 else MUTED, self.pen.mono)

    @staticmethod
    def _carried(reading):
        sa = f"SA {packets.first_switch(reading.data)}"
        if reading.turn is None or not (name := TURN_NAMES[reading.turn]):
            return sa
        return f"{sa}  {name} {packets.switch(reading.data, reading.telemetry_interval)}"
