"""Tests for wobble helpers (services/api/app/geometry/wobble.py)."""

import math

import pytest

from app.geometry.wobble import (
    radial_wobble_dr,
    seeded_value_noise_2d,
    seeded_value_noise_3d,
    z_wobble_dz,
)


def test_radial_wobble_zero_amplitude_is_zero():
    assert radial_wobble_dr(0.0, 5, 0.0, 0.0, 0.7, 1.2) == 0.0


def test_radial_wobble_formula():
    theta = 0.7
    turns = 1.2
    expected = 2.0 * math.sin(5.0 * theta + math.radians(30.0) * turns + math.radians(10.0))
    assert radial_wobble_dr(2.0, 5.0, 30.0, 10.0, theta, turns) == pytest.approx(expected, abs=1e-12)


def test_z_wobble_uses_same_formula():
    theta = 0.9
    turns = 0.4
    assert z_wobble_dz(1.5, 3.0, 12.0, 5.0, theta, turns) == pytest.approx(
        radial_wobble_dr(1.5, 3.0, 12.0, 5.0, theta, turns), abs=1e-15
    )


def test_value_noise_is_deterministic_and_in_range():
    for seed in (0, 1, 42, 123456):
        for i in range(20):
            x, y = i * 0.37, i * 0.91
            v1 = seeded_value_noise_2d(x, y, seed)
            v2 = seeded_value_noise_2d(x, y, seed)
            assert v1 == v2
            assert 0.0 <= v1 <= 1.0


def test_value_noise_differs_by_seed():
    vals_a = [seeded_value_noise_2d(i * 0.53, i * 1.17, 1) for i in range(20)]
    vals_b = [seeded_value_noise_2d(i * 0.53, i * 1.17, 2) for i in range(20)]
    assert vals_a != vals_b


def test_value_noise_3d_deterministic():
    for i in range(10):
        v1 = seeded_value_noise_3d(i * 0.31, i * 0.77, i * 1.13, 99)
        v2 = seeded_value_noise_3d(i * 0.31, i * 0.77, i * 1.13, 99)
        assert v1 == v2
        assert 0.0 <= v1 <= 1.0


def test_value_noise_rejects_non_finite_coordinates():
    with pytest.raises(ValueError):
        seeded_value_noise_2d(math.nan, 0.0, 1)
