"""Endpoint tests for the Mesh Studio API."""

from __future__ import annotations

import json
import pathlib
import re
from copy import deepcopy

import pytest
from fastapi.testclient import TestClient

from app.main import app

ROOT = pathlib.Path(__file__).resolve().parents[2]
PRESET_PATH = ROOT / "presets" / "lampshade_ripple_v1.json"


@pytest.fixture
def client():
    return TestClient(app)


@pytest.fixture
def preset_project():
    return json.loads(PRESET_PATH.read_text())


def test_health(client):
    assert client.get("/health").json() == {"status": "ok"}


def test_generators_listed(client):
    gens = client.get("/api/generators").json()
    ids = {g["id"] for g in gens}
    assert {"smooth-spiral", "ripple-mesh"} <= ids


def test_printers_listed(client):
    printers = client.get("/api/printers").json()
    ids = {p["id"] for p in printers}
    assert "bambu_p2s_0.4_pla_textured-pei" in ids
    p2s = next(p for p in printers if p["id"] == "bambu_p2s_0.4_pla_textured-pei")
    assert p2s["printerModel"] == "Bambu Lab P2S"
    assert p2s["status"] == "statically_checked"


def test_preview_of_preset(client, preset_project):
    response = client.post("/api/preview", json=preset_project)
    assert response.status_code == 200
    payload = response.json()

    assert payload["generator"] == {"id": "ripple-mesh", "version": 1}
    assert payload["paths"], "expected generated paths"
    assert payload["stats"]["extrusionInterruptions"] == 0
    assert payload["diagnostics"]["errors"] == []
    assert payload["stats"]["turns"] == pytest.approx(120 / 0.4)

    # Bounding box reflects the silhouette (max radius 55 + amplitude 0.8).
    bb = payload["boundingBox"]
    assert bb["z"] == pytest.approx([0.0, 120.0], abs=1e-6)
    assert max(abs(v) for v in (bb["x"][0], bb["x"][1])) <= 55.8 + 1e-6


def test_preview_morph_mesh_preset(client):
    data = json.loads((ROOT / "presets" / "circle_to_star.json").read_text())
    response = client.post("/api/preview", json=data)
    assert response.status_code == 200
    payload = response.json()
    assert payload["generator"] == {"id": "morph-mesh", "version": 1}
    assert payload["paths"]
    assert payload["diagnostics"]["errors"] == []
    bb = payload["boundingBox"]
    assert bb["z"] == pytest.approx([0.0, 36.0], abs=1e-6)


def test_preview_morph_mesh_rejects_missing_morph_shape(client):
    data = json.loads((ROOT / "presets" / "circle_to_star.json").read_text())
    del data["morphShape"]
    response = client.post("/api/preview", json=data)
    assert response.status_code == 200
    payload = response.json()
    assert any("morphShape" in e for e in payload["diagnostics"]["errors"])


def test_preview_rejects_unknown_generator(client, preset_project):
    bad = deepcopy(preset_project)
    bad["generator"]["id"] = "not-a-generator"
    response = client.post("/api/preview", json=bad)
    assert response.status_code == 200
    payload = response.json()
    assert payload["paths"] == []
    assert any("unknown generator" in e for e in payload["diagnostics"]["errors"])


def test_preview_reports_geometry_errors(client, preset_project):
    bad = deepcopy(preset_project)
    bad["pattern"]["amplitudeMm"] = 60.0  # collapses through the axis
    response = client.post("/api/preview", json=bad)
    assert response.status_code == 200
    payload = response.json()
    assert payload["paths"] == []
    assert any("collapses" in e for e in payload["diagnostics"]["errors"])


def test_preview_rejects_schema_typos(client, preset_project):
    bad = deepcopy(preset_project)
    bad["shpe"] = preset_project["shape"]  # typo'd key must be forbidden
    response = client.post("/api/preview", json=bad)
    assert response.status_code == 422


def test_gcode_export_blocked_on_errors(client, preset_project):
    bad = deepcopy(preset_project)
    bad["pattern"]["amplitudeMm"] = 60.0
    response = client.post("/api/export/gcode", json=bad)
    assert response.status_code == 409
    detail = response.json()["detail"]
    assert any("collapses" in e for e in detail["errors"])


def test_gcode_export_unknown_profile_blocked(client, preset_project):
    bad = deepcopy(preset_project)
    bad["printerProfileId"] = "bambu-p2s-unvalidated"
    response = client.post("/api/export/gcode", json=bad)
    assert response.status_code == 409
    detail = response.json()["detail"]
    assert any("printer profile" in e for e in detail["errors"])


def test_gcode_export_round_trip(client, preset_project):
    response = client.post("/api/export/gcode", json=preset_project)
    assert response.status_code == 200
    gcode = response.text
    assert "G1" in gcode
    assert "; Printer name:" in gcode
    # Relative extrusion mode must be active for the design's E values.
    assert "M83" in gcode or "G91" in gcode
    move_lines = [line for line in gcode.splitlines() if line.startswith("G1 ") and "E" in line]
    assert len(move_lines) > 1000, "expected a long continuous extruding design"


def test_gcode_export_p2s_profile_assembles_machine_job(client, preset_project):
    """Selecting the P2S profile must return the official machine job (heat,
    home, AMS load) — the generic export has none of that and cannot extrude."""
    data = deepcopy(preset_project)
    data["printerProfileId"] = "bambu_p2s_0.4_pla_textured-pei"
    data["shape"]["heightMm"] = 12.0
    data["path"]["risePerTurnMm"] = 0.6
    data["pattern"]["ripplesPerTurn"] = 6
    data["path"]["segmentsPerRipple"] = 6
    data["path"]["segmentsPerTurn"] = 8
    response = client.post("/api/export/gcode", json=data)
    assert response.status_code == 200, response.text
    gcode = response.text
    assert ";======== P2S start gcode==========" in gcode
    assert "M140 S55" in gcode
    assert "M190 S55" in gcode
    assert "G28" in gcode
    assert "Mesh Studio body entry" in gcode
    assert any(line.startswith("G1 ") and " E" in line for line in gcode.splitlines())


def test_gcode_export_centres_design_on_bed(client, preset_project):
    """Regression: imported G-code is read in machine coordinates, so the
    design body must be translated to the 256 mm Bambu plate centre
    (128, 128) instead of sitting at the design origin (0, 0)."""
    gcode = client.post("/api/export/gcode", json=preset_project).text
    body = gcode.split("; END OF PRIMER PROCEDURE")[-1]
    xs: list[float] = []
    ys: list[float] = []
    zs: list[float] = []
    for line in body.splitlines():
        if not line.startswith(("G0 ", "G1 ")):
            continue
        for axis, values in (("X", xs), ("Y", ys), ("Z", zs)):
            match = re.search(rf"{axis}(-?\d+(?:\.\d+)?)", line)
            if match:
                values.append(float(match.group(1)))
    assert (min(xs) + max(xs)) / 2 == pytest.approx(128.0, abs=0.01)
    assert (min(ys) + max(ys)) / 2 == pytest.approx(128.0, abs=0.01)
    # Z is lifted by the extrusion height so the first strand rests on the plate.
    assert min(zs) >= preset_project["extrusion"]["heightMm"] - 1e-9


def test_preview_draft_resolution_caps_points(client):
    data = json.loads((ROOT / "presets" / "wobble_vase.json").read_text())
    data["path"]["segmentsPerTurn"] = 1500
    full = client.post("/api/preview", json=data).json()
    draft = client.post("/api/preview?resolution=draft", json=data).json()
    assert draft["stats"]["pointCount"] < full["stats"]["pointCount"]
    assert draft["stats"]["pointCount"] <= 40_000


def test_preview_draft_resolution_for_ripple_mesh(client, preset_project):
    preset_project["path"]["segmentsPerTurn"] = 1200
    full = client.post("/api/preview", json=preset_project).json()
    draft = client.post("/api/preview?resolution=draft", json=preset_project).json()
    assert draft["stats"]["pointCount"] < full["stats"]["pointCount"]
    assert draft["stats"]["pointCount"] <= 40_000


def test_preview_invalid_resolution_rejected(client, preset_project):
    response = client.post("/api/preview?resolution=bogus", json=preset_project)
    assert response.status_code == 422
