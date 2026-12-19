"""Small numeric helpers shared by the logic modules."""

import math


def round_half_up(value: float) -> int:
    """Round like JavaScript's ``Math.round`` (halves go up), not Python's banker's rounding."""
    return math.floor(value + 0.5)
