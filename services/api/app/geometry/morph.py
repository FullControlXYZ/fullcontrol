"""Keyframe morph track.

A design carries an ordered list of keyframes: {heightFraction, rotationDeg,
easing, shape}. At normalized height u in [0, 1], the track interpolates
between the bracketing keyframes. The easing stored on keyframe i governs
the segment [i, i+1] (the last keyframe's easing is unused).

Two equivalent views of the interpolated section are provided:
  - `track_at`: the radial function of the interpolated section (used by the
    toolpath generator; exact for star-shaped sections and cheap).
  - `morph` / `evaluate_track`: the pointwise pointwise-on-loops primitive
    and the sampled-section view used by the scrubber and ghost rings.

Feature alignment: the second shape's angular phase is shifted so its
maximum-radius feature matches the first shape's maximum-radius feature.
This is the documented refinement of the plan's max-curvature start: it is
deterministic for every supported shape kind (including featureless circles,
which tie-break to index 0) and keeps shapes from swimming during the morph.
"""

from __future__ import annotations

import math
from typing import Callable, Dict, List, Mapping, Sequence, Tuple

from .shapes import GeometryError, expression, fourier, polygon, superformula

Point2 = Tuple[float, float]


def easing_fn(name: str) -> Callable[[float], float]:
    """Named easing functions, t in [0, 1] -> eased value in [0, 1]."""
    if name == "linear":
        return lambda t: t
    if name == "smoothstep":
        return lambda t: t * t * (3.0 - 2.0 * t)
    if name == "ease_in":
        return lambda t: t * t
    if name == "ease_out":
        return lambda t: 1.0 - (1.0 - t) * (1.0 - t)
    if name == "hold":
        return lambda t: 0.0 if t < 1.0 else 1.0
    raise GeometryError(f"unknown easing '{name}' (expected linear, smoothstep, ease_in, ease_out, hold)")


def shape_radial_fn(shape: Mapping) -> Callable[[float], float]:
    """Build the radial function for a shape record (a tagged union on `kind`)."""
    kind = shape.get("kind")
    if kind == "superformula":
        return superformula(shape["m"], shape["a"], shape["b"], shape["n1"], shape["n2"], shape["n3"])
    if kind == "fourier":
        return fourier(shape["baseRadiusMm"], shape.get("harmonics", []))
    if kind == "polygon":
        return polygon(shape["sides"], shape.get("cornerRadiusMm", 0.0))
    if kind == "expression":
        return expression(shape["expression"])
    raise GeometryError(f"unknown shape kind '{kind}' (expected superformula, fourier, polygon, expression)")


def _feature_angle(radial_fn: Callable[[float], float], samples: int = 256) -> float:
    """Angle (radians) of the maximum-radius feature, sampled deterministically."""
    best_angle = 0.0
    best_radius = -math.inf
    for i in range(samples):
        theta = 2.0 * math.pi * i / samples
        r = radial_fn(theta)
        if r > best_radius:
            best_radius = r
            best_angle = theta
    return best_angle


def _segment_at(keyframes: Sequence[Mapping], u: float) -> Tuple[int, float, float]:
    """Locate u: returns (segment_index, local_t, eased_t)."""
    if u <= keyframes[0]["heightFraction"]:
        return 0, 0.0, 0.0
    if u >= keyframes[-1]["heightFraction"]:
        return len(keyframes) - 2, 1.0, 1.0
    for i in range(len(keyframes) - 1):
        h0 = keyframes[i]["heightFraction"]
        h1 = keyframes[i + 1]["heightFraction"]
        if h0 <= u < h1:
            t = (u - h0) / (h1 - h0)
            return i, t, easing_fn(keyframes[i].get("easing", "smoothstep"))(t)
    return len(keyframes) - 2, 1.0, 1.0


class KeyframeTrack:
    """Precomputed keyframe morph track.

    The expensive per-segment work (building both shape radial functions and
    the feature-alignment delta) is done once; evaluate(u) is then cheap —
    two radial function calls and a lerp.
    """

    def __init__(self, keyframes: Sequence[Mapping], blend_mode: str = "radius", blend_exponent: float = 1.0):
        if len(keyframes) < 2:
            raise GeometryError("morph track needs at least 2 keyframes")
        if blend_mode not in ("radius", "cartesian", "superellipse"):
            raise GeometryError(f"unknown blend mode '{blend_mode}' (expected radius, cartesian, superellipse)")
        if isinstance(blend_exponent, bool) or not isinstance(blend_exponent, (int, float)) or not 1.0 <= blend_exponent <= 8.0:
            raise GeometryError(f"blend exponent must be in [1.0, 8.0], got {blend_exponent!r}")
        self.keyframes = list(keyframes)
        self.blend_mode = blend_mode
        self.blend_exponent = float(blend_exponent)
        self._segments = []
        for i in range(len(self.keyframes) - 1):
            kf_a = self.keyframes[i]
            kf_b = self.keyframes[i + 1]
            r_a = shape_radial_fn(kf_a["shape"])
            r_b = shape_radial_fn(kf_b["shape"])
            delta = _feature_angle(r_a) - _feature_angle(r_b)
            self._segments.append({
                "r_a": r_a,
                "r_b": r_b,
                "delta": delta,
                "rotation_a": kf_a.get("rotationDeg", 0.0),
                "rotation_b": kf_b.get("rotationDeg", 0.0),
                "scale_x_a": float(kf_a.get("scaleX", 1.0)),
                "scale_x_b": float(kf_b.get("scaleX", 1.0)),
                "scale_y_a": float(kf_a.get("scaleY", 1.0)),
                "scale_y_b": float(kf_b.get("scaleY", 1.0)),
                "h0": kf_a["heightFraction"],
                "h1": kf_b["heightFraction"],
                "easing": kf_a.get("easing", "smoothstep"),
            })

    def evaluate(self, u: float):
        """Returns {radial_fn, rotation_deg, scale_x, scale_y, segment_index, eased_t}."""
        u = max(0.0, min(1.0, u))
        keyframes = self.keyframes
        if u <= keyframes[0]["heightFraction"]:
            seg = self._segments[0]
            return {
                "radial_fn": seg["r_a"],
                "rotation_deg": seg["rotation_a"],
                "scale_x": seg["scale_x_a"],
                "scale_y": seg["scale_y_a"],
                "segment_index": 0,
                "eased_t": 0.0,
            }
        if u >= keyframes[-1]["heightFraction"]:
            seg = self._segments[-1]
            return {
                "radial_fn": seg["r_b"],
                "rotation_deg": seg["rotation_b"],
                "scale_x": seg["scale_x_b"],
                "scale_y": seg["scale_y_b"],
                "segment_index": len(self._segments) - 1,
                "eased_t": 1.0,
            }
        for i, seg in enumerate(self._segments):
            h0, h1 = seg["h0"], seg["h1"]
            if h0 <= u < h1:
                t = (u - h0) / (h1 - h0)
                eased_t = easing_fn(seg["easing"])(t)
                r_a = seg["r_a"]
                r_b = seg["r_b"]
                delta = seg["delta"]

                blend_mode = self.blend_mode
                blend_exponent = self.blend_exponent

                def radial(phi, r_a=r_a, r_b=r_b, delta=delta, eased_t=eased_t, blend_mode=blend_mode, blend_exponent=blend_exponent):
                    if blend_mode == "cartesian":
                        # Pointwise interpolation in cartesian space (NO feature
                        # alignment — the shapes morph in their natural phase, so
                        # the peaks sweep during the morph), then the radius.
                        ra = r_a(phi)
                        rb = r_b(phi)
                        ax = ra * math.cos(phi)
                        ay = ra * math.sin(phi)
                        bx = rb * math.cos(phi)
                        by = rb * math.sin(phi)
                        px = ax + (bx - ax) * eased_t
                        py = ay + (by - ay) * eased_t
                        return math.hypot(px, py)
                    if blend_mode == "superellipse":
                        # Weighted L-norm blend — metaball-like bulging between very different shapes.
                        ra = r_a(phi)
                        rb = r_b(phi - delta)
                        return (ra ** blend_exponent * (1.0 - eased_t) + rb ** blend_exponent * eased_t) ** (1.0 / blend_exponent)
                    # radius (default) — feature-aligned linear blend of radii
                    return r_a(phi) + (r_b(phi - delta) - r_a(phi)) * eased_t

                rotation_deg = seg["rotation_a"] + (seg["rotation_b"] - seg["rotation_a"]) * eased_t
                scale_x = seg["scale_x_a"] + (seg["scale_x_b"] - seg["scale_x_a"]) * eased_t
                scale_y = seg["scale_y_a"] + (seg["scale_y_b"] - seg["scale_y_a"]) * eased_t
                return {
                    "radial_fn": radial,
                    "rotation_deg": rotation_deg,
                    "scale_x": scale_x,
                    "scale_y": scale_y,
                    "segment_index": i,
                    "eased_t": eased_t,
                }
        seg = self._segments[-1]
        return {
            "radial_fn": seg["r_b"],
            "rotation_deg": seg["rotation_b"],
            "scale_x": seg["scale_x_b"],
            "scale_y": seg["scale_y_b"],
            "segment_index": len(self._segments) - 1,
            "eased_t": 1.0,
        }


def track_at(keyframes: Sequence[Mapping], u: float, blend_mode: str = "radius", blend_exponent: float = 1.0):
    """Radial function + rotationDeg + scaleX/scaleY of the interpolated section.

    Returns {radial_fn, rotation_deg, scale_x, scale_y, segment_index, eased_t}.
    """
    return KeyframeTrack(keyframes, blend_mode, blend_exponent).evaluate(u)


def morph(points_a: Sequence[Point2], points_b: Sequence[Point2], t: float, easing: str = "smoothstep") -> List[Point2]:
    """Pointwise interpolation of two aligned, equal-length loops.

    This is the plan's general pointwise primitive (used with
    resample_arc_length + align_start_angle for non-star-shaped sections).
    """
    if len(points_a) != len(points_b):
        raise ValueError("morph: loops must have equal length")
    if len(points_a) < 3:
        raise ValueError("morph: need at least 3 points")
    e = easing_fn(easing)(t)
    return [(a[0] + (b[0] - a[0]) * e, a[1] + (b[1] - a[1]) * e) for a, b in zip(points_a, points_b)]


def evaluate_track(keyframes: Sequence[Mapping], u: float, samples: int = 256, blend_mode: str = "radius", blend_exponent: float = 1.0) -> Dict:
    """Sampled section at height u (star-shaped, equal-theta steps).

    Returns {section, segmentIndex, easedT, rotationDeg} where `section` is a
    list of (x, y) points in shape space (apply rotation separately).
    """
    if samples < 3:
        raise ValueError("evaluate_track: samples must be >= 3")
    tracked = track_at(keyframes, u, blend_mode, blend_exponent)
    radial = tracked["radial_fn"]
    rotation_deg = tracked["rotation_deg"]
    scale_x = tracked["scale_x"]
    scale_y = tracked["scale_y"]
    segment_index = tracked["segment_index"]
    eased_t = tracked["eased_t"]
    section: List[Point2] = []
    for i in range(samples):
        theta = 2.0 * math.pi * i / samples
        r = radial(theta)
        section.append((r * scale_x * math.cos(theta), r * scale_y * math.sin(theta)))
    return {
        "section": section,
        "segmentIndex": segment_index,
        "easedT": eased_t,
        "rotationDeg": rotation_deg,
        "scaleX": scale_x,
        "scaleY": scale_y,
    }
