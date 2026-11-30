"""Tests for the wobble envelope and the height-modulation layer."""

import math

import pytest

from app.geometry.pipeline import generate_points
from app.geometry.wobble import envelope_at, radial_wobble_dr, z_wobble_dz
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
    }
    design.update(overrides)
    return design


# --- envelope ---

def test_envelope_factors():
    assert envelope_at("constant", 0.5) == 1.0
    assert envelope_at("taperIn", 0.0) == pytest.approx(0.0)
    assert envelope_at("taperIn", 1.0) == pytest.approx(1.0)
    assert envelope_at("taperIn", 0.5) == pytest.approx(0.5)
    assert envelope_at("taperOut", 0.0) == pytest.approx(1.0)
    assert envelope_at("taperOut", 1.0) == pytest.approx(0.0)
    assert envelope_at("bell", 0.5) == pytest.approx(1.0)
    assert envelope_at("bell", 0.0) == pytest.approx(0.0)
    assert envelope_at("sine", 0.25) == pytest.approx(1.0)
    assert envelope_at("sine", 0.75) == pytest.approx(0.0)
    with pytest.raises(ValueError, match="unknown envelope"):
        envelope_at("bogus", 0.5)


def test_wobble_envelope_scales_amplitude():
    plain = radial_wobble_dr(2.0, 4, 0, 0, 1.0, 0.5)
    tapered = radial_wobble_dr(2.0, 4, 0, 0, 1.0, 0.5, u=0.5, envelope="bell")
    # bell at u=0.5 is 1.0 -> same as constant
    assert tapered == pytest.approx(plain)
    # bell at u=0 is 0 -> no wobble
    assert radial_wobble_dr(2.0, 4, 0, 0, 1.0, 0.5, u=0.0, envelope="bell") == pytest.approx(0.0)
    with pytest.raises(ValueError, match="requires u"):
        radial_wobble_dr(2.0, 4, 0, 0, 1.0, 0.5, envelope="bell")


def test_envelope_requires_u_for_non_constant():
    with pytest.raises(ValueError, match="requires u"):
        z_wobble_dz(1.0, 2, 0, 0, 1.0, 0.5, envelope="taperIn")


def test_pipeline_applies_envelope():
    design = _base_design(
        radialWobble={"amplitudeMm": 2.0, "lobes": 4, "phaseDeg": 0.0, "perTurnPhaseDeg": 0.0, "envelope": "bell"},
    )
    points_bell = generate_points(design)
    points_constant = generate_points(_base_design(
        radialWobble={"amplitudeMm": 2.0, "lobes": 4, "phaseDeg": 0.0, "perTurnPhaseDeg": 0.0, "envelope": "constant"},
    ))
    # The bell envelope fades the wobble at the top/bottom — points differ, but both are valid.
    assert len(points_bell) == len(points_constant)
    assert points_bell[0][2] == pytest.approx(points_constant[0][2], abs=1e-9)  # z unaffected


def test_unknown_envelope_rejected():
    with pytest.raises(GeometryError, match="envelope"):
        generate_points(_base_design(
            radialWobble={"amplitudeMm": 1.0, "lobes": 4, "envelope": "bogus"},
        ))


# --- height modulation ---

def test_height_modulation_added_to_z():
    design = _base_design(heightModulation={"expression": "0.5"})
    points = generate_points(design)
    base = generate_points(_base_design())
    for p, b in zip(points, base):
        assert p[2] == pytest.approx(b[2] + 0.5, abs=1e-9)


def test_height_modulation_uses_live_context():
    # dz = u (rises linearly with height) -> z_out = u*height + u
    design = _base_design(heightModulation={"expression": "u"})
    points = generate_points(design)
    height = design["heightMm"]
    total_turns = height / design["risePerTurnMm"]
    for i, (x, y, z) in enumerate(points):
        t_turn = i / design["segmentsPerTurn"]
        u = t_turn / total_turns
        assert z == pytest.approx(u * height + u, abs=1e-6)


def test_height_modulation_invalid_expression_rejected():
    with pytest.raises(GeometryError, match="heightModulation"):
        generate_points(_base_design(heightModulation={"expression": "bogus_ident"}))


def test_height_modulation_empty_expression_rejected():
    with pytest.raises(GeometryError, match="heightModulation"):
        generate_points(_base_design(heightModulation={"expression": "  "}))


def test_height_modulation_div_by_zero_rejected():
    with pytest.raises(GeometryError, match="division by zero"):
        generate_points(_base_design(heightModulation={"expression": "1/0"}))
