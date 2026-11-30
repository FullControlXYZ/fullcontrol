"""Tests for the thetaWarp layer (angle distortion)."""

import math

import pytest

from app.geometry.pipeline import generate_points
from app.geometry.shapes import GeometryError


def _base_design(**overrides):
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
             "shape": {"kind": "superformula", "m": 4, "a": 1, "b": 1, "n1": 2, "n2": 2, "n3": 2}},
            {"heightFraction": 1.0, "rotationDeg": 0.0, "easing": "linear",
             "shape": {"kind": "superformula", "m": 4, "a": 1, "b": 1, "n1": 2, "n2": 2, "n3": 2}},
        ],
        "twistPerTurnDeg": 0.0,
        "radialWobble": None,
        "zWobble": None,
        "heightModulation": None,
        "thetaWarp": None,
    }
    design.update(overrides)
    return design


def test_warp_shears_nozzle_position():
    warp_design = _base_design(thetaWarp={"expression": "0.5*sin(3*theta)"})
    plain = _base_design()
    warped = generate_points(warp_design)
    plain_points = generate_points(plain)
    assert len(warped) == len(plain_points)
    # The warp shifts the nozzle angle: points at the same turn differ.
    deltas = [abs(p[0] - q[0]) + abs(p[1] - q[1]) for p, q in zip(warped, plain_points)]
    assert max(deltas) > 0.1
    # z unaffected by the warp.
    for p, q in zip(warped, plain_points):
        assert p[2] == pytest.approx(q[2], abs=1e-9)


def test_warp_zero_is_identity():
    warped = generate_points(_base_design(thetaWarp={"expression": "0"}))
    plain = generate_points(_base_design())
    for p, q in zip(warped, plain):
        assert p[0] == pytest.approx(q[0], abs=1e-9)
        assert p[1] == pytest.approx(q[1], abs=1e-9)


def test_invalid_warp_expression_rejected():
    with pytest.raises(GeometryError, match="thetaWarp"):
        generate_points(_base_design(thetaWarp={"expression": "bogus_ident"}))


def test_empty_warp_expression_rejected():
    with pytest.raises(GeometryError, match="thetaWarp"):
        generate_points(_base_design(thetaWarp={"expression": "  "}))


def test_warp_evaluated_with_live_context():
    # warp = 1 radian constant (well below pi/2) — nozzle angle shifted by 1 rad.
    design = _base_design(thetaWarp={"expression": "1.0"})
    points = generate_points(design)
    plain = generate_points(_base_design())
    for p, q in zip(points, plain):
        # Same radius, different world angle: x/y rotated by 1 rad.
        assert math.hypot(p[0], p[1]) == pytest.approx(math.hypot(q[0], q[1]), abs=1e-9)
        diff = math.atan2(p[1], p[0]) - math.atan2(q[1], q[0])
        diff = (diff + math.pi) % (2.0 * math.pi) - math.pi  # wrap to (-pi, pi]
        assert diff == pytest.approx(1.0, abs=1e-6)
