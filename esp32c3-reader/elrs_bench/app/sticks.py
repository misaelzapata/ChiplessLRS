"""One position of the radio's sticks and switches, in microseconds."""
from dataclasses import dataclass, field

LOW_US, CENTER_US, HALF_RANGE_US = 988, 1500, 512
SWITCH_ON_US = 1700


@dataclass
class Sticks:
    roll: float = CENTER_US
    pitch: float = CENTER_US
    throttle: float = LOW_US
    yaw: float = CENTER_US
    switches: list = field(default_factory=lambda: [None] * 4)  # SA to SD; None until heard

    @property
    def armed(self):
        return (self.switches[0] or 0) > SWITCH_ON_US


def deflection(value):
    """Map a channel to -1..1."""
    return max(-1.0, min(1.0, (value - CENTER_US) / HALF_RANGE_US))
