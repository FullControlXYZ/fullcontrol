"""Section construction: sample a star-shaped radial function into a closed loop.

All functions are pure. `sample` produces equal-theta-step points;
`resample_arc_length` re-parametrizes a closed loop at equal arc length;
`align_start_angle` cyclically shifts a loop so its first feature (the
maximum-radius point) matches the reference loop's first feature. The
pipeline works with equal-theta sampling (exact for star-shaped sections);
the resampled-loop machinery is provided for non-star-shaped sections and
for the pointwise morph primitive in morph.py.
"""

from __future__ import annotations

import math
from typing import Callable, List, Sequence, Tuple

Point2 = Tuple[float, float]


def sample(radial_fn: Callable[[float], float], n: int) -> List[Point2]:
    """n points at equal-theta steps, closed (index 0 at theta = 0)."""
    if n < 3:
        raise ValueError(f"sample: n must be >= 3, got {n}")
    pts: List[Point2] = []
    for i in range(n):
        theta = 2.0 * math.pi * i / n
        r = radial_fn(theta)
        pts.append((r * math.cos(theta), r * math.sin(theta)))
    return pts


def resample_arc_length(points: Sequence[Point2], n: int) -> List[Point2]:
    """Re-parametrize a closed loop to n points at equal arc length."""
    if n < 3:
        raise ValueError(f"resample_arc_length: n must be >= 3, got {n}")
    m = len(points)
    if m < 3:
        raise ValueError(f"resample_arc_length: need at least 3 points, got {m}")

    # Cumulative arc length along the closed loop.
    cum = [0.0]
    for i in range(m):
        x1, y1 = points[i]
        x2, y2 = points[(i + 1) % m]
        cum.append(cum[-1] + math.hypot(x2 - x1, y2 - y1))
    total = cum[-1]
    if total <= 0.0:
        raise ValueError("resample_arc_length: loop has zero arc length")

    out: List[Point2] = []
    seg_idx = 0
    for i in range(n):
        target = total * i / n
        while seg_idx < m - 1 and cum[seg_idx + 1] < target:
            seg_idx += 1
        x1, y1 = points[seg_idx]
        x2, y2 = points[(seg_idx + 1) % m]
        seg_len = cum[seg_idx + 1] - cum[seg_idx]
        w = 0.0 if seg_len <= 0.0 else (target - cum[seg_idx]) / seg_len
        w = min(1.0, max(0.0, w))
        out.append((x1 + (x2 - x1) * w, y1 + (y2 - y1) * w))
    return out


def align_start_angle(points: Sequence[Point2], reference: Sequence[Point2]) -> List[Point2]:
    """Cyclically shift `points` so its first feature (max-radius point)
    matches the reference loop's first feature.

    The returned list is a new list; the geometric orientation is unchanged
    (the caller applies rotation separately).
    """
    if len(points) != len(reference):
        raise ValueError("align_start_angle: loops must have equal length")
    ref_max = max(range(len(reference)), key=lambda i: reference[i][0] ** 2 + reference[i][1] ** 2)
    pts_max = max(range(len(points)), key=lambda i: points[i][0] ** 2 + points[i][1] ** 2)
    shift = (pts_max - ref_max) % len(points)
    if shift == 0:
        return list(points)
    return [points[(i + shift) % len(points)] for i in range(len(points))]
