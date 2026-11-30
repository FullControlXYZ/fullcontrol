"""Tests for the twist oscillation layer."""

import math

import pytest

from app.geometry.pipeline import generate_points
from app.geometry.shapes import GeometryError


def _star_design(**overrides):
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
             "shape": {"kind": "superformula", "m": 5, "a": 1, "b": 1, "n1": 1, "n2": 1, "n3": 1}},
            {"heightFraction": 1.0, "rotationDeg": 0.0, "easing": "linear",
             "shape": {"kind": "superformula", "m": 5, "a": 1, "b": 1, "n1": 1, "n2": 1, "n3": 1}},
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


def test_oscillation_changes_star_points():
    plain = generate_points(_star_design())
    oscillated = generate_points(_star_design(twistOscillation={"amplitudeDeg": 30.0, "cycles": 2.0, "phaseDeg": 0.0}))
    deltas = [abs(p[0] - q[0]) + abs(p[1] - q[1]) for p, q in zip(plain, oscillated)]
    assert max(deltas) > 1.0


def test_zero_amplitude_is_identity():
    plain = generate_points(_star_design())
    oscillated = generate_points(_star_design(twistOscillation={"amplitudeDeg": 0.0, "cycles": 2.0, "phaseDeg": 0.0}))
    for p, q in zip(plain, oscillated):
        assert p[0] == pytest.approx(q[0], abs=1e-9)
        assert p[1] == pytest.approx(q[1], abs=1e-9)


def test_invalid_oscillation_rejected():
    with pytest.raises(GeometryError, match="amplitudeDeg"):
        generate_points(_star_design(twistOscillation={"amplitudeDeg": -1.0, "cycles": 2.0, "phaseDeg": 0.0}))
    with pytest.raises(GeometryError, match="cycles"):
        generate_points(_star_design(twistOscillation={"amplitudeDeg": 20.0, "cycles": 21.0, "phaseDeg": 0.0}))
    with pytest.raises(GeometryError, match="phaseDeg"):
        generate_points(_star_design(twistOscillation={"amplitudeDeg": 20.0, "cycles": 2.0, "phaseDeg": 400.0}))


def test_oscillation_is_continuous_in_u():
    # Same design sampled at two nearby heights: positions move smoothly.
    points = generate_points(_star_design(twistOscillation={"amplitudeDeg": 45.0, "cycles": 3.0, "phaseDeg": 0.0}))
    for i in range(1, len(points)):
        step = math.hypot(points[i][0] - points[i - 1][0], points[i][1] - points[i - 1][1])
        assert step < 5.0  # no jumps from the oscillation
