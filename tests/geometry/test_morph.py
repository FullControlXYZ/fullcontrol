"""Tests for the morph track (services/api/app/geometry/morph.py)."""

import math

import pytest

from app.geometry.morph import easing_fn, evaluate_track, morph, shape_radial_fn, track_at
from app.geometry.section import align_start_angle, resample_arc_length, sample


def _circle_shape():
    return {"kind": "superformula", "m": 4, "a": 1, "b": 1, "n1": 2, "n2": 2, "n3": 2}


def _star_shape():
    return {"kind": "superformula", "m": 5, "a": 1, "b": 1, "n1": 1, "n2": 1, "n3": 1}


def test_easing_functions():
    linear = easing_fn("linear")
    assert linear(0.0) == 0.0
    assert linear(1.0) == 1.0
    assert linear(0.25) == 0.25

    smooth = easing_fn("smoothstep")
    assert smooth(0.0) == 0.0
    assert smooth(1.0) == 1.0
    assert smooth(0.5) == pytest.approx(0.5, abs=1e-12)

    ease_in = easing_fn("ease_in")
    assert ease_in(0.5) == pytest.approx(0.25, abs=1e-12)

    ease_out = easing_fn("ease_out")
    assert ease_out(0.5) == pytest.approx(0.75, abs=1e-12)

    hold = easing_fn("hold")
    assert hold(0.99) == 0.0
    assert hold(1.0) == 1.0

    with pytest.raises(ValueError):
        easing_fn("bogus")


def test_morph_pointwise_interpolates():
    a = [(1.0, 0.0), (0.0, 1.0), (-1.0, 0.0), (0.0, -1.0)]
    b = [(2.0, 0.0), (0.0, 2.0), (-2.0, 0.0), (0.0, -2.0)]
    assert morph(a, b, 0.0, "linear") == [(1.0, 0.0), (0.0, 1.0), (-1.0, 0.0), (0.0, -1.0)]
    mid = morph(a, b, 0.5, "linear")
    assert mid == [(1.5, 0.0), (0.0, 1.5), (-1.5, 0.0), (0.0, -1.5)]
    assert morph(a, b, 1.0, "linear") == [(2.0, 0.0), (0.0, 2.0), (-2.0, 0.0), (0.0, -2.0)]


def test_morph_requires_equal_length_loops():
    with pytest.raises(ValueError):
        morph([(0, 0), (1, 0), (0, 1)], [(0, 0), (1, 0), (0, 1), (0, 0)], 0.5)


def test_track_at_clamps_outside_range():
    keyframes = [
        {"heightFraction": 0.0, "rotationDeg": 0.0, "easing": "linear", "shape": _circle_shape()},
        {"heightFraction": 1.0, "rotationDeg": 30.0, "easing": "linear", "shape": _star_shape()},
    ]
    tracked = track_at(keyframes, -0.5)
    assert tracked["eased_t"] == 0.0
    assert tracked["rotation_deg"] == 0.0
    assert tracked["segment_index"] == 0
    tracked = track_at(keyframes, 1.5)
    assert tracked["eased_t"] == 1.0
    assert tracked["rotation_deg"] == 30.0


def test_track_at_interpolates_midpoint():
    keyframes = [
        {"heightFraction": 0.0, "rotationDeg": 0.0, "easing": "linear", "shape": _circle_shape()},
        {"heightFraction": 1.0, "rotationDeg": 40.0, "easing": "linear", "shape": _star_shape()},
    ]
    tracked = track_at(keyframes, 0.5)
    assert tracked["eased_t"] == pytest.approx(0.5, abs=1e-12)
    assert tracked["rotation_deg"] == pytest.approx(20.0, abs=1e-12)
    # Circle-to-star at midpoint: radius between 1 and the star's minimum.
    r = tracked["radial_fn"](math.pi / 5)  # dip angle of the 5-pointed star
    assert 0.7 < r < 1.0


def test_track_at_hold_easing():
    keyframes = [
        {"heightFraction": 0.0, "rotationDeg": 0.0, "easing": "hold", "shape": _circle_shape()},
        {"heightFraction": 1.0, "rotationDeg": 0.0, "easing": "hold", "shape": _star_shape()},
    ]
    tracked = track_at(keyframes, 0.99)
    assert tracked["eased_t"] == 0.0


def test_evaluate_track_returns_section_and_metadata():
    keyframes = [
        {"heightFraction": 0.0, "rotationDeg": 0.0, "easing": "smoothstep", "shape": _circle_shape()},
        {"heightFraction": 1.0, "rotationDeg": 0.0, "easing": "smoothstep", "shape": _star_shape()},
    ]
    result = evaluate_track(keyframes, 0.0, samples=32)
    assert result["easedT"] == 0.0
    assert result["segmentIndex"] == 0
    assert len(result["section"]) == 32
    # u=0 is exactly the circle: radius 1 at every angle.
    for x, y in result["section"]:
        assert math.hypot(x, y) == pytest.approx(1.0, abs=1e-12)


def test_section_resample_and_align():
    r = shape_radial_fn(_circle_shape())
    pts = sample(r, 64)
    resampled = resample_arc_length(pts, 32)
    assert len(resampled) == 32
    # Total arc length is preserved approximately (chord vs arc for small steps).
    arc = 0.0
    for i in range(len(resampled)):
        x1, y1 = resampled[i]
        x2, y2 = resampled[(i + 1) % len(resampled)]
        arc += math.hypot(x2 - x1, y2 - y1)
    assert arc == pytest.approx(2.0 * math.pi, abs=0.05)

    aligned = align_start_angle(pts, pts)
    assert aligned == pts
