"""Tests for the P2S validation tools (bin/p2s_export_inspect.py and
bin/p2s_reference_diff.py).

These tools bypass the API export gate by importing the job builder directly; the
tests verify the tools' own logic: block extraction, normalized comparison, body
stats, fixture integrity, and CLI exit codes.
"""

from __future__ import annotations

import json
import pathlib
import re
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "bin"))
sys.path.insert(0, str(ROOT / "services" / "api"))

import p2s_export_inspect as inspect_tool  # noqa: E402
import p2s_reference_diff as diff_tool  # noqa: E402
from app.printers.bambu_p2s import job_builder  # noqa: E402
from app.printers.bambu_p2s.configuration import SUPPORTED_CONFIG  # noqa: E402
from app.schemas.project import (  # noqa: E402
    ExtrusionParams,
    GeneratorRef,
    PathParams,
    Pattern,
    ProfilePoint,
    Project,
    Shape,
)


def small_project() -> Project:
    return Project(
        generator=GeneratorRef(id="smooth-spiral", version=1),
        name="inspect/diff test specimen",
        shape=Shape(
            height_mm=6.0,
            profile=[ProfilePoint(height_fraction=0.0, radius_mm=10.0)],
        ),
        pattern=Pattern(ripples_per_turn=0, amplitude_mm=0.0),
        path=PathParams(rise_per_turn_mm=1.0, segments_per_turn=24),
        extrusion=ExtrusionParams(width_mm=0.45, height_mm=0.2),
        printer_profile_id=SUPPORTED_CONFIG["id"],
    )


def build_job():
    project = small_project()
    gcode, diag = job_builder.build_p2s_job(project)
    assert gcode is not None, diag
    return project, gcode


# -- fixture verification --------------------------------------------------------------

def test_fixture_verification_all_ok():
    results = inspect_tool.verify_fixtures()
    assert results, "MANIFEST.json should list fixtures"
    assert all(r["ok"] for r in results), [r for r in results if not r["ok"]]


# -- block extraction (our job) -------------------------------------------------------------

def test_extract_blocks_ours():
    _, gcode = build_job()
    blocks = diff_tool.extract_blocks(gcode)
    assert blocks["ok"]
    assert blocks["start"], "start block must be non-empty"
    assert blocks["end"], "end block must be non-empty"
    assert blocks["body"], "body must be non-empty"
    # Our start block is anchored by the Mesh Studio body entry marker.
    assert any("Mesh Studio body entry" in l for l in blocks["body"][:1]) or any(
        "Mesh Studio body entry" in l for l in blocks["body"]
    )
    assert blocks["start"][0].strip() == ";======== P2S start gcode=========="
    assert blocks["end"][0].strip() == ";======== P2S end gcode =========="


def test_extract_blocks_reference_anchored_at_m500():
    ours = build_job()[1]
    ref = ours.replace(
        ";==== Mesh Studio body entry: explicit state contract ====",
        ";==== Mesh Studio body entry (replaced by reference body) ====",
    )
    # Drop the Mesh Studio markers entirely: emulate a Bambu Studio export.
    lines = ours.splitlines()
    entry_idx = next(i for i, l in enumerate(lines) if "Mesh Studio body entry" in l)
    exit_idx = next(i for i, l in enumerate(lines) if "Mesh Studio body exit" in l)
    end_idx = next(i for i, l in enumerate(lines) if "P2S end gcode" in l)
    reference_lines = lines[:entry_idx] + ["G1 X128 Y128 Z0.2 E2.0 ; reference design move"] + lines[end_idx:]
    reference = "\n".join(reference_lines)
    blocks = diff_tool.extract_blocks(reference)
    assert blocks["ok"]
    assert blocks["start"], "reference start block must be non-empty"
    assert blocks["start"][-1].strip() == "M500 D1", "reference start block must end at M500 D1"
    assert any("reference design move" in l for l in blocks["body"])
    assert blocks["end"], "reference end block must be non-empty"


# -- normalized comparison ---------------------------------------------------------------

def test_normalize_line_ignores_coordinates():
    cmd, params = diff_tool.normalize_line("G1 X10.0 Y20.0 Z1.5 I2.0 J3.0 E0.2 F3000")
    assert cmd == "G1"
    assert ("E", "0.2") in params
    assert ("F", "3000") in params
    # Coordinates must be dropped.
    assert all(k not in ("X", "Y", "Z", "I", "J") for k, _ in params)


def test_normalize_line_normalizes_numbers():
    cmd, params = diff_tool.normalize_line("M140 S55.0")
    assert cmd == "M140"
    assert ("S", "55") in params


def test_compare_blocks_identical_pass():
    lines = ["M140 S55", "M104 S140", "M106 S255"]
    cmp = diff_tool.compare_blocks(lines, lines, "start")
    assert cmp["identicalNormalized"]
    assert cmp["normalized"]["onlyInOurs"] == []
    assert cmp["normalized"]["onlyInReference"] == []


def test_compare_blocks_detects_injected_param_change():
    ours = ["M140 S55", "M104 S140"]
    reference = ["M140 S60", "M104 S140"]
    cmp = diff_tool.compare_blocks(ours, reference, "start")
    assert not cmp["identicalNormalized"]
    assert ("M140", (("S", "60"),)) in cmp["normalized"]["onlyInReference"]
    assert ("M140", (("S", "55"),)) in cmp["normalized"]["onlyInOurs"]


def test_compare_blocks_detects_injected_command_change():
    ours = ["M140 S55"]
    reference = ["M104 S55"]
    cmp = diff_tool.compare_blocks(ours, reference, "start")
    assert not cmp["identicalNormalized"]


def test_compare_blocks_detects_injected_coordinate_change_only_as_line_diff():
    # Coordinates are ignored by the normalized diff; a pure coordinate change must not
    # be reported as a normalized difference (it is a placement/body delta, not a template delta).
    ours = ["G1 X128.0 Y128.0 Z1.0 E0.2"]
    reference = ["G1 X64.0 Y64.0 Z1.0 E0.2"]
    cmp = diff_tool.compare_blocks(ours, reference, "body")
    assert cmp["identicalNormalized"]
    assert cmp["lineDiff"], "line-by-line diff should still show the change"


def test_compare_blocks_ignores_comments():
    ours = ["M140 S55 ; heat bed", "M104 S140"]
    reference = ["M140 S55", "M104 S140 ; heat nozzle"]
    cmp = diff_tool.compare_blocks(ours, reference, "start")
    assert cmp["identicalNormalized"]


# -- body summary -------------------------------------------------------------------------

def test_body_summary_counts_moves():
    _, gcode = build_job()
    summary = diff_tool.body_summary(gcode)
    # Every body move is either the single approach G0 or an extruding G1.
    assert summary["moveCount"] == summary["approachCount"] + summary["extrudingCount"]
    assert summary["approachCount"] == 1
    assert summary["extrudingCount"] >= 1


def test_body_stats_monotonic_z_has_no_regression():
    _, gcode = build_job()
    stats = inspect_tool.body_stats(gcode)
    assert stats["zRegressionWithinTurn"]["maxSingleStep"] == pytest.approx(0.0, abs=1e-6)
    assert stats["extrusionPointCount"] >= 1
    assert stats["eRange"]["total"] is not None and stats["eRange"]["total"] > 0
    assert stats["zSpan"]["max"] > stats["zSpan"]["min"]


def test_body_stats_z_regression_detected():
    # Synthetic body with a Z dip inside one turn: regression must be reported.
    body = (
        ";==== Mesh Studio body entry: explicit state contract ====\n"
        "G90\n"
        "M83\n"
        "G1 X10.0 Y10.0 Z1.0 E0.2\n"
        "G1 X50.0 Y10.0 Z2.0 E0.2\n"   # rise
        "G1 X50.0 Y50.0 Z1.5 E0.2\n"   # dip (regression 0.5)
        "G1 X10.0 Y50.0 Z2.2 E0.2\n"   # rise again
        ";==== Mesh Studio body exit: explicit state contract ====\n"
    )
    stats = inspect_tool.body_stats(body)
    assert stats["zRegressionWithinTurn"]["maxSingleStep"] == pytest.approx(0.5, abs=1e-6)
    assert stats["zRegressionWithinTurn"]["maxPeakToTrough"] == pytest.approx(0.5, abs=1e-6)


def test_body_stats_turn_count_matches_design():
    _, gcode = build_job()
    stats = inspect_tool.body_stats(gcode)
    # smooth-spiral: 6mm height / 1.0mm per turn = 6 turns
    assert stats["zRegressionWithinTurn"]["turnCount"] == 6


# -- inspect CLI plumbing ------------------------------------------------------------------

def test_build_report_ok_and_writes_artifact(tmp_path):
    project, _ = build_job()
    project_json = tmp_path / "specimen.json"
    project_json.write_text(json.dumps(project.model_dump(mode="json", by_alias=True)), encoding="utf-8")
    out = tmp_path / "specimen.p2s.gcode"
    report = inspect_tool.build_report(project_json, out)
    assert report["ok"]
    assert out.exists()
    assert report["totalLines"] > 0
    assert all(f["ok"] for f in report["fixtureVerification"])
    assert report["blocks"]["markersFound"]["entry"] and report["blocks"]["markersFound"]["exit"]
    assert report["body"]["extrusionPointCount"] >= 1


def test_build_report_blocked_on_unknown_profile(tmp_path):
    project = small_project()
    project.printer_profile_id = "not-a-real-profile"
    project_json = tmp_path / "specimen.json"
    project_json.write_text(json.dumps(project.model_dump(mode="json", by_alias=True)), encoding="utf-8")
    report = inspect_tool.build_report(project_json, tmp_path / "out.gcode")
    assert not report["ok"]
    assert report["errors"]


# -- CLI exit codes --------------------------------------------------------------------------

def test_diff_cli_clean_reference_exits_zero(tmp_path, capsys, monkeypatch):
    project, gcode = build_job()
    project_json = tmp_path / "specimen.json"
    project_json.write_text(json.dumps(project.model_dump(mode="json", by_alias=True)), encoding="utf-8")
    # Reference = our own job (identical blocks) with a fake purge line added.
    ref_lines = gcode.splitlines()
    entry_idx = next(i for i, l in enumerate(ref_lines) if "Mesh Studio body entry" in l)
    exit_idx = next(i for i, l in enumerate(ref_lines) if "Mesh Studio body exit" in l)
    end_idx = next(i for i, l in enumerate(ref_lines) if "P2S end gcode" in l)
    reference = "\n".join(ref_lines[:entry_idx]
                          + ["G1 X10.00 Y10.00 Z0.20 E2.50 ; prime", "G1 X50.00 Y50.00 Z0.20 ; travel"]
                          + ref_lines[exit_idx:end_idx]
                          + ref_lines[end_idx:])
    ref_path = tmp_path / "reference.gcode"
    ref_path.write_text(reference, encoding="utf-8")

    monkeypatch.setattr(sys, "argv", ["p2s_reference_diff.py", "--reference", str(ref_path), "--project", str(project_json)])
    rc = diff_tool.main()
    assert rc == 0, capsys.readouterr().out


def test_diff_cli_missing_reference_exits_two(tmp_path, capsys, monkeypatch):
    project, _ = build_job()
    project_json = tmp_path / "specimen.json"
    project_json.write_text(json.dumps(project.model_dump(mode="json", by_alias=True)), encoding="utf-8")
    monkeypatch.setattr(sys, "argv", ["p2s_reference_diff.py", "--reference", str(tmp_path / "nope.gcode"), "--project", str(project_json)])
    rc = diff_tool.main()
    assert rc == 2
