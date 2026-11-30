"""Tests for morph blend modes (radius | cartesian | superellipse)."""

import math

import pytest

from app.geometry.pipeline import generate_points
from app.geometry.shapes import GeometryError


def _design(**overrides):
    design = {
        "heightMm": 12.0,
        "profile": [
            {"heightFraction": 0.0, "radiusMm": 8.0},
            {"heightFraction": 1.0, "radiusMm": 8.0},
        ],
        "risePerTurnMm": 1.5,
        "startAngleDeg": 0.0,
        "segmentsPerTurn": 48,
        "keyframes": [
            {"heightFraction": 0.0, "rotationDeg": 0.0, "easing": "linear",
             "shape": {"kind": "superformula", "m": 4, "a": 1, "b": 1, "n1": 2, "n2": 2, "n3": 2},
             "scaleX": 1.0, "scaleY": 1.0},
            {"heightFraction": 1.0, "rotationDeg": 0.0, "easing": "linear",
             "shape": {"kind": "superformula", "m": 5, "a": 1, "b": 1, "n1": 1, "n2": 1, "n3": 1},
             "scaleX": 1.0, "scaleY": 1.0},
        ],
        "twistPerTurnDeg": 0.0,
        "radialWobble": None, "zWobble": None,
        "heightModulation": None, "thetaWarp": None, "twistOscillation": None,
    }
    design.update(overrides)
    return design


def test_radius_mode_is_default():
    plain = generate_points(_design())
    radius = generate_points(_design(blendMode="radius", blendExponent=1.0))
    for p, q in zip(plain, radius):
        assert p[0] == pytest.approx(q[0], abs=1e-9)
        assert p[1] == pytest.approx(q[1], abs=1e-9)


def test_superellipse_k1_matches_radius():
    radius = generate_points(_design(blendMode="radius", blendExponent=1.0))
    super_k1 = generate_points(_design(blendMode="superellipse", blendExponent=1.0))
    for p, q in zip(radius, super_k1):
        assert p[0] == pytest.approx(q[0], abs=1e-9)
        assert p[1] == pytest.approx(q[1], abs=1e-9)


def test_superellipse_k_bulges():
    # With k > 1, the blended radius at the midpoint overshoots the linear blend.
    from app.geometry.morph import evaluate_track
    keyframes = _design()["keyframes"]
    dip_angle = math.pi / 5  # halfway between the star's 5 peaks — the dip
    r_radius = evaluate_track(keyframes, 0.5, 256, "radius", 1.0)["section"]
    r_super = evaluate_track(keyframes, 0.5, 256, "superellipse", 4.0)["section"]
    # Sample the section at the dip angle directly.
    i_dip = round(dip_angle / (2.0 * math.pi) * 256)
    r_radius_at_dip = math.hypot(r_radius[i_dip][0], r_radius[i_dip][1])
    r_super_at_dip = math.hypot(r_super[i_dip][0], r_super[i_dip][1])
    assert r_super_at_dip > r_radius_at_dip


def test_cartesian_mode_no_alignment_differs():
    # With different feature phases, cartesian (no alignment) differs from radius mode.
    design = _design()
    design["keyframes"][1]["shape"] = {"kind": "fourier", "baseRadiusMm": 1.0,
                                     "harmonics": [{"k": 3, "amplitudeMm": 0.5, "phaseDeg": 40.0}]}
    radius = generate_points(_design(blendMode="radius", blendExponent=1.0) | {"keyframes": design["keyframes"]})
    cart = generate_points(_design(blendMode="cartesian", blendExponent=1.0) | {"keyframes": design["keyframes"]})
    deltas = [abs(p[0] - q[0]) + abs(p[1] - q[1]) for p, q in zip(radius, cart)]
    assert max(deltas) > 0.1


def test_blend_exponent_out_of_range_rejected():
    with pytest.raises(GeometryError, match="blendExponent"):
        generate_points(_design(blendMode="superellipse", blendExponent=9.0))


def test_unknown_blend_mode_rejected():
    with pytest.raises(GeometryError, match="blendMode"):
        generate_points(_design(blendMode="union"))
