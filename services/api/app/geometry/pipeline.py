"""Point generation: combine the morph track, silhouette envelope, twist,
wobble, and the continuous-rise helical path into one list of (x, y, z) points.

Pure function of the design document. No FullControl, no numpy, no I/O.

Model (same structure as the ripple-mesh generator):
  - turn coordinate t_turn in [0, total_turns], theta = 2*pi*t_turn + startAngle
  - height fraction u = t_turn / total_turns, z = u * heightMm
  - keyframe track at u gives the interpolated section (radial fn + rotationDeg)
  - rotation_total_deg = keyframe rotation + twistPerTurnDeg * t_turn
  - phi = theta - rotation_total_deg (section angle)
  - r = R(z) * section_r(phi)  [silhouette scale envelope, linear interp]
  - r += radial wobble (mm, world-space, function of theta and t_turn)
  - z_out = z + z wobble (mm, world-space)

`resolution="draft"` caps the point count at DRAFT_MAX_POINTS (the same cap
the TypeScript core uses); the viewer decimates further for rendering.
"""

from __future__ import annotations

import math
from typing import Dict, List, Mapping, Sequence, Tuple

from .expr import Expr
from .morph import KeyframeTrack, track_at
from .shapes import GeometryError
from .twist import continuous_twist_deg
from .wobble import envelope_at, radial_wobble_dr, z_wobble_dz

Point3 = Tuple[float, float, float]

#: Draft-resolution cap on generated points (same cap as the TS core).
DRAFT_MAX_POINTS = 40_000

_VALID_EASING = {"linear", "smoothstep", "ease_in", "ease_out", "hold"}


def _require_finite(value, name, context):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise GeometryError(f"{context}: {name} must be a number, got {type(value).__name__}")
    v = float(value)
    if not math.isfinite(v):
        raise GeometryError(f"{context}: {name} must be finite, got {v!r}")
    return v


def _validate_design(design: Mapping) -> Dict:
    if not isinstance(design, Mapping):
        raise GeometryError("design must be a mapping")
    height = _require_finite(design.get("heightMm"), "heightMm", "design")
    if height <= 0:
        raise GeometryError(f"design: heightMm must be > 0, got {height}")

    profile_raw = design.get("profile")
    if not isinstance(profile_raw, Sequence) or len(profile_raw) < 1:
        raise GeometryError("design: profile must contain at least 1 point")
    profile = []
    for i, p in enumerate(profile_raw):
        if not isinstance(p, Mapping):
            raise GeometryError(f"design: profile[{i}] must be a mapping")
        frac = _require_finite(p.get("heightFraction"), "heightFraction", f"design.profile[{i}]")
        radius = _require_finite(p.get("radiusMm"), "radiusMm", f"design.profile[{i}]")
        if not 0.0 <= frac <= 1.0:
            raise GeometryError(f"design: profile[{i}].heightFraction must be in [0, 1], got {frac}")
        if radius <= 0.0:
            raise GeometryError(f"design: profile[{i}].radiusMm must be > 0, got {radius}")
        profile.append({"heightFraction": frac, "radiusMm": radius})
    profile.sort(key=lambda p: p["heightFraction"])
    fractions = [p["heightFraction"] for p in profile]
    if len(set(fractions)) != len(fractions):
        raise GeometryError("design: profile contains duplicate heightFraction values")

    rise = _require_finite(design.get("risePerTurnMm"), "risePerTurnMm", "design")
    if rise <= 0:
        raise GeometryError(f"design: risePerTurnMm must be > 0, got {rise}")
    total_turns = height / rise
    if total_turns < 1.0:
        raise GeometryError(
            f"design: risePerTurnMm ({rise}) exceeds the total height ({height}); the spiral needs at least one turn"
        )

    start_angle = _require_finite(design.get("startAngleDeg", 0.0), "startAngleDeg", "design")

    segments_per_turn = design.get("segmentsPerTurn", 96)
    if isinstance(segments_per_turn, bool) or not isinstance(segments_per_turn, int):
        raise GeometryError(f"design: segmentsPerTurn must be an int, got {segments_per_turn!r}")
    if segments_per_turn < 4:
        raise GeometryError(f"design: segmentsPerTurn must be >= 4, got {segments_per_turn}")

    keyframes_raw = design.get("keyframes")
    if not isinstance(keyframes_raw, Sequence) or len(keyframes_raw) < 2:
        raise GeometryError("design: keyframes must contain at least 2 keyframes")
    keyframes = []
    for i, kf in enumerate(keyframes_raw):
        if not isinstance(kf, Mapping):
            raise GeometryError(f"design: keyframes[{i}] must be a mapping")
        frac = _require_finite(kf.get("heightFraction"), "heightFraction", f"design.keyframes[{i}]")
        if not 0.0 <= frac <= 1.0:
            raise GeometryError(f"design: keyframes[{i}].heightFraction must be in [0, 1], got {frac}")
        rotation = _require_finite(kf.get("rotationDeg", 0.0), "rotationDeg", f"design.keyframes[{i}]")
        easing = kf.get("easing", "smoothstep")
        if not isinstance(easing, str) or easing not in _VALID_EASING:
            raise GeometryError(
                f"design: keyframes[{i}].easing must be one of {sorted(_VALID_EASING)}, got {easing!r}"
            )
        shape = kf.get("shape")
        if not isinstance(shape, Mapping):
            raise GeometryError(f"design: keyframes[{i}].shape must be a mapping")
        scale_x = _validate_scale(kf.get("scaleX", 1.0), "scaleX", frac)
        scale_y = _validate_scale(kf.get("scaleY", 1.0), "scaleY", frac)
        keyframes.append({"heightFraction": frac, "rotationDeg": rotation, "easing": easing, "shape": shape, "scaleX": scale_x, "scaleY": scale_y})
    blend_mode = design.get("blendMode", "radius")
    if not isinstance(blend_mode, str) or blend_mode not in ("radius", "cartesian", "superellipse"):
        raise GeometryError(f"design: blendMode must be one of [radius, cartesian, superellipse], got {blend_mode!r}")
    blend_exponent = _require_finite(design.get("blendExponent", 1.0), "blendExponent", "design")
    if blend_exponent < 1.0 or blend_exponent > 8.0:
        raise GeometryError(f"design: blendExponent must be in [1.0, 8.0], got {blend_exponent}")

    keyframes.sort(key=lambda k: k["heightFraction"])
    kf_fracs = [k["heightFraction"] for k in keyframes]
    for i in range(1, len(kf_fracs)):
        if kf_fracs[i] <= kf_fracs[i - 1]:
            raise GeometryError("design: keyframes must have strictly increasing heightFraction values")
    if kf_fracs[0] != 0.0 or kf_fracs[-1] != 1.0:
        raise GeometryError("design: keyframes must start at heightFraction 0.0 and end at 1.0")

    twist_per_turn = _require_finite(design.get("twistPerTurnDeg", 0.0), "twistPerTurnDeg", "design")

    radial_wobble = _validate_wobble(design.get("radialWobble"), "radialWobble")
    z_wobble = _validate_wobble(design.get("zWobble"), "zWobble")
    height_modulation = _validate_height_modulation(design.get("heightModulation"))
    theta_warp = _validate_theta_warp(design.get("thetaWarp"))
    twist_oscillation = _validate_twist_oscillation(design.get("twistOscillation"))

    return {
        "heightMm": height,
        "profile": profile,
        "risePerTurnMm": rise,
        "totalTurns": total_turns,
        "startAngleDeg": start_angle,
        "segmentsPerTurn": segments_per_turn,
        "keyframes": keyframes,
        "twistPerTurnDeg": twist_per_turn,
        "radialWobble": radial_wobble,
        "zWobble": z_wobble,
        "heightModulation": height_modulation,
        "thetaWarp": theta_warp,
        "twistOscillation": twist_oscillation,
        "blendMode": blend_mode,
        "blendExponent": blend_exponent,
    }


_VALID_ENVELOPES = ("constant", "taperIn", "taperOut", "bell", "sine")
_VALID_SOURCES = ("sine", "noise")


def _validate_wobble(value, name):
    if value is None:
        return None
    if not isinstance(value, Mapping):
        raise GeometryError(f"design: {name} must be a mapping or null")
    amplitude = _require_finite(value.get("amplitudeMm"), "amplitudeMm", f"design.{name}")
    if amplitude < 0.0:
        raise GeometryError(f"design: {name}.amplitudeMm must be >= 0, got {amplitude}")
    lobes = _require_finite(value.get("lobes"), "lobes", f"design.{name}")
    if lobes < 0.0:
        raise GeometryError(f"design: {name}.lobes must be >= 0, got {lobes}")
    phase = _require_finite(value.get("phaseDeg", 0.0), "phaseDeg", f"design.{name}")
    per_turn = _require_finite(value.get("perTurnPhaseDeg", 0.0), "perTurnPhaseDeg", f"design.{name}")
    envelope = value.get("envelope", "constant")
    if not isinstance(envelope, str) or envelope not in _VALID_ENVELOPES:
        raise GeometryError(f"design: {name}.envelope must be one of {_VALID_ENVELOPES}, got {envelope!r}")
    source = value.get("source", "sine")
    if not isinstance(source, str) or source not in _VALID_SOURCES:
        raise GeometryError(f"design: {name}.source must be one of {_VALID_SOURCES}, got {source!r}")
    scale = _require_finite(value.get("scale", 1.0), "scale", f"design.{name}")
    if scale < 0.1 or scale > 10.0:
        raise GeometryError(f"design: {name}.scale must be in [0.1, 10.0], got {scale}")
    octaves = value.get("octaves", 1)
    if isinstance(octaves, bool) or not isinstance(octaves, int) or octaves < 1 or octaves > 6:
        raise GeometryError(f"design: {name}.octaves must be an int in [1, 6], got {octaves!r}")
    seed = value.get("seed", 0)
    if isinstance(seed, bool) or not isinstance(seed, int) or seed < 0:
        raise GeometryError(f"design: {name}.seed must be an int >= 0, got {seed!r}")
    return {
        "amplitudeMm": amplitude,
        "lobes": lobes,
        "phaseDeg": phase,
        "perTurnPhaseDeg": per_turn,
        "envelope": envelope,
        "source": source,
        "scale": scale,
        "octaves": octaves,
        "seed": seed,
    }


def _validate_theta_warp(value):
    if value is None:
        return None
    if not isinstance(value, Mapping):
        raise GeometryError("design: thetaWarp must be a mapping or null")
    expression = value.get("expression")
    if not isinstance(expression, str) or not expression.strip():
        raise GeometryError("design: thetaWarp.expression must be a non-empty string")
    try:
        Expr(expression)
    except GeometryError as exc:
        raise GeometryError(f"design: thetaWarp: {exc}") from exc
    return {"expression": expression}


def _validate_scale(value, name, height_fraction):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise GeometryError(f"design: keyframe ({height_fraction:.2f}): {name} must be a number, got {value!r}")
    v = float(value)
    if v < 0.1 or v > 3.0:
        raise GeometryError(f"design: keyframe ({height_fraction:.2f}): {name} must be in [0.1, 3.0], got {v}")
    return v


def _validate_twist_oscillation(value):
    if value is None:
        return None
    if not isinstance(value, Mapping):
        raise GeometryError("design: twistOscillation must be a mapping or null")
    amplitude = value.get("amplitudeDeg", value.get("amplitude_deg"))
    cycles = value.get("cycles")
    phase = value.get("phaseDeg", value.get("phase_deg", 0.0))
    for name, v in (("amplitudeDeg", amplitude), ("cycles", cycles), ("phaseDeg", phase)):
        if isinstance(v, bool) or not isinstance(v, (int, float)):
            raise GeometryError(f"design: twistOscillation.{name} must be a number, got {v!r}")
    amplitude = float(amplitude)
    cycles = float(cycles)
    phase = float(phase)
    if amplitude < 0.0 or amplitude > 360.0:
        raise GeometryError(f"design: twistOscillation.amplitudeDeg must be in [0, 360], got {amplitude}")
    if cycles < 0.0 or cycles > 20.0:
        raise GeometryError(f"design: twistOscillation.cycles must be in [0, 20], got {cycles}")
    if phase < -360.0 or phase > 360.0:
        raise GeometryError(f"design: twistOscillation.phaseDeg must be in [-360, 360], got {phase}")
    return {"amplitudeDeg": amplitude, "cycles": cycles, "phaseDeg": phase}


def _twist_oscillation_deg(value, u: float) -> float:
    if value is None:
        return 0.0
    return value["amplitudeDeg"] * math.sin(2.0 * math.pi * value["cycles"] * u + math.radians(value["phaseDeg"]))


def _validate_height_modulation(value):
    """Validate the optional height-modulation layer.

    The expression is parsed at design-validation time (once per generation,
    never per point) and replayed per point by the caller. Returns the
    validated mapping or None.
    """
    if value is None:
        return None
    if not isinstance(value, Mapping):
        raise GeometryError("design: heightModulation must be a mapping or null")
    expression = value.get("expression")
    if not isinstance(expression, str) or not expression.strip():
        raise GeometryError("design: heightModulation.expression must be a non-empty string")
    # Parse once here to surface errors before any point is generated.
    try:
        Expr(expression)
    except GeometryError as exc:
        raise GeometryError(f"design: heightModulation: {exc}") from exc
    return {"expression": expression}


def _silhouette_radius_fn(profile: Sequence[Mapping], height_mm: float):
    fractions = [p["heightFraction"] for p in profile]
    radii = [p["radiusMm"] for p in profile]

    def radius_at(z_mm: float) -> float:
        frac = max(0.0, min(1.0, z_mm / height_mm))
        if frac <= fractions[0]:
            return radii[0]
        if frac >= fractions[-1]:
            return radii[-1]
        for i in range(1, len(profile)):
            f0, f1 = fractions[i - 1], fractions[i]
            if frac <= f1:
                span = f1 - f0
                w = 0.0 if span == 0 else (frac - f0) / span
                return radii[i - 1] + w * (radii[i] - radii[i - 1])
        return radii[-1]

    return radius_at


def generate_points(design: Mapping, resolution: str = "full") -> List[Point3]:
    """Generate the continuous toolpath point cloud for a morph-mesh design.

    Returns a list of (x, y, z) tuples in millimetres. Deterministic: the same
    design always produces the same bytes.
    """
    if resolution not in ("full", "draft"):
        raise GeometryError(f"resolution must be 'full' or 'draft', got {resolution!r}")
    d = _validate_design(design)

    segments_per_turn = d["segmentsPerTurn"]
    if resolution == "draft":
        # Draft cap: at most DRAFT_MAX_POINTS points — reduce sampling, never increase it.
        segments_per_turn = min(
            segments_per_turn,
            max(4, int((DRAFT_MAX_POINTS - 1) / d["totalTurns"])),
        )

    n_points = math.ceil(d["totalTurns"] * segments_per_turn) + 1
    radius_at = _silhouette_radius_fn(d["profile"], d["heightMm"])
    start_angle_rad = math.radians(d["startAngleDeg"])
    track = KeyframeTrack(d["keyframes"], d["blendMode"], d["blendExponent"])
    height_modulation_expr = None
    if d["heightModulation"] is not None:
        height_modulation_expr = Expr(d["heightModulation"]["expression"])
    theta_warp_expr = None
    if d["thetaWarp"] is not None:
        theta_warp_expr = Expr(d["thetaWarp"]["expression"])

    points: List[Point3] = []
    for i in range(n_points):
        t_turn = min(i / segments_per_turn, d["totalTurns"])
        u = t_turn / d["totalTurns"]
        z = u * d["heightMm"]
        theta = 2.0 * math.pi * t_turn + start_angle_rad

        tracked = track.evaluate(u)
        radial_fn = tracked["radial_fn"]
        rotation_deg = tracked["rotation_deg"]
        scale_x = tracked["scale_x"]
        scale_y = tracked["scale_y"]
        rotation_total_deg = rotation_deg + continuous_twist_deg(d["twistPerTurnDeg"], t_turn) + _twist_oscillation_deg(d["twistOscillation"], u)

        warp = 0.0
        if theta_warp_expr is not None:
            warp = theta_warp_expr.eval({"theta": theta, "u": u, "t": t_turn, "z": z})
            if not math.isfinite(warp):
                raise GeometryError(f"theta warp produced a non-finite warp at turn {t_turn:.4f}")
        theta_w = theta + warp
        phi = theta_w - math.radians(rotation_total_deg)

        r_shape = radial_fn(phi)
        r = radius_at(z) * r_shape

        if d["radialWobble"] is not None:
            w = d["radialWobble"]
            r += radial_wobble_dr(w["amplitudeMm"], w["lobes"], w["perTurnPhaseDeg"], w["phaseDeg"], theta_w, t_turn, u=u, envelope=w["envelope"], source=w["source"], scale=w["scale"], octaves=w["octaves"], seed=w["seed"])

        z_out = z
        if d["zWobble"] is not None:
            w = d["zWobble"]
            z_out = z + z_wobble_dz(w["amplitudeMm"], w["lobes"], w["perTurnPhaseDeg"], w["phaseDeg"], theta_w, t_turn, u=u, envelope=w["envelope"], source=w["source"], scale=w["scale"], octaves=w["octaves"], seed=w["seed"])
        if height_modulation_expr is not None:
            dz = height_modulation_expr.eval({"theta": theta_w, "u": u, "t": t_turn, "z": z})
            if not math.isfinite(dz):
                raise GeometryError(f"height modulation produced a non-finite dz at turn {t_turn:.4f}")
            z_out = z_out + dz

        if not math.isfinite(r) or r <= 0.0:
            raise GeometryError(
                f"radius collapsed through the axis at turn {t_turn:.4f} (u={u:.4f}, theta={theta:.4f})"
            )
        if not math.isfinite(z_out):
            raise GeometryError(f"non-finite z at turn {t_turn:.4f}")

        points.append((r * scale_x * math.cos(theta_w), r * scale_y * math.sin(theta_w), z_out))

    return points


def section_points(design: Mapping, u: float, samples: int = 128) -> List[Point3]:
    """The morphed cross-section at normalized height u (0..1).

    Returns a list of (x, y, z) points in shape space rotated by the total
    rotation (keyframe rotation + continuous twist) at that height. This is
    what the viewer's height scrubber and ghost rings draw.
    """
    if samples < 3:
        raise ValueError("section_points: samples must be >= 3")
    d = _validate_design(design)
    u = max(0.0, min(1.0, u))

    t_turn = u * d["totalTurns"]
    z = u * d["heightMm"]
    start_angle_rad = math.radians(d["startAngleDeg"])
    radius_at = _silhouette_radius_fn(d["profile"], d["heightMm"])
    R = radius_at(z)

    track = KeyframeTrack(d["keyframes"], d["blendMode"], d["blendExponent"])
    tracked = track.evaluate(u)
    radial_fn = tracked["radial_fn"]
    rotation_deg = tracked["rotation_deg"]
    scale_x = tracked["scale_x"]
    scale_y = tracked["scale_y"]
    rotation_total_deg = rotation_deg + continuous_twist_deg(d["twistPerTurnDeg"], t_turn) + _twist_oscillation_deg(d["twistOscillation"], u)
    rotation_total_rad = math.radians(rotation_total_deg)

    height_modulation_expr = None
    if d["heightModulation"] is not None:
        height_modulation_expr = Expr(d["heightModulation"]["expression"])
    theta_warp_expr = None
    if d["thetaWarp"] is not None:
        theta_warp_expr = Expr(d["thetaWarp"]["expression"])

    points: List[Point3] = []
    for j in range(samples):
        phi = 2.0 * math.pi * j / samples
        theta_world = phi + rotation_total_rad + start_angle_rad

        warp = 0.0
        if theta_warp_expr is not None:
            warp = theta_warp_expr.eval({"theta": theta_world, "u": u, "t": t_turn, "z": z})
            if not math.isfinite(warp):
                raise GeometryError(f"theta warp produced a non-finite warp at section angle {phi}")
        theta_w = theta_world + warp
        phi_w = theta_w - rotation_total_rad - start_angle_rad

        r = R * radial_fn(phi_w)
        if d["radialWobble"] is not None:
            w = d["radialWobble"]
            r += radial_wobble_dr(w["amplitudeMm"], w["lobes"], w["perTurnPhaseDeg"], w["phaseDeg"], theta_w, t_turn, u=u, envelope=w["envelope"], source=w["source"], scale=w["scale"], octaves=w["octaves"], seed=w["seed"])
        z_out = z
        if d["zWobble"] is not None:
            w = d["zWobble"]
            z_out = z + z_wobble_dz(w["amplitudeMm"], w["lobes"], w["perTurnPhaseDeg"], w["phaseDeg"], theta_w, t_turn, u=u, envelope=w["envelope"], source=w["source"], scale=w["scale"], octaves=w["octaves"], seed=w["seed"])
        if height_modulation_expr is not None:
            dz = height_modulation_expr.eval({"theta": theta_w, "u": u, "t": t_turn, "z": z})
            if not math.isfinite(dz):
                raise GeometryError(f"height modulation produced a non-finite dz at section angle {phi}")
            z_out = z_out + dz
        if not math.isfinite(r) or r <= 0.0:
            raise GeometryError(f"radius collapsed through the axis at section angle {phi}")
        points.append((r * scale_x * math.cos(theta_w), r * scale_y * math.sin(theta_w), z_out))

    return points
