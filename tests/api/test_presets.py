"""Endpoint tests for the read-only presets API."""

from __future__ import annotations

import json
import pathlib

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.schemas.project import Project

ROOT = pathlib.Path(__file__).resolve().parents[2]
PRESET_PATH = ROOT / "presets" / "lampshade_ripple_v1.json"


@pytest.fixture
def client():
    return TestClient(app)


def test_presets_listed(client):
    response = client.get("/api/presets")
    assert response.status_code == 200
    ids = {p["id"] for p in response.json()}
    assert "lampshade_ripple_v1" in ids


def test_preset_entry_shape(client):
    preset = next(p for p in client.get("/api/presets").json() if p["id"] == "lampshade_ripple_v1")
    assert preset["name"]
    assert preset["generatorId"] == "ripple-mesh"
    assert "description" in preset


def test_preset_round_trip(client):
    response = client.get("/api/presets/lampshade_ripple_v1")
    assert response.status_code == 200
    data = response.json()
    # The served preset must validate through the same Project model the
    # preview endpoint uses — data only, never executed.
    project = Project.model_validate(data)
    assert project.generator.id == "ripple-mesh"
    assert project.generator.version == 1
    # CamelCase aliases (the shape the frontend posts to /api/preview).
    assert "schemaVersion" in data
    assert "generator" in data


def test_all_presets_serve_and_validate(client):
    presets = client.get("/api/presets").json()
    assert len(presets) >= 7, "expected the seven preset projects to be listed"
    for summary in presets:
        response = client.get(f"/api/presets/{summary['id']}")
        assert response.status_code == 200
        data = response.json()
        # Every preset must validate through the same Project model the API uses.
        project = Project.model_validate(data)
        assert project.schema_version in (1, 2)
        assert project.generator.id
        assert project.generator.version >= 1
        assert summary["id"] == summary["id"].lower()
        assert summary["generatorId"] == project.generator.id


def test_morph_mesh_presets_serve_and_validate(client):
    for preset_id in ("circle_to_star", "polygon_to_blob_twist", "wobble_vase", "expression_star_vase", "drawn_blob", "swirl_vase", "noise_wobble_vase", "metaball_vase", "elliptical_twist_vase", "warped_ripple_vase", "phase_drift_vase"):
        response = client.get(f"/api/presets/{preset_id}")
        assert response.status_code == 200
        data = response.json()
        project = Project.model_validate(data)
        assert project.generator.id == "morph-mesh"
        assert project.generator.version == 1
        assert project.schema_version == 2
        assert project.morph_shape is not None
        assert len(project.morph_shape.keyframes) >= 2


def test_morph_mesh_presets_generate_preview(client):
    from app.service import build_preview

    for preset_id in ("circle_to_star", "polygon_to_blob_twist", "wobble_vase", "expression_star_vase", "drawn_blob", "swirl_vase", "noise_wobble_vase", "metaball_vase", "elliptical_twist_vase", "warped_ripple_vase", "phase_drift_vase"):
        data = client.get(f"/api/presets/{preset_id}").json()
        project = Project.model_validate(data)
        payload = build_preview(project)
        assert payload["diagnostics"]["errors"] == []
        assert payload["generator"] == {"id": "morph-mesh", "version": 1}
        assert payload["paths"], "expected generated paths"
        assert payload["stats"]["extrusionInterruptions"] == 0


def test_preset_file_matches_served_payload(client):
    served = client.get("/api/presets/lampshade_ripple_v1").json()
    on_disk = json.loads(PRESET_PATH.read_text())
    # Same design, same values — the endpoint must not re-interpret or
    # silently mutate the file.
    assert Project.model_validate(served).model_dump() == Project.model_validate(on_disk).model_dump()


def test_unknown_preset_rejected(client):
    assert client.get("/api/presets/does_not_exist").status_code == 404


@pytest.mark.parametrize("bad_id", [
    "..",
    "../etc",
    "LAMPSHADE_RIPPLE_V1",   # uppercase not allowed
    "not a preset",          # spaces not allowed
    "lampshade_ripple_v1.json",  # file extension not allowed
])
def test_malformed_preset_ids_rejected(client, bad_id):
    response = client.get(f"/api/presets/{bad_id}")
    assert response.status_code == 404
