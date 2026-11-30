"""Morph-mesh generator: morphing organic/geometric cross-sections along a
continuous helix.

Same continuous-extrusion structure as the ripple-mesh generator (non-extruding
approach move, then one unbroken extruding polyline), with the section
morphing driven by the pure geometry core (app.geometry.pipeline). The
geometry core is the single definition of the math; this generator only
translates the validated project into the plain design dict the core
consumes and serializes the points to FullControl steps.

This is a proposed starting model, not a verified printable recipe.
Printability is a physical question answered by test prints.
"""

from __future__ import annotations

import math
from typing import Mapping

import fullcontrol as fc

from app.generators.common import (
    DRAFT_MAX_POINTS,
    GenerationError,
    check_point_budget,
    draft_segments_per_turn,
    extrusion_on,
    preamble,
    resolve_resolution,
)
from app.geometry.pipeline import generate_points
from app.geometry.shapes import GeometryError
from app.geometry.morph import KeyframeTrack
from app.geometry.twist import continuous_twist_deg
from app.geometry.wobble import radial_wobble_dr
from app.schemas.project import (
    ExpressionShape,
    FourierShape,
    HeightModulation,
    PolygonShape,
    Project,
    SuperformulaShape,
    ThetaWarp,
)
from app.geometry.shapes import validate_expression_shape


class MorphMeshGenerator:
    id = "morph-mesh"
    version = 1

    def validate(self, project: Project) -> list[str]:
        errors: list[str] = []
        ms = project.morph_shape
        if ms is None:
            errors.append("morph-mesh requires a morphShape block")
            return errors

        # Expression shapes: parse + 256-theta finite/positive check (blocking).
        for i, kf in enumerate(ms.keyframes):
            if isinstance(kf.shape, ExpressionShape):
                try:
                    validate_expression_shape({"kind": "expression", "expression": kf.shape.expression})
                except GeometryError as exc:
                    errors.append(f"keyframe {i} ({kf.height_fraction:.2f}): {exc}")

        # Height modulation: dz must keep z within [0, heightMm] (plus the
        # z-wobble budget) — blocking, with the offending sample named.
        if ms.height_modulation is not None:
            try:
                _check_height_modulation(project, ms)
            except GeometryError as exc:
                errors.append(str(exc))

        # Theta warp: |warp| must stay < pi/2 per sample — blocking, with the
        # offending sample named.
        if ms.theta_warp is not None:
            try:
                _check_theta_warp(project, ms)
            except GeometryError as exc:
                errors.append(str(exc))

        # Radius collapse (cheap pre-check): sample the section at several
        # heights and verify the radius never drives the path through the axis.
        try:
            _check_radius_collapse(project, ms)
        except GeometryError as exc:
            errors.append(str(exc))

        return errors

    def generate(self, project: Project, resolution: str = "full") -> list:
        errors = self.validate(project)
        if errors:
            raise ValueError(f"invalid project for {self.id}: {errors}")

        resolution = resolve_resolution(resolution)
        design = _project_to_design(project)
        if resolution == "draft":
            # Mirror the core's draft cap so the hard budget check uses the
            # reduced sampling (the core re-caps defensively).
            design["segmentsPerTurn"] = draft_segments_per_turn(
                project, design["segmentsPerTurn"], DRAFT_MAX_POINTS
            )
        check_point_budget(project, design["segmentsPerTurn"])

        try:
            points = generate_points(design, resolution=resolution)
        except GeometryError as exc:
            raise GenerationError([str(exc)]) from exc

        steps = preamble(project)
        for i, (x, y, z) in enumerate(points):
            steps.append(fc.Point(x=x, y=y, z=z))
            if i == 0:
                steps.extend(extrusion_on())
        return steps


def _project_to_design(project: Project) -> Mapping:
    """Translate the validated Project into the plain design dict the core consumes."""
    ms = project.morph_shape
    return {
        "heightMm": project.shape.height_mm,
        "profile": [
            {"heightFraction": p.height_fraction, "radiusMm": p.radius_mm}
            for p in project.shape.profile
        ],
        "risePerTurnMm": project.path.rise_per_turn_mm,
        "startAngleDeg": project.path.start_angle_deg,
        "segmentsPerTurn": project.path.segments_per_turn,
        "keyframes": [
            {
                "heightFraction": kf.height_fraction,
                "rotationDeg": kf.rotation_deg,
                "easing": kf.easing,
                "shape": shape_to_plain_dict(kf.shape),
                "scaleX": kf.scale_x,
                "scaleY": kf.scale_y,
            }
            for kf in ms.keyframes
        ],
        "twistPerTurnDeg": ms.twist.per_turn_deg,
        "radialWobble": _wobble_to_dict(ms.radial_wobble),
        "zWobble": _wobble_to_dict(ms.z_wobble),
        "heightModulation": _height_modulation_to_dict(ms.height_modulation),
        "thetaWarp": _theta_warp_to_dict(ms.theta_warp),
        "twistOscillation": _twist_oscillation_to_dict(ms.twist_oscillation),
        "blendMode": ms.blend_mode,
        "blendExponent": ms.blend_exponent,
    }


def shape_to_plain_dict(shape) -> Mapping:
    if isinstance(shape, SuperformulaShape):
        return {
            "kind": "superformula",
            "m": shape.m, "a": shape.a, "b": shape.b,
            "n1": shape.n1, "n2": shape.n2, "n3": shape.n3,
        }
    if isinstance(shape, FourierShape):
        return {
            "kind": "fourier",
            "baseRadiusMm": shape.base_radius_mm,
            "harmonics": [
                {"k": h.k, "amplitudeMm": h.amplitude_mm, "phaseDeg": h.phase_deg}
                for h in shape.harmonics
            ],
        }
    if isinstance(shape, PolygonShape):
        return {
            "kind": "polygon",
            "sides": shape.sides,
            "cornerRadiusMm": shape.corner_radius_mm,
        }
    if isinstance(shape, ExpressionShape):
        return {
            "kind": "expression",
            "expression": shape.expression,
        }
    raise GenerationError([f"unsupported shape kind: {type(shape).__name__}"])


def _wobble_to_dict(wobble) -> Mapping | None:
    if wobble is None:
        return None
    return {
        "amplitudeMm": wobble.amplitude_mm,
        "lobes": wobble.lobes,
        "phaseDeg": wobble.phase_deg,
        "perTurnPhaseDeg": wobble.per_turn_phase_deg,
        "envelope": wobble.envelope,
        "source": wobble.source,
        "scale": wobble.scale,
        "octaves": wobble.octaves,
        "seed": wobble.seed,
    }


def _twist_oscillation_to_dict(osc) -> Mapping | None:
    if osc is None:
        return None
    return {"amplitudeDeg": osc.amplitude_deg, "cycles": osc.cycles, "phaseDeg": osc.phase_deg}


def _theta_warp_to_dict(warp) -> Mapping | None:
    if warp is None:
        return None
    return {"expression": warp.expression}


def _height_modulation_to_dict(modulation) -> Mapping | None:
    if modulation is None:
        return None
    return {"expression": modulation.expression}


def _check_theta_warp(project: Project, ms) -> None:
    """Blocking check: the warp must stay within pi/2 at every sample so the
    toolpath keeps point order. Sampled over a theta x u grid; the offending
    sample is named."""
    from app.geometry.expr import Expr

    height = project.shape.height_mm
    expr = Expr(ms.theta_warp.expression)
    t_total = height / project.path.rise_per_turn_mm
    limit = math.pi / 2.0
    for u_i in range(65):
        u = u_i / 64.0
        z_base = u * height
        t_turn = u * t_total
        for theta_i in range(64):
            theta = 2.0 * math.pi * theta_i / 64.0
            try:
                warp = expr.eval({"theta": theta, "u": u, "t": t_turn, "z": z_base})
            except GeometryError as exc:
                raise GeometryError(
                    f"theta warp: evaluation failed at u={u:.3f} theta={theta:.3f}: {exc}"
                ) from exc
            if not math.isfinite(warp):
                raise GeometryError(f"theta warp: non-finite warp at u={u:.3f} theta={theta:.3f}")
            if abs(warp) >= limit:
                raise GeometryError(
                    f"theta warp: |warp| ({abs(warp):.3f} rad) exceeds pi/2 at u={u:.3f} theta={theta:.3f} — "
                    f"the toolpath would loop back on itself"
                )


def _check_radius_collapse(project: Project, ms) -> None:
    """Cheap pre-check: sample the design and verify every point keeps a positive radius."""
    design = _project_to_design(project)
    height = project.shape.height_mm
    rise = project.path.rise_per_turn_mm
    total_turns = height / rise
    fractions = sorted(p.height_fraction for p in project.shape.profile)
    radii = [p.radius_mm for p in project.shape.profile]

    def radius_at(z_mm):
        frac = max(0.0, min(1.0, z_mm / height))
        if frac <= fractions[0]:
            return radii[0]
        if frac >= fractions[-1]:
            return radii[-1]
        for i in range(1, len(fractions)):
            f0, f1 = fractions[i - 1], fractions[i]
            if frac <= f1:
                span = f1 - f0
                w = 0.0 if span == 0 else (frac - f0) / span
                return radii[i - 1] + w * (radii[i] - radii[i - 1])
        return radii[-1]

    start_angle_rad = math.radians(project.path.start_angle_deg)
    track = KeyframeTrack(design["keyframes"], design.get("blendMode", "radius"), design.get("blendExponent", 1.0))
    min_radius = math.inf
    n_z_samples = 33
    n_theta_samples = 64
    for i in range(n_z_samples):
        u = i / (n_z_samples - 1)
        t_turn = u * total_turns
        z = u * height
        theta = 2.0 * math.pi * t_turn + start_angle_rad
        tracked = track.evaluate(u)
        radial_fn = tracked["radial_fn"]
        rotation_deg = tracked["rotation_deg"]
        rotation_total_deg = rotation_deg + continuous_twist_deg(ms.twist.per_turn_deg, t_turn)
        R = radius_at(z)
        for j in range(n_theta_samples):
            phi = 2.0 * math.pi * j / n_theta_samples
            # world angle of this section point (matches the pipeline)
            theta_world = phi + math.radians(rotation_total_deg) + start_angle_rad
            r = R * radial_fn(phi)
            if ms.radial_wobble is not None:
                w = ms.radial_wobble
                r += radial_wobble_dr(w.amplitude_mm, w.lobes, w.per_turn_phase_deg, w.phase_deg, theta_world, t_turn, u=u, envelope=w.envelope, source=w.source, scale=w.scale, octaves=w.octaves, seed=w.seed)
            if r < min_radius:
                min_radius = r

    if not math.isfinite(min_radius):
        raise GeometryError("radius collapse check produced a non-finite radius")
    if min_radius <= 0.0:
        raise GeometryError(
            f"silhouette + shape + wobble drive the path through the axis "
            f"(minimum radius {min_radius:.3f} mm)"
        )


def _check_height_modulation(project: Project, ms) -> None:
    """Blocking check: dz must keep z within [0, heightMm] (plus the z-wobble
    budget). Sampled over a theta x u grid; the offending sample is named."""
    from app.geometry.expr import Expr

    height = project.shape.height_mm
    wobble_budget = ms.z_wobble.amplitude_mm if ms.z_wobble is not None else 0.0
    expr = Expr(ms.height_modulation.expression)
    t_total = height / project.path.rise_per_turn_mm
    for u_i in range(65):
        u = u_i / 64.0
        z_base = u * height
        t_turn = u * t_total
        for theta_i in range(64):
            theta = 2.0 * math.pi * theta_i / 64.0
            try:
                dz = expr.eval({"theta": theta, "u": u, "t": t_turn, "z": z_base})
            except GeometryError as exc:
                raise GeometryError(
                    f"height modulation: evaluation failed at u={u:.3f} theta={theta:.3f}: {exc}"
                ) from exc
            if not math.isfinite(dz):
                raise GeometryError(f"height modulation: non-finite dz at u={u:.3f} theta={theta:.3f}")
            z_out = z_base + dz
            if z_out < -wobble_budget:
                raise GeometryError(
                    f"height modulation: dz ({dz:.3f} mm) pushes z below 0 at u={u:.3f} theta={theta:.3f} "
                    f"(z={z_out:.3f} mm, budget {wobble_budget:.3f} mm)"
                )
            if z_out > height + wobble_budget:
                raise GeometryError(
                    f"height modulation: dz ({dz:.3f} mm) pushes z above heightMm ({height:.3f} mm) at "
                    f"u={u:.3f} theta={theta:.3f} (z={z_out:.3f} mm, budget {wobble_budget:.3f} mm)"
                )
