"""Works out which switch each packet carries from the values themselves.

Switches take turns in a 16-packet cycle in which each one appears twice. The place in the hop
gives the radio's packet counter modulo 4, which leaves four possible alignments. In a wrong one,
the two appearances of a switch usually disagree. When they do not, the right one is the one that
leaves the channels a four-switch radio does not use at rest. The radio also announces its counter in sync packets,
but those are rare and take many seconds to catch.
"""
from . import packets

CYCLE = 16
ALIGNMENTS = range(0, CYCLE, 4)
MIN_LEAD = 4
ENOUGH_TURNS = 12
UNUSED_INDEXES = range(3, 7)  # AUX5 to AUX8 on a radio with four switches


def _partner(turn, alignment):
    """Return the other turn that carries the same switch."""
    index = packets.switch_index(turn + alignment)
    return next(t for t in range(CYCLE) if t != turn and packets.switch_index(t + alignment) == index)


PARTNERS = {(turn, a): _partner(turn, a) for turn in range(CYCLE) for a in ALIGNMENTS}


class TurnFinder:
    def __init__(self):
        self._latest = {}
        self._disagreements = dict.fromkeys(ALIGNMENTS, 0)

    def observe(self, packet_number, value):
        turn = packet_number % CYCLE
        for alignment in ALIGNMENTS:
            partner = PARTNERS[turn, alignment]
            self._disagreements[alignment] += self._latest.get(partner, value) != value
        self._latest[turn] = value

    def alignment(self):
        """Return what to add to a packet number to get the radio's counter modulo 16, or None if unclear."""
        best = min(self._disagreements.values())
        possible = [a for a, count in self._disagreements.items() if count - best < MIN_LEAD]
        if len(possible) > 1 and len(self._latest) == CYCLE and not self.all_equal():
            possible = [a for a in possible if self._unused_at_rest(a)]
        return possible[0] if len(possible) == 1 else None

    def _unused_at_rest(self, alignment):
        return not any(value for turn, value in self._latest.items()
                       if packets.switch_index(turn + alignment) in UNUSED_INDEXES)

    def all_equal(self):
        """Tell whether every switch has the same value, in which case the alignment does not matter."""
        return len(self._latest) >= ENOUGH_TURNS and len(set(self._latest.values())) == 1
