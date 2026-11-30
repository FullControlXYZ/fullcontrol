"""Tests for the noise-source wobble."""

import math

import pytest

from app.geometry.pipeline import generate_points
from app.geometry.wobble import radial_wobble_dr


def test_noise_is_deterministic():
    a = radial_wobble_dr(1.5, 6, 0, 0, 1.234, 2.0, 0.5, "constant", "noise", 2.0, 3, 7)
    b = radial_wobble_dr(1.5, 6, 0, 0, 1.234, 2.0, 0.5, "constant", "noise", 2.0, 3, 7)
    assert a == b


def test_seed_changes_displacement():
    a = radial_wobble_dr(1.5, 6, 0, 0, 1.234, 2.0, 0.5, "constant", "noise", 2.0, 3, 7)
    b = radial_wobble_dr(1.5, 6, 0, 0, 1.234, 2.0, 0.5, "constant", "noise", 2.0, 3, 8)
    assert a != b


def test_noise_displacement_within_amplitude():
    for theta in [0.1, 1.0, 2.5, 4.0, 5.8]:
        for turns in [0.5, 1.7, 3.2]:
            d = radial_wobble_dr(1.5, 6, 0, 0, theta, turns, 0.5, "constant", "noise", 2.0, 3, 7)
            assert abs(d) <= 1.5 + 1e-9


def test_sine_path_unchanged_by_source_default():
    a = radial_wobble_dr(1.5, 6, 0, 0, 1.234, 2.0, 0.5, "constant")
    b = radial_wobble_dr(1.5, 6, 0, 0, 1.234, 2.0, 0.5, "constant", "sine")
    assert a == b


def test_unknown_source_rejected():
    with pytest.raises(ValueError, match="unknown wobble source"):
        radial_wobble_dr(1.5, 6, 0, 0, 1.234, 2.0, 0.5, "constant", "perlin")


def test_noise_wobble_through_pipeline():
    design = {
        "heightMm": 12.0,
        "profile": [{"heightFraction": 0.0, "radiusMm": 8.0}, {"heightFraction": 1.0, "radiusMm": 8.0}],
        "risePerTurnMm": 1.5, "startAngleDeg": 0.0, "segmentsPerTurn": 48,
        "keyframes": [
            {"heightFraction": 0.0, "rotationDeg": 0.0, "easing": "linear", "scaleX": 1.0, "scaleY": 1.0,
             "shape": {"kind": "superformula", "m": 4, "a": 1, "b": 1, "n1": 2, "n2": 2, "n3": 2}},
            {"heightFraction": 1.0, "rotationDeg": 0.0, "easing": "linear", "scaleX": 1.0, "scaleY": 1.0,
             "shape": {"kind": "superformula", "m": 4, "a": 1, "b": 1, "n1": 2, "n2": 2, "n3": 2}},
        ],
        "twistPerTurnDeg": 0.0, "radialWobble": None, "zWobble": None,
        "heightModulation": None, "thetaWarp": None, "twistOscillation": None,
    }
    design["radialWobble"] = {"amplitudeMm": 1.5, "lobes": 6, "phaseDeg": 0, "perTurnPhaseDeg": 0,
                             "envelope": "constant", "source": "noise", "scale": 2.0, "octaves": 3, "seed": 7}
    points = generate_points(design)
    plain = generate_points({**design, "radialWobble": None})
    deltas = [abs(p[0] - q[0]) + abs(p[1] - q[1]) for p, q in zip(points, plain)]
    assert max(deltas) > 0.1


def test_invalid_noise_params_rejected():
    design = {
        "heightMm": 12.0,
        "profile": [{"heightFraction": 0.0, "radiusMm": 8.0}, {"heightFraction": 1.0, "radiusMm": 8.0}],
        "risePerTurnMm": 1.5, "startAngleDeg": 0.0, "segmentsPerTurn": 48,
        "keyframes": [
            {"heightFraction": 0.0, "rotationDeg": 0.0, "easing": "linear", "scaleX": 1.0, "scaleY": 1.0,
             "shape": {"kind": "superformula", "m": 4, "a": 1, "b": 1, "n1": 2, "n2": 2, "n3": 2}},
            {"heightFraction": 1.0, "rotationDeg": 0.0, "easing": "linear", "scaleX": 1.0, "scaleY": 1.0,
             "shape": {"kind": "superformula", "m": 4, "a": 1, "b": 1, "n1": 2, "n2": 2, "n3": 2}},
        ],
        "twistPerTurnDeg": 0.0, "radialWobble": None, "zWobble": None,
        "heightModulation": None, "thetaWarp": None, "twistOscillation": None,
    }
    design["radialWobble"] = {"amplitudeMm": 1.5, "lobes": 6, "phaseDeg": 0, "perTurnPhaseDeg": 0,
                             "envelope": "constant", "source": "noise", "scale": 0.01, "octaves": 3, "seed": 7}
    with pytest.raises(Exception, match="scale"):
        generate_points(design)
    design["radialWobble"]["scale"] = 2.0
    design["radialWobble"]["octaves"] = 9
    with pytest.raises(Exception, match="octaves"):
        generate_points(design)
