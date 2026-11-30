"""Tests for per-keyframe anisotropic scale (scaleX / scaleY)."""

import math

import pytest

from app.geometry.pipeline import generate_points
from app.geometry.shapes import GeometryError


def _circle_design(**overrides):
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
             "shape": {"kind": "superformula", "m": 4, "a": 1, "b": 1, "n1": 2, "n2": 2, "n3": 2},
             "scaleX": 1.0, "scaleY": 1.0},
        ],
        "twistPerTurnDeg": 0.0,
        "radialWobble": None,
        "zWobble": None,
        "heightModulation": None,
        "thetaWarp": None,
        "twistOscillation": None,
    }
    design.update(overrides)
    return design


def test_scale_stretches_section():
    top = dict(_circle_design()["keyframes"][1])
    top["scaleX"] = 2.0
    top["scaleY"] = 0.5
    design = _circle_design()
    design["keyframes"][1] = top
    points = generate_points(design)
    last = points[-1]
    # Top of a circle design at u=1: radius 8, angle 2pi*8 (cos=1, sin=0).
    assert last[0] == pytest.approx(8.0 * 2.0, abs=1e-6)  # x = R * scaleX
    assert abs(last[1]) < 1e-3  # y ~ 0 at angle 2pi*8


def test_identity_scale_is_plain():
    plain = generate_points(_circle_design())
    scaled = generate_points(_circle_design())  # defaults 1.0/1.0
    for p, q in zip(plain, scaled):
        assert p[0] == pytest.approx(q[0], abs=1e-9)
        assert p[1] == pytest.approx(q[1], abs=1e-9)


def test_scale_validation_rejected():
    design = _circle_design()
    design["keyframes"][1]["scaleX"] = 0.05
    with pytest.raises(GeometryError, match="scaleX"):
        generate_points(design)
    design = _circle_design()
    design["keyframes"][1]["scaleY"] = 4.0
    with pytest.raises(GeometryError, match="scaleY"):
        generate_points(design)


def test_scale_interpolates_along_height():
    design = _circle_design()
    design["keyframes"][1]["scaleX"] = 2.0
    design["keyframes"][1]["scaleY"] = 1.0
    points = generate_points(design)
    # Mid-height: scaleX interpolated between 1.0 and 2.0.
    mid = points[len(points) // 2]
    r_mid = math.hypot(mid[0], mid[1])
    r_plain = math.hypot(*generate_points(_circle_design())[len(points) // 2][:2])
    assert r_mid > r_plain  # stretched along x
