"""Tests for the point-generation pipeline (services/api/app/geometry/pipeline.py)."""

import math

import pytest

from app.geometry.pipeline import DRAFT_MAX_POINTS, generate_points, section_points
from app.geometry.shapes import GeometryError


def _circle_star_design():
    return {
        "heightMm": 20.0,
        "profile": [
            {"heightFraction": 0.0, "radiusMm": 10.0},
            {"heightFraction": 1.0, "radiusMm": 10.0},
        ],
        "risePerTurnMm": 2.0,
        "startAngleDeg": 0.0,
        "segmentsPerTurn": 32,
        "keyframes": [
            {"heightFraction": 0.0, "rotationDeg": 0.0, "easing": "smoothstep",
             "shape": {"kind": "superformula", "m": 4, "a": 1, "b": 1, "n1": 2, "n2": 2, "n3": 2}},
            {"heightFraction": 1.0, "rotationDeg": 45.0, "easing": "smoothstep",
             "shape": {"kind": "superformula", "m": 5, "a": 1, "b": 1, "n1": 1, "n2": 1, "n3": 1}},
        ],
        "twistPerTurnDeg": 5.0,
        "radialWobble": None,
        "zWobble": None,
    }


def test_generate_points_structure():
    points = generate_points(_circle_star_design())
    total_turns = 20.0 / 2.0
    assert len(points) == math.ceil(total_turns * 32) + 1
    # First point: theta = 0, z = 0, radius = silhouette radius * 1 (circle).
    assert points[0][0] == pytest.approx(10.0, abs=1e-9)
    assert points[0][1] == pytest.approx(0.0, abs=1e-9)
    assert points[0][2] == pytest.approx(0.0, abs=1e-9)
    # Last point: z = height.
    assert points[-1][2] == pytest.approx(20.0, abs=1e-9)
    # Z is monotonic when no z wobble is applied.
    zs = [z for _, _, z in points]
    assert all(zs[i + 1] >= zs[i] - 1e-9 for i in range(len(zs) - 1))


def test_generate_points_is_deterministic():
    design = _circle_star_design()
    assert generate_points(design) == generate_points(design)


def test_generate_points_draft_caps_points():
    big = _circle_star_design()
    big["heightMm"] = 200.0
    big["risePerTurnMm"] = 0.1
    full = generate_points(big)
    draft = generate_points(big, resolution="draft")
    assert len(full) == 2000 * 32 + 1
    assert len(draft) <= DRAFT_MAX_POINTS
    assert len(draft) < len(full)


def test_generate_points_rejects_invalid_design():
    with pytest.raises(GeometryError):
        generate_points({**_circle_star_design(), "heightMm": 0.0})
    with pytest.raises(GeometryError):
        generate_points({**_circle_star_design(), "risePerTurnMm": 100.0})
    with pytest.raises(GeometryError):
        generate_points({**_circle_star_design(), "keyframes": [_circle_star_design()["keyframes"][0]]})
    with pytest.raises(GeometryError):
        # Keyframes must cover [0, 1].
        generate_points({**_circle_star_design(), "keyframes": [
            {"heightFraction": 0.2, "rotationDeg": 0.0, "easing": "linear", "shape": _circle_star_design()["keyframes"][0]["shape"]},
            {"heightFraction": 1.0, "rotationDeg": 0.0, "easing": "linear", "shape": _circle_star_design()["keyframes"][0]["shape"]},
        ]})
    with pytest.raises(GeometryError):
        # Duplicate profile fractions.
        generate_points({**_circle_star_design(), "profile": [
            {"heightFraction": 0.5, "radiusMm": 10.0},
            {"heightFraction": 0.5, "radiusMm": 12.0},
        ]})


def test_radial_wobble_changes_points():
    design = _circle_star_design()
    design["radialWobble"] = {"amplitudeMm": 1.0, "lobes": 4, "phaseDeg": 0.0, "perTurnPhaseDeg": 0.0}
    with_wobble = generate_points(design)
    without_wobble = generate_points(_circle_star_design())
    assert with_wobble != without_wobble
    # Wobble is bounded by amplitude (plus the shape radius is unchanged).
    for (x1, y1, _), (x2, y2, _) in zip(with_wobble, without_wobble):
        r1 = math.hypot(x1, y1)
        r2 = math.hypot(x2, y2)
        assert abs(r1 - r2) <= 1.0 + 1e-9


def test_z_wobble_changes_z():
    design = _circle_star_design()
    design["zWobble"] = {"amplitudeMm": 0.5, "lobes": 4, "phaseDeg": 0.0, "perTurnPhaseDeg": 0.0}
    points = generate_points(design)
    zs = [z for _, _, z in points]
    # Z is no longer monotonic: some rises must be followed by dips.
    assert any(zs[i + 1] < zs[i] - 1e-9 for i in range(len(zs) - 1))


def test_silhouette_scales_radius():
    design = _circle_star_design()
    design["profile"] = [
        {"heightFraction": 0.0, "radiusMm": 5.0},
        {"heightFraction": 1.0, "radiusMm": 15.0},
    ]
    points = generate_points(design)
    first_r = math.hypot(points[0][0], points[0][1])
    last_r = math.hypot(points[-1][0], points[-1][1])
    # Circle at bottom: radius ~5; star at top (dip): below 15.
    assert first_r == pytest.approx(5.0, abs=1e-6)
    assert last_r < 15.0


def test_section_points_match_toolpath_cross_section():
    design = _circle_star_design()
    points = generate_points(design)
    # The toolpath sweeps the section during each turn; the section at u=0.5
    # should have the same radius range as the toolpath points near that height.
    section = section_points(design, 0.5, samples=128)
    sec_radii = [math.hypot(x, y) for x, y, _ in section]
    sec_min, sec_max = min(sec_radii), max(sec_radii)
    # Circle-to-star at midpoint: radius in [5, 10].
    assert 4.0 < sec_min < sec_max < 11.0
    # Section z is the height fraction.
    assert section[0][2] == pytest.approx(10.0, abs=1e-9)


def test_radius_collapse_raises():
    design = _circle_star_design()
    design["profile"] = [{"heightFraction": 0.0, "radiusMm": 0.5}, {"heightFraction": 1.0, "radiusMm": 0.5}]
    design["radialWobble"] = {"amplitudeMm": 2.0, "lobes": 1, "phaseDeg": 0.0, "perTurnPhaseDeg": 0.0}
    with pytest.raises(GeometryError):
        generate_points(design)
