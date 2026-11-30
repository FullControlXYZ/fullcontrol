#!/usr/bin/env python3
"""p2s_export_inspect.py -- assemble the Mesh Studio P2S job for a project and emit a summary report.

This tool deliberately bypasses the ALLOWED_EXPORT_PROFILES API gate by importing the
job builder directly (the API gate stays intact in services/api/app/service.py). It is
for validation work: it writes the assembled artifact to a file and reports what it
contains -- block lengths, fixture integrity, body stats -- so a human can check the
job before ever printing it.

Usage:
    python bin/p2s_export_inspect.py <project.json> [--out <job.gcode>] [--json]

Exit codes: 0 = job assembled; 1 = blocked by validation/builder errors; 2 = bad usage.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "services" / "api"))

from app.printers.bambu_p2s import job_builder  # noqa: E402
from app.printers.bambu_p2s.configuration import FIXTURES, P2SConfiguration, SUPPORTED_CONFIG  # noqa: E402
from app.schemas.project import Project  # noqa: E402

START_MARKER = ";======== P2S start gcode=========="
END_MARKER = ";======== P2S end gcode =========="
ENTRY_MARKER = "Mesh Studio body entry"
EXIT_MARKER = "Mesh Studio body exit"

_MANIFEST = ROOT / "services" / "api" / "app" / "printers" / "bambu_p2s" / "fixtures" / "MANIFEST.json"
_XYZE = {
    "X": re.compile(r"X(-?[\d.]+)"),
    "Y": re.compile(r"Y(-?[\d.]+)"),
    "Z": re.compile(r"Z(-?[\d.]+)"),
    "E": re.compile(r"E(-?[\d.]+)"),
}


# -- fixture verification ----------------------------------------------------------------

def load_manifest() -> dict:
    return json.loads(_MANIFEST.read_text(encoding="utf-8"))


def verify_fixtures() -> list[dict]:
    """Byte-for-byte check of every fixture pinned in MANIFEST.json."""
    results = []
    for entry in load_manifest()["files"]:
        path = FIXTURES / entry["path"]
        try:
            digest = hashlib.sha256(path.read_bytes()).hexdigest()
            ok = digest == entry["sha256"]
            results.append({"path": entry["path"], "ok": ok, "sha256": digest, "expected": entry["sha256"]})
        except OSError as exc:
            results.append({"path": entry["path"], "ok": False, "error": str(exc)})
    return results


# -- block extraction ------------------------------------------------------------------

def extract_blocks(gcode: str) -> dict:
    """Split an assembled job into header / start block / entry contract+body / exit contract+end block."""
    lines = gcode.splitlines()
    start_idx = next((i for i, l in enumerate(lines) if START_MARKER in l), None)
    entry_idx = next((i for i, l in enumerate(lines) if ENTRY_MARKER in l), None)
    exit_idx = next((i for i, l in enumerate(lines) if EXIT_MARKER in l), None)
    end_idx = next((i for i, l in enumerate(lines) if END_MARKER in l), None)
    return {
        "header": lines[:start_idx] if start_idx is not None else lines,
        "start": lines[start_idx:entry_idx] if start_idx is not None and entry_idx is not None else [],
        "entry_and_body": lines[entry_idx:exit_idx] if entry_idx is not None and exit_idx is not None else [],
        "end": lines[end_idx:] if end_idx is not None else [],
        "start_marker_found": start_idx is not None,
        "end_marker_found": end_idx is not None,
        "entry_marker_found": entry_idx is not None,
        "exit_marker_found": exit_idx is not None,
    }


def body_lines(gcode: str) -> list[str]:
    """Executable lines of the generated body (between entry/exit markers)."""
    blocks = extract_blocks(gcode)
    return [l for l in blocks["entry_and_body"] if l.split(";", 1)[0].strip()]


# -- body stats --------------------------------------------------------------------------

def _parse_moves(lines: list[str]) -> list[dict]:
    moves = []
    for lineno, raw in enumerate(lines, start=1):
        line = raw.split(";", 1)[0].strip()
        if not line:
            continue
        cmd = line.split()[0] if line.split() else ""
        if not re.match(r"^G[01](?!\d)", cmd):
            continue
        vals = {}
        for letter, pattern in _XYZE.items():
            m = pattern.search(line)
            vals[letter] = float(m.group(1)) if m else None
        moves.append({"lineno": lineno, "cmd": cmd, "X": vals["X"], "Y": vals["Y"], "Z": vals["Z"], "E": vals["E"]})
    return moves


def body_stats(gcode: str) -> dict:
    moves = _parse_moves(body_lines(gcode))
    # Track absolute positions (G90 is enforced inside the body).
    x = y = z = None
    points = []
    for m in moves:
        if m["X"] is not None: x = m["X"]
        if m["Y"] is not None: y = m["Y"]
        if m["Z"] is not None: z = m["Z"]
        points.append({"x": x, "y": y, "z": z, "e": m["E"], "cmd": m["cmd"]})

    extruding = [p for p in points if p["cmd"] == "G1" and p["e"] is not None]
    approach = [p for p in points if p["cmd"] == "G0"]

    segments = []
    for i in range(1, len(points)):
        a, b = points[i - 1], points[i]
        if a["x"] is None or b["x"] is None or a["y"] is None or b["y"] is None or a["z"] is None or b["z"] is None:
            continue
        segments.append(math.sqrt((b["x"] - a["x"]) ** 2 + (b["y"] - a["y"]) ** 2 + (b["z"] - a["z"]) ** 2))

    e_values = [p["e"] for p in extruding]
    extrusion_length = 0.0
    for i in range(1, len(points)):
        a, b = points[i - 1], points[i]
        if b["cmd"] == "G1" and b["e"] is not None and a["x"] is not None and b["x"] is not None:
            extrusion_length += math.sqrt((b["x"] - a["x"]) ** 2 + (b["y"] - a["y"]) ** 2)

    # Z regression within a turn: track cumulative angle around the design centroid.
    design_points = [p for p in extruding if p["x"] is not None and p["y"] is not None]
    z_regression = {"maxPeakToTrough": 0.0, "maxSingleStep": 0.0, "turnCount": 0}
    if len(design_points) >= 2:
        cx = sum(p["x"] for p in design_points) / len(design_points)
        cy = sum(p["y"] for p in design_points) / len(design_points)
        angles = [math.atan2(p["y"] - cy, p["x"] - cx) for p in design_points]
        cumulative = [angles[0]]
        for a in angles[1:]:
            prev = cumulative[-1]
            delta = (a - prev + math.pi) % (2 * math.pi) - math.pi
            cumulative.append(prev + delta)
        turns = [c / (2 * math.pi) for c in cumulative]
        z_regression["turnCount"] = max(1, round(cumulative[-1] / (2 * math.pi))) if cumulative[-1] > 0 else 1
        current_turn = None
        run: list[dict] = []
        for p, t in zip(design_points, turns):
            turn = int(t)
            if turn != current_turn:
                if run:
                    _regression_for_run(run, z_regression)
                current_turn = turn
                run = []
            run.append(p)
        if run:
            _regression_for_run(run, z_regression)

    zs = [p["z"] for p in extruding if p["z"] is not None]
    return {
        "moveCount": len(moves),
        "approachMoveCount": len(approach),
        "extrusionPointCount": len(extruding),
        "extrusionLengthMm": extrusion_length,
        "eRange": {"min": min(e_values) if e_values else None,
                   "max": max(e_values) if e_values else None,
                   "total": sum(e_values) if e_values else None},
        "segmentLengthMm": {"max": max(segments) if segments else None,
                           "mean": (sum(segments) / len(segments)) if segments else None},
        "zRegressionWithinTurn": z_regression,
        "zSpan": {"min": min(zs) if zs else None, "max": max(zs) if zs else None},
        "designCentroid": (sum(p["x"] for p in design_points) / len(design_points),
                           sum(p["y"] for p in design_points) / len(design_points)) if design_points else None,
    }


def _regression_for_run(run: list[dict], out: dict) -> None:
    """Z regression inside one turn: how far the nozzle dips below its running peak."""
    peak = run[0]["z"]
    max_dip = 0.0
    prev_z = run[0]["z"]
    max_step = 0.0
    for p in run[1:]:
        if p["z"] is None:
            continue
        peak = max(peak, p["z"])
        max_dip = max(max_dip, peak - p["z"])
        max_step = max(max_step, prev_z - p["z"])
        prev_z = p["z"]
    out["maxPeakToTrough"] = max(out["maxPeakToTrough"], max_dip)
    out["maxSingleStep"] = max(out["maxSingleStep"], max_step)


# -- CLI --------------------------------------------------------------------------------

def build_report(project_path: Path, out_path: Path | None) -> dict:
    raw = json.loads(project_path.read_text(encoding="utf-8"))
    project = Project.model_validate(raw)
    warnings = []
    if project.printer_profile_id != SUPPORTED_CONFIG["id"]:
        warnings.append(
            f"printerProfileId {project.printer_profile_id!r} != supported profile "
            f"{SUPPORTED_CONFIG['id']!r}; job builder will reject this"
        )

    gcode, diag = job_builder.build_p2s_job(project)
    if gcode is None:
        return {"ok": False, "errors": diag.get("errors", []), "warnings": warnings + diag.get("warnings", [])}

    if out_path is None:
        out_path = project_path.with_suffix(".p2s.gcode")
    out_path.write_text(gcode, encoding="utf-8")

    blocks = extract_blocks(gcode)
    stats = body_stats(gcode)
    return {
        "ok": True,
        "project": project.name,
        "printerProfileId": project.printer_profile_id,
        "outputPath": str(out_path),
        "sha256": hashlib.sha256(gcode.encode("utf-8")).hexdigest(),
        "totalLines": len(gcode.splitlines()),
        "fixtureVerification": verify_fixtures(),
        "blocks": {
            "startLines": len(blocks["start"]),
            "endLines": len(blocks["end"]),
            "markersFound": {
                "start": blocks["start_marker_found"],
                "end": blocks["end_marker_found"],
                "entry": blocks["entry_marker_found"],
                "exit": blocks["exit_marker_found"],
            },
        },
        "body": stats,
        "warnings": warnings + diag.get("warnings", []),
        "diagnostics": diag,
    }


def _print_report(report: dict) -> None:
    if not report["ok"]:
        print("P2S export inspect -- BLOCKED")
        for e in report["errors"]:
            print(f"  error: {e}")
        for w in report["warnings"]:
            print(f"  warning: {w}")
        return
    print(f"P2S export inspect -- {report['project']}")
    print(f"  profile: {report['printerProfileId']} (status: {SUPPORTED_CONFIG['status']})")
    print(f"  output:  {report['outputPath']}")
    print(f"  lines:   {report['totalLines']}   sha256: {report['sha256']}")
    print()
    print("Fixture verification (pinned upstream, byte-for-byte vs MANIFEST.json):")
    for f in report["fixtureVerification"]:
        mark = "OK " if f["ok"] else "FAIL"
        suffix = f"  ({f.get('error', '')})" if not f["ok"] and f.get("error") else ""
        print(f"  [{mark}] {f['path']}{suffix}")
    print()
    b = report["blocks"]
    print(f"Blocks: start {b['startLines']} lines, end {b['endLines']} lines")
    print(f"  markers found: {b['markersFound']}")
    s = report["body"]
    print()
    print("Body stats:")
    print(f"  moves: {s['moveCount']}  (approach G0: {s['approachMoveCount']}, extruding G1: {s['extrusionPointCount']})")
    print(f"  extrusion length: {s['extrusionLengthMm']:.1f} mm")
    e = s["eRange"]
    print(f"  E per move: min {e['min']:.5f}, max {e['max']:.5f}, cumulative {e['total']:.2f}")
    seg = s["segmentLengthMm"]
    print(f"  segment length: max {seg['max']:.3f} mm, mean {seg['mean']:.3f} mm")
    zr = s["zRegressionWithinTurn"]
    print(f"  Z regression within a turn: max peak-to-trough {zr['maxPeakToTrough']:.4f} mm, "
          f"max single step {zr['maxSingleStep']:.4f} mm ({zr['turnCount']} turn(s))")
    print(f"  Z span: {s['zSpan']['min']:.3f} .. {s['zSpan']['max']:.3f} mm")
    if s["designCentroid"]:
        print(f"  design centroid: ({s['designCentroid'][0]:.2f}, {s['designCentroid'][1]:.2f}) mm")
    if report["warnings"]:
        print()
        print("Warnings:")
        for w in report["warnings"]:
            print(f"  - {w}")


def main() -> int:
    parser = argparse.ArgumentParser(description="Assemble a Mesh Studio P2S job and report on it.")
    parser.add_argument("project", type=Path, help="Path to a Mesh Studio project document (JSON)")
    parser.add_argument("--out", type=Path, default=None, help="Output .gcode path (default: <project-stem>.p2s.gcode)")
    parser.add_argument("--json", action="store_true", help="Print the full report as JSON instead of text")
    args = parser.parse_args()

    if not args.project.exists():
        print(f"error: project file not found: {args.project}", file=sys.stderr)
        return 2

    report = build_report(args.project, args.out)
    if args.json:
        print(json.dumps(report, indent=2))
    else:
        _print_report(report)
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
