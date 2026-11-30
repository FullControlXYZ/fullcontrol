"""Generator-level tests for the morph-mesh generator."""

import json
import math
import pathlib

import pytest

from app.generators import get_generator
from app.schemas.project import Project

ROOT = pathlib.Path(__file__).resolve().parents[2]


def _preset(name):
    return Project.model_validate(json.loads((ROOT / "presets" / f"{name}.json").read_text()))


@pytest.fixture
def generator():
    return get_generator("morph-mesh")


def test_generator_registered(generator):
    assert generator.id == "morph-mesh"
    assert generator.version == 1


@pytest.mark.parametrize("name", ["circle_to_star", "polygon_to_blob_twist", "wobble_vase", "expression_star_vase", "drawn_blob", "swirl_vase", "noise_wobble_vase", "metaball_vase", "elliptical_twist_vase", "warped_ripple_vase", "phase_drift_vase"])
def test_presets_validate(generator, name):
    assert generator.validate(_preset(name)) == []


@pytest.mark.parametrize("name", ["circle_to_star", "polygon_to_blob_twist", "wobble_vase", "expression_star_vase", "drawn_blob", "swirl_vase", "noise_wobble_vase", "metaball_vase", "elliptical_twist_vase", "warped_ripple_vase", "phase_drift_vase"])
def test_presets_generate_single_extruding_path(generator, name):
    from app.fullcontrol_adapter import steps_to_preview

    payload = steps_to_preview(generator.generate(_preset(name)))
    paths = payload["paths"]
    assert len(paths) == 1
    assert paths[0]["extruderOn"] is True
    assert payload["boundingBox"] is not None


def test_requires_morph_shape_block(generator):
    project = _preset("circle_to_star")
    data = project.model_dump()
    data["morph_shape"] = None
    project = Project.model_validate(data)
    errors = generator.validate(project)
    assert any("morphShape" in e for e in errors)


def test_radius_collapse_rejected(generator):
    project = _preset("circle_to_star")
    data = project.model_dump()
    # Huge radial wobble on a small silhouette collapses through the axis.
    data["morph_shape"]["radial_wobble"] = {"amplitudeMm": 100.0, "lobes": 1, "phaseDeg": 0.0, "perTurnPhaseDeg": 0.0}
    data["shape"]["profile"] = [{"heightFraction": 0.0, "radiusMm": 1.0}, {"heightFraction": 1.0, "radiusMm": 1.0}]
    project = Project.model_validate(data)
    errors = generator.validate(project)
    assert errors, "expected radius-collapse error"


def test_generate_raises_on_invalid_design(generator):
    project = _preset("circle_to_star")
    data = project.model_dump()
    data["morph_shape"]["radial_wobble"] = {"amplitudeMm": 100.0, "lobes": 1, "phaseDeg": 0.0, "perTurnPhaseDeg": 0.0}
    data["shape"]["profile"] = [{"heightFraction": 0.0, "radiusMm": 1.0}, {"heightFraction": 1.0, "radiusMm": 1.0}]
    project = Project.model_validate(data)
    with pytest.raises(ValueError):
        generator.generate(project)


def test_points_match_geometry_core(generator):
    """The generator's FullControl points must match the pure core's output."""
    from app.generators.morph_mesh import _project_to_design
    from app.geometry.pipeline import generate_points

    project = _preset("circle_to_star")
    steps = generator.generate(project)
    points = [s for s in steps if type(s).__name__ == "Point"]
    design = _project_to_design(project)
    expected = generate_points(design)
    assert len(points) == len(expected)
    for step, (x, y, z) in zip(points, expected):
        assert step.x == pytest.approx(x, abs=1e-9)
        assert step.y == pytest.approx(y, abs=1e-9)
        assert step.z == pytest.approx(z, abs=1e-9)


def test_unknown_shape_kind_rejected_by_schema():
    data = json.loads((ROOT / "presets" / "circle_to_star.json").read_text())
    data["morphShape"]["keyframes"][0]["shape"] = {"kind": "hexagon", "sides": 6}
    with pytest.raises(Exception):
        Project.model_validate(data)


def test_non_monotonic_keyframes_rejected_by_schema():
    data = json.loads((ROOT / "presets" / "circle_to_star.json").read_text())
    data["morphShape"]["keyframes"] = [
        {"heightFraction": 0.5, "rotationDeg": 0.0, "easing": "linear",
         "shape": data["morphShape"]["keyframes"][0]["shape"]},
        {"heightFraction": 0.5, "rotationDeg": 0.0, "easing": "linear",
         "shape": data["morphShape"]["keyframes"][0]["shape"]},
    ]
    with pytest.raises(Exception):
        Project.model_validate(data)


def test_keyframes_must_cover_zero_and_one_by_schema():
    data = json.loads((ROOT / "presets" / "circle_to_star.json").read_text())
    data["morphShape"]["keyframes"][0]["heightFraction"] = 0.25
    with pytest.raises(Exception):
        Project.model_validate(data)


def test_expression_shape_generates_points(generator):
    project = _preset("expression_star_vase")
    steps = generator.generate(project)
    assert len(steps) > 0
    xs = [s.x for s in steps if hasattr(s, "x")]
    ys = [s.y for s in steps if hasattr(s, "y")]
    assert all(math.isfinite(x) for x in xs)
    assert all(math.isfinite(y) for y in ys)
    assert max(xs) - min(xs) > 1.0  # real silhouette, not a degenerate point


def test_expression_shape_blocks_non_positive_radius(generator):
    project = _preset("expression_star_vase")
    data = project.model_dump()
    data["morph_shape"]["keyframes"][0]["shape"] = {"kind": "expression", "expression": "sin(theta)"}
    project = Project.model_validate(data)
    errors = generator.validate(project)
    assert any("sin(theta)" in e and "theta" in e for e in errors)


def test_expression_shape_blocks_parse_error(generator):
    project = _preset("expression_star_vase")
    data = project.model_dump()
    data["morph_shape"]["keyframes"][0]["shape"] = {"kind": "expression", "expression": "bogus_ident + 1"}
    # schema-level validation must reject this at model_validate time
    with pytest.raises(Exception, match="invalid expression"):
        Project.model_validate(data)
