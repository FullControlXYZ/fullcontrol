"""Wobble helpers.

Radial wobble and z wobble use the same sinusoidal formula (deterministic,
seeded by nothing — the formula is fully determined by the project document):

    dr / dz = amplitudeMm * sin(lobes * theta + perTurnPhaseDeg * turns + phaseDeg)

where theta is the world path angle (radians) and turns is the continuous
turn coordinate. A seeded value-noise utility is provided for future
non-sinusoidal generators (e.g. lattice/weave); it is deterministic across
runs and platforms (pure 32-bit integer math) and takes the seed explicitly
from its caller. No `random` module anywhere in this package.
"""

from __future__ import annotations

import math


def _wobble_delta(amplitude_mm: float, lobes: float, per_turn_phase_deg: float, phase_deg: float, theta: float, turns: float) -> float:
    return amplitude_mm * math.sin(lobes * theta + math.radians(per_turn_phase_deg) * turns + math.radians(phase_deg))


def radial_wobble_dr(amplitude_mm: float, lobes: float, per_turn_phase_deg: float, phase_deg: float, theta: float, turns: float) -> float:
    """Radial wobble in mm (world-space)."""
    return _wobble_delta(amplitude_mm, lobes, per_turn_phase_deg, phase_deg, theta, turns)


def z_wobble_dz(amplitude_mm: float, lobes: float, per_turn_phase_deg: float, phase_deg: float, theta: float, turns: float) -> float:
    """Z wobble in mm (world-space)."""
    return _wobble_delta(amplitude_mm, lobes, per_turn_phase_deg, phase_deg, theta, turns)


def _hash_2d(ix: int, iy: int, seed: int) -> int:
    """Deterministic 32-bit hash of a 2D integer lattice coordinate."""
    h = (ix * 374761393 + iy * 668265263 + seed * 1442695041) & 0xFFFFFFFF
    h = ((h ^ (h >> 13)) * 1274126177) & 0xFFFFFFFF
    h = (h ^ (h >> 16)) & 0xFFFFFFFF
    return h


def _hash_3d(ix: int, iy: int, iz: int, seed: int) -> int:
    h = (ix * 374761393 + iy * 668265263 + iz * 2246822519 + seed * 1442695041) & 0xFFFFFFFF
    h = ((h ^ (h >> 13)) * 1274126177) & 0xFFFFFFFF
    h = (h ^ (h >> 16)) & 0xFFFFFFFF
    return h


def _smoothstep(t: float) -> float:
    return t * t * (3.0 - 2.0 * t)


def seeded_value_noise_2d(x: float, y: float, seed: int) -> float:
    """Deterministic 2D value noise in [0, 1] (bilinear with smoothstep)."""
    if not math.isfinite(x) or not math.isfinite(y):
        raise ValueError("seeded_value_noise_2d: coordinates must be finite")
    seed = int(seed) & 0xFFFFFFFF
    ix = math.floor(x)
    iy = math.floor(y)
    fx = x - ix
    fy = y - iy
    u = _smoothstep(fx)
    v = _smoothstep(fy)

    def corner(dx: int, dy: int) -> float:
        return _hash_2d(ix + dx, iy + dy, seed) / float(1 << 32)

    return (
        (corner(0, 0) + (corner(1, 0) - corner(0, 0)) * u) * (1.0 - v)
        + (corner(0, 1) + (corner(1, 1) - corner(0, 1)) * u) * v
    )


def seeded_value_noise_3d(x: float, y: float, z: float, seed: int) -> float:
    """Deterministic 3D value noise in [0, 1] (trilinear with smoothstep)."""
    if not (math.isfinite(x) and math.isfinite(y) and math.isfinite(z)):
        raise ValueError("seeded_value_noise_3d: coordinates must be finite")
    seed = int(seed) & 0xFFFFFFFF
    ix = math.floor(x)
    iy = math.floor(y)
    iz = math.floor(z)
    fx = x - ix
    fy = y - iy
    fz = z - iz
    u = _smoothstep(fx)
    v = _smoothstep(fy)
    w = _smoothstep(fz)

    def corner(dx: int, dy: int, dz: int) -> float:
        return _hash_3d(ix + dx, iy + dy, iz + dz, seed) / float(1 << 32)

    return (
        (corner(0, 0, 0) + (corner(1, 0, 0) - corner(0, 0, 0)) * u) * (1.0 - v) * (1.0 - w)
        + (corner(0, 1, 0) + (corner(1, 1, 0) - corner(0, 1, 0)) * u) * v * (1.0 - w)
        + (corner(0, 0, 1) + (corner(1, 0, 1) - corner(0, 0, 1)) * u) * (1.0 - v) * w
        + (corner(0, 1, 1) + (corner(1, 1, 1) - corner(0, 1, 1)) * u) * v * w
    )
