"""Tests for the pure shape definitions (services/api/app/geometry/shapes.py)."""

import math

import pytest

from app.geometry.shapes import GeometryError, fourier, polygon, superformula


def test_superformula_circle_is_unit_radius():
    r = superformula(4, 1, 1, 2, 2, 2)
    for i in range(64):
        theta = 2.0 * math.pi * i / 64
        assert r(theta) == pytest.approx(1.0, abs=1e-12)


def test_superformula_star_has_five_fold_symmetry():
    r = superformula(5, 1, 1, 1, 1, 1)
    for i in range(5):
        theta = 2.0 * math.pi * i / 5
        assert r(theta) == pytest.approx(1.0, abs=1e-12)
    # Midpoint between two peaks dips below 1.
    assert r(math.pi / 5) < 1.0
    assert r(math.pi / 5) == pytest.approx(1.0 / math.sqrt(2.0), abs=1e-12)


def test_superformula_rejects_invalid_params():
    with pytest.raises(GeometryError):
        superformula(0, 1, 1, 2, 2, 2)
    with pytest.raises(GeometryError):
        superformula(4, 0, 1, 2, 2, 2)
    with pytest.raises(GeometryError):
        superformula(4, 1, 1, 0, 2, 2)
    with pytest.raises(GeometryError):
        superformula(4, 1, 1, 2, 2, math.nan)


def test_fourier_without_harmonics_is_a_circle():
    r = fourier(2.5, [])
    for i in range(32):
        theta = 2.0 * math.pi * i / 32
        assert r(theta) == pytest.approx(2.5, abs=1e-12)


def test_fourier_with_harmonics_matches_formula():
    harmonics = [{"k": 3, "amplitudeMm": 0.2, "phaseDeg": 90.0}]
    r = fourier(1.0, harmonics)
    theta = 0.3
    expected = 1.0 + 0.2 * math.sin(3.0 * theta + math.pi / 2.0)
    assert r(theta) == pytest.approx(expected, abs=1e-12)


def test_fourier_signed_amplitude_allowed():
    r = fourier(1.0, [{"k": 1, "amplitudeMm": -0.25, "phaseDeg": 0.0}])
    assert r(0.0) == pytest.approx(1.0, abs=1e-12)
    assert r(math.pi / 2.0) == pytest.approx(0.75, abs=1e-12)


def test_fourier_rejects_invalid_params():
    with pytest.raises(GeometryError):
        fourier(0.0, [])
    with pytest.raises(GeometryError):
        fourier(1.0, [{"k": 0, "amplitudeMm": 0.1, "phaseDeg": 0.0}])
    with pytest.raises(GeometryError):
        fourier(1.0, [{"k": 1, "amplitudeMm": math.inf, "phaseDeg": 0.0}])


def test_polygon_sharp_square_geometry():
    r = polygon(4, 0.0)
    # Edge midpoint direction (45 deg): apothem. Corner direction (0 deg): circumradius.
    apothem = 2.0 * math.pi / (4 * 2.0 * math.log(1.0 / math.cos(math.pi / 4) + math.tan(math.pi / 4)))
    assert r(math.pi / 4) == pytest.approx(apothem, abs=1e-12)
    assert r(0.0) == pytest.approx(apothem / math.cos(math.pi / 4), abs=1e-12)
    # Mean radius is 1.0.
    mean = sum(r(2.0 * math.pi * i / 4096) for i in range(4096)) / 4096
    assert mean == pytest.approx(1.0, abs=1e-3)


def test_polygon_rounding_reduces_corner_radius():
    sharp = polygon(4, 0.0)
    rounded = polygon(4, 0.2)
    # Corner direction: rounded radius is smaller than sharp circumradius.
    assert rounded(0.0) < sharp(0.0)
    # Edge-midpoint direction is unchanged.
    assert rounded(math.pi / 4) == pytest.approx(sharp(math.pi / 4), abs=1e-12)
    # Rounded mean stays close to 1.
    mean = sum(rounded(2.0 * math.pi * i / 4096) for i in range(4096)) / 4096
    assert mean == pytest.approx(1.0, abs=5e-2)


def test_polygon_rejects_invalid_params():
    with pytest.raises(GeometryError):
        polygon(2, 0.0)
    with pytest.raises(GeometryError):
        polygon(4, -0.1)
    with pytest.raises(GeometryError):
        # corner radius must be smaller than the apothem (~0.89 for a square).
        polygon(4, 1.5)


def test_polygon_is_star_shaped():
    # r must be single-valued and positive at every sampled angle.
    r = polygon(7, 0.1)
    for i in range(720):
        theta = 2.0 * math.pi * i / 720
        assert r(theta) > 0.0
