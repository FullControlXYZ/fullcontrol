"""Wobble helpers.

Radial wobble and z wobble use the same sinusoidal formula (deterministic,
seeded by nothing — the formula is fully determined by the project document):

    delta = amplitudeMm * envelope(u) * sin(lobes * theta + perTurnPhaseDeg * turns + phaseDeg)

where theta is the world path angle (radians), turns is the continuous
turn coordinate and u is the height fraction (0 at the bottom, 1 at the top).
The envelope (constant | taperIn | taperOut | bell | sine) scales the
amplitude with height so oscillations fade in/out instead of running
uniformly top to bottom.

A seeded value-noise utility is provided for future non-sinusoidal generators
(e.g. lattice/weave); it is deterministic across runs and platforms (pure
32-bit integer math) and takes the seed explicitly from its caller.
No `random` module anywhere in this package.
"""

from __future__ import annotations

import math

_ENVELOPES = ("constant", "taperIn", "taperOut", "bell", "sine")


def envelope_at(kind: str, u: float) -> float:
    """Envelope factor in [0, 1] applied to the wobble amplitude at height u.

    constant: 1.0 (uniform, the historical behavior)
    taperIn:  smoothstep(u) — fades in from the bottom
    taperOut: smoothstep(1 - u) — fades out toward the top
    bell:     sin(pi * u) — peaks at mid-height
    sine:     (1 + sin(2 * pi * u)) / 2 — peaks at u=0.25, zero at u=0.75
    """
    if kind == "constant":
        return 1.0
    if kind == "taperIn":
        return _smoothstep(max(0.0, min(1.0, u)))
    if kind == "taperOut":
        return _smoothstep(max(0.0, min(1.0, 1.0 - u)))
    if kind == "bell":
        return math.sin(math.pi * max(0.0, min(1.0, u)))
    if kind == "sine":
        return (1.0 + math.sin(2.0 * math.pi * max(0.0, min(1.0, u)))) / 2.0
    raise ValueError(f"unknown envelope kind '{kind}' (expected one of {_ENVELOPES})")


def _wobble_delta(amplitude_mm: float, lobes: float, per_turn_phase_deg: float, phase_deg: float, theta: float, turns: float) -> float:
    return amplitude_mm * math.sin(lobes * theta + math.radians(per_turn_phase_deg) * turns + math.radians(phase_deg))


def radial_wobble_dr(amplitude_mm: float, lobes: float, per_turn_phase_deg: float, phase_deg: float, theta: float, turns: float, u: float | None = None, envelope: str = "constant", source: str = "sine", scale: float = 1.0, octaves: int = 1, seed: int = 0) -> float:
    """Radial wobble in mm (world-space)."""
    if source == "noise":
        return _noise_wobble_delta(amplitude_mm, scale, octaves, seed, theta, turns, u, envelope)
    if source != "sine":
        raise ValueError(f"unknown wobble source '{source}' (expected sine | noise)")
    return _delta_with_envelope(amplitude_mm, lobes, per_turn_phase_deg, phase_deg, theta, turns, u, envelope)


def z_wobble_dz(amplitude_mm: float, lobes: float, per_turn_phase_deg: float, phase_deg: float, theta: float, turns: float, u: float | None = None, envelope: str = "constant", source: str = "sine", scale: float = 1.0, octaves: int = 1, seed: int = 0) -> float:
    """Z wobble in mm (world-space)."""
    if source == "noise":
        return _noise_wobble_delta(amplitude_mm, scale, octaves, seed, theta, turns, u, envelope)
    if source != "sine":
        raise ValueError(f"unknown wobble source '{source}' (expected sine | noise)")
    return _delta_with_envelope(amplitude_mm, lobes, per_turn_phase_deg, phase_deg, theta, turns, u, envelope)


def _delta_with_envelope(amplitude_mm: float, lobes: float, per_turn_phase_deg: float, phase_deg: float, theta: float, turns: float, u: float | None, envelope: str) -> float:
    if envelope == "constant":
        eff = amplitude_mm
    else:
        if u is None:
            raise ValueError(f"envelope '{envelope}' requires u (height fraction)")
        eff = amplitude_mm * envelope_at(envelope, u)
    return _wobble_delta(eff, lobes, per_turn_phase_deg, phase_deg, theta, turns)


def _noise_wobble_delta(amplitude_mm: float, scale: float, octaves: int, seed: int, theta: float, turns: float, u: float | None, envelope: str) -> float:
    """Noise-source wobble: fbm over a seeded 3D value-noise field.

    The displacement is a smooth, organic function of the world path angle
    (theta), the continuous turn coordinate and the height fraction (u) —
    deterministic given (scale, octaves, seed), so preview and export agree.
    The envelope scales the amplitude with height, exactly like the sine path.
    """
    if envelope == "constant":
        eff = amplitude_mm
    else:
        if u is None:
            raise ValueError(f"envelope '{envelope}' requires u (height fraction)")
        eff = amplitude_mm * envelope_at(envelope, u)
    n = _fbm_noise(scale, octaves, seed, theta, turns, u if u is not None else 0.0)
    return eff * (2.0 * n - 1.0)


def _fbm_noise(scale: float, octaves: int, seed: int, theta: float, turns: float, u: float) -> float:
    """Fractional-octave seeded value noise in [0, 1] (normalized)."""
    n = 0.0
    amp = 1.0
    total = 0.0
    freq = 1.0
    for _ in range(octaves):
        n += amp * seeded_value_noise_3d(theta * scale * freq, turns * scale * freq, u * scale, seed)
        total += amp
        amp *= 0.5
        freq *= 2.0
    return n / total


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
