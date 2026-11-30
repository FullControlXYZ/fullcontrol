"""Twist helpers.

Keyframe rotation and continuous per-turn twist are applied in the pipeline;
this module provides the pure rotation primitive and the continuous twist
formula. No FullControl, no numpy, no I/O.
"""

from __future__ import annotations

import math
from typing import Sequence, Tuple

Point2 = Tuple[float, float]


def apply_rotation(points: Sequence[Point2], angle_deg: float) -> list:
    """Rotate 2D points around the origin by angle_deg (counterclockwise)."""
    rad = math.radians(angle_deg)
    c, s = math.cos(rad), math.sin(rad)
    return [(x * c - y * s, x * s + y * c) for x, y in points]


def continuous_twist_deg(per_turn_deg: float, turns: float) -> float:
    """Continuous twist in degrees: per_turn_deg applied per turn coordinate."""
    return per_turn_deg * turns
