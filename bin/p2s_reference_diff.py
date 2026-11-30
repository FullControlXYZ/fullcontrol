#!/usr/bin/env python3
"""p2s_reference_diff.py -- compare our assembled P2S job against a Bambu Studio reference export.

The reference is a .gcode produced by slicing one simple object (e.g. a 40 mm cylinder,
0.2 mm layers, PLA) in Bambu Studio for the P2S with your usual profile (Phase P1.3).

What it does:
  1. Extracts the start/end blocks from both files (they share the same official templates).
  2. Reports a line-by-line diff (comments stripped) of both blocks.
  3. Reports a normalized diff that ignores coordinates (X/Y/Z/I/J/R) and reports only
     commands and non-coordinate parameters that differ (temps, M402 K, M204 accelerations,
     fan commands, prime/purge moves, bed placement moves).
  4. Reports body-level deltas: purge/prime presence, placement (first-extrusion XY),
     move counts.

Usage:
    python bin/p2s_reference_diff.py --reference <bambu_studio_reference.gcode> \
        (--project <project.json> | --our-gcode <job.gcode>)

Exit codes: 0 = clean template match (start/end blocks identical after normalization);
            1 = template mismatch; 2 = usage/file error.
"""

from __future__ import annotations

import argparse
import difflib
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "services" / "api"))

from app.printers.bambu_p2s import job_builder  # noqa: E402
from app.printers.bambu_p2s.configuration import SUPPORTED_CONFIG  # noqa: E402
from app.schemas.project import Project  # noqa: E402

START_MARKER = ";======== P2S start gcode=========="
END_MARKER = ";======== P2S end gcode =========="
ENTRY_MARKER = "Mesh Studio body entry"
EXIT_MARKER = "Mesh Studio body exit"

# Parameters that are coordinates; everything else is reported by the normalized diff.
_COORDINATE_PARAMS = {"X", "Y", "Z", "I", "J", "R"}
_PARAM = re.compile(r"([A-Za-z])(-?[\d.]+)")
_CMD = re.compile(r"^([A-Za-z][0-9.]*)")


# -- extraction helpers -------------------------------------------------------------------

def extract_blocks(gcode: str) -> dict:
    """Split a job into header / start block / body / end block.

    Our own jobs use the Mesh Studio body markers; a Bambu Studio reference uses the
    same official template markers but has no body markers. The official start template
    ends with the "M500 D1" command, so the reference's start block is anchored there.
    """
    lines = gcode.splitlines()
    start_idx = next((i for i, l in enumerate(lines) if START_MARKER in l), None)
    end_idx = next((i for i, l in enumerate(lines) if END_MARKER in l), None)
    entry_idx = next((i for i, l in enumerate(lines) if ENTRY_MARKER in l), None)
    exit_idx = next((i for i, l in enumerate(lines) if EXIT_MARKER in l), None)

    if start_idx is None or end_idx is None:
        return {"header": [], "start": [], "body": lines, "end": [], "ok": False}

    if entry_idx is not None and exit_idx is not None and start_idx < entry_idx < exit_idx < end_idx:
        # Our job: start block = [start_marker, entry), body = [entry, exit), end = [end_marker, EOF)
        return {
            "header": lines[:start_idx],
            "start": lines[start_idx:entry_idx],
            "body": lines[entry_idx:exit_idx],
            "end": lines[end_idx:],
            "ok": True,
        }
    # Bambu Studio reference: start = [start_marker, M500 D1], body = between, end = [end_marker, EOF)
    m500_idx = next((i for i in range(start_idx, end_idx) if _strip_comments(lines[i]).startswith("M500")), None)
    if m500_idx is None:
        return {"header": lines[:start_idx], "start": [], "body": lines[start_idx:end_idx], "end": lines[end_idx:], "ok": False}
    return {
        "header": lines[:start_idx],
        "start": lines[start_idx:m500_idx + 1],
        "body": lines[m500_idx + 1:end_idx],
        "end": lines[end_idx:],
        "ok": True,
    }


def _strip_comments(line: str) -> str:
    line = line.split(";", 1)[0].strip()
    return line


def normalize_line(line: str) -> tuple[str, tuple[tuple[str, str], ...]] | None:
    """Normalize a line to (command, ((param, value), ...)) ignoring coordinates."""
    line = _strip_comments(line)
    if not line:
        return None
    cmd_match = _CMD.match(line)
    if not cmd_match:
        return ("TEXT", (("TEXT", line),))
    cmd = cmd_match.group(1).upper()
    rest = line[cmd_match.end():]
    params = []
    for letter, value in _PARAM.findall(rest):
        if letter.upper() in _COORDINATE_PARAMS:
            continue
        try:
            num = float(value)
            # Normalize numbers: 140.0 -> 140, 0.400000 -> 0.4
            if num == int(num) and abs(num) < 1e15:
                value = str(int(num))
            else:
                value = f"{num:.6f}".rstrip("0").rstrip(".")
        except ValueError:
            pass
        params.append((letter.upper(), value))
    params.sort(key=lambda kv: kv[0])
    return (cmd, tuple(params))


def normalized_lines(lines: list[str]) -> list[tuple[str, tuple]]:
    out = []
    for line in lines:
        n = normalize_line(line)
        if n is not None:
            out.append(n)
    return out


# -- comparison helpers ------------------------------------------------------------------

def compare_blocks(our_lines: list[str], ref_lines: list[str], name: str) -> dict:
    """Line-by-line and normalized comparison of two blocks."""
    our_stripped = [_strip_comments(l) for l in our_lines if _strip_comments(l)]
    ref_stripped = [_strip_comments(l) for l in ref_lines if _strip_comments(l)]

    line_diff = list(difflib.unified_diff(
        ref_stripped, our_stripped, fromfile="reference", tofile="ours", lineterm="", n=2,
    ))

    our_norm = normalized_lines(our_lines)
    ref_norm = normalized_lines(ref_lines)
    matcher = difflib.SequenceMatcher(None, ref_norm, our_norm, autojunk=False)
    added, removed, changed = [], [], []
    for tag, i1, i2, j1, j2 in matcher.get_opcodes():
        if tag == "equal":
            continue
        if tag in ("replace", "delete"):
            for k in range(i1, i2):
                removed.append(ref_norm[k])
        if tag in ("replace", "insert"):
            for k in range(j1, j2):
                added.append(our_norm[k])
        if tag == "replace":
            changed.append((ref_norm[i1:i2], our_norm[j1:j2]))

    return {
        "name": name,
        "lineCount": {"ours": len(our_stripped), "reference": len(ref_stripped)},
        "lineDiff": line_diff,
        "normalized": {
            "ours": len(our_norm),
            "reference": len(ref_norm),
            "onlyInOurs": added,
            "onlyInReference": removed,
        },
        "identicalNormalized": len(added) == 0 and len(removed) == 0,
    }


def body_summary(gcode: str) -> dict:
    """Facts about the body region of an assembled job (ours or reference)."""
    blocks = extract_blocks(gcode)
    body = blocks["body"] if blocks.get("body") else blocks.get("reference_body", [])
    moves = []
    for raw in body:
        line = _strip_comments(raw)
        if not line:
            continue
        cmd = line.split()[0] if line.split() else ""
        if not re.match(r"^G[01](?!\d)", cmd):
            continue
        x = re.search(r"X(-?[\d.]+)", line)
        y = re.search(r"Y(-?[\d.]+)", line)
        z = re.search(r"Z(-?[\d.]+)", line)
        e = re.search(r"E(-?[\d.]+)", line)
        moves.append({
            "cmd": cmd,
            "x": float(x.group(1)) if x else None,
            "y": float(y.group(1)) if y else None,
            "z": float(z.group(1)) if z else None,
            "e": float(e.group(1)) if e else None,
        })
    extruding = [m for m in moves if m["cmd"] == "G1" and m["e"] is not None]
    approach = [m for m in moves if m["cmd"] == "G0"]
    return {
        "moveCount": len(moves),
        "approachCount": len(approach),
        "extrudingCount": len(extruding),
        "firstMove": moves[0] if moves else None,
        "firstExtrudingMove": extruding[0] if extruding else None,
        "lastMove": moves[-1] if moves else None,
        "extrudingInFirst10": sum(1 for m in moves[:10] if m["cmd"] == "G1" and m["e"] is not None),
    }


def body_moves(gcode: str) -> list[dict]:
    """Parsed moves of the body region (ours or reference)."""
    blocks = extract_blocks(gcode)
    body = blocks["body"] if blocks.get("body") else []
    moves = []
    for raw in body:
        line = _strip_comments(raw)
        if not line:
            continue
        cmd = line.split()[0] if line.split() else ""
        if not re.match(r"^G[01](?!\d)", cmd):
            continue
        x = re.search(r"X(-?[\d.]+)", line)
        y = re.search(r"Y(-?[\d.]+)", line)
        z = re.search(r"Z(-?[\d.]+)", line)
        e = re.search(r"E(-?[\d.]+)", line)
        moves.append({
            "cmd": cmd,
            "x": float(x.group(1)) if x else None,
            "y": float(y.group(1)) if y else None,
            "z": float(z.group(1)) if z else None,
            "e": float(e.group(1)) if e else None,
        })
    return moves


def ours_body_moves(gcode: str) -> list[dict]:
    """Alias for the body moves of an assembled job (ours or reference)."""
    return body_moves(gcode)


def _near_edge(x: float | None, y: float | None, bed: float = 256.0, band: float = 30.0) -> bool:
    """Heuristic: is this point near a bed edge (prime/purge line territory)?"""
    if x is None or y is None:
        return False
    return min(x, y, bed - x, bed - y) < band


def _fmt_xy(move: dict) -> str:
    if move.get("x") is None or move.get("y") is None:
        return "(unknown)"
    return f"({move['x']:.2f}, {move['y']:.2f})"


def _fmt_move(m: dict) -> str:
    params = []
    if m["x"] is not None: params.append(f"X{m['x']:.2f}")
    if m["y"] is not None: params.append(f"Y{m['y']:.2f}")
    if m["z"] is not None: params.append(f"Z{m['z']:.2f}")
    if m["e"] is not None: params.append(f"E{m['e']:.4f}")
    return f"{m['cmd']} {' '.join(params)}"


# -- CLI plumbing ------------------------------------------------------------------------

def load_ours(args) -> str | None:
    if args.our_gcode:
        return Path(args.our_gcode).read_text(encoding="utf-8")
    raw = json.loads(Path(args.project).read_text(encoding="utf-8"))
    project = Project.model_validate(raw)
    gcode, diag = job_builder.build_p2s_job(project)
    if gcode is None:
        print("error: job builder rejected the project:", file=sys.stderr)
        for e in diag.get("errors", []):
            print(f"  {e}", file=sys.stderr)
        return None
    return gcode


def main() -> int:
    parser = argparse.ArgumentParser(description="Diff our assembled P2S job against a Bambu Studio reference export.")
    parser.add_argument("--reference", type=Path, required=True, help="Bambu Studio reference .gcode (Phase P1.3)")
    src = parser.add_mutually_exclusive_group(required=True)
    src.add_argument("--project", type=Path, help="Mesh Studio project JSON to assemble")
    src.add_argument("--our-gcode", type=Path, help="Already-assembled Mesh Studio P2S .gcode")
    args = parser.parse_args()

    if not args.reference.exists():
        print(f"error: reference file not found: {args.reference}", file=sys.stderr)
        print("hint: this file is created in Phase P1.3 (slice one simple object in Bambu Studio", file=sys.stderr)
        print("      and save the result). The diff tool needs it to run.", file=sys.stderr)
        return 2

    ours = load_ours(args)
    if ours is None:
        return 2
    reference = args.reference.read_text(encoding="utf-8")

    our_blocks = extract_blocks(ours)
    ref_blocks = extract_blocks(reference)

    if not ref_blocks["ok"]:
        print(f"error: reference file {args.reference} does not contain the official start/end markers", file=sys.stderr)
        return 2

    print("=" * 72)
    print("P2S reference diff — start block")
    print("=" * 72)
    start_cmp = compare_blocks(our_blocks["start"], ref_blocks["start"], "start")
    print(f"  line counts: ours {start_cmp['lineCount']['ours']}  reference {start_cmp['lineCount']['reference']}")
    if start_cmp["lineDiff"]:
        print("  line-by-line diff (reference -> ours):")
        for line in start_cmp["lineDiff"]:
            print(f"    {line}")
    if not start_cmp["normalized"]["onlyInOurs"] and not start_cmp["normalized"]["onlyInReference"]:
        print("  normalized diff: clean (no command/parameter differences)")
    else:
        print("  normalized diff (commands/parameters, coordinates ignored):")
        for cmd, params in start_cmp["normalized"]["onlyInReference"]:
            print(f"    only in reference: {cmd} {_fmt_params(params)}")
        for cmd, params in start_cmp["normalized"]["onlyInOurs"]:
            print(f"    only in ours:      {cmd} {_fmt_params(params)}")

    print()
    print("=" * 72)
    print("P2S reference diff — end block")
    print("=" * 72)
    end_cmp = compare_blocks(our_blocks["end"], ref_blocks["end"], "end")
    print(f"  line counts: ours {end_cmp['lineCount']['ours']}  reference {end_cmp['lineCount']['reference']}")
    if end_cmp["lineDiff"]:
        print("  line-by-line diff (reference -> ours):")
        for line in end_cmp["lineDiff"]:
            print(f"    {line}")
    if not end_cmp["normalized"]["onlyInOurs"] and not end_cmp["normalized"]["onlyInReference"]:
        print("  normalized diff: clean (no command/parameter differences)")
    else:
        print("  normalized diff (commands/parameters, coordinates ignored):")
        for cmd, params in end_cmp["normalized"]["onlyInReference"]:
            print(f"    only in reference: {cmd} {_fmt_params(params)}")
        for cmd, params in end_cmp["normalized"]["onlyInOurs"]:
            print(f"    only in ours:      {cmd} {_fmt_params(params)}")

    print()
    print("=" * 72)
    print("P2S reference diff — body deltas (expected until Phase P2)")
    print("=" * 72)
    our_body = body_summary(ours)
    ref_body = body_summary(reference)
    print(f"  ours:     {our_body['moveCount']} moves ({our_body['approachCount']} approach G0, "
          f"{our_body['extrudingCount']} extruding)")
    print(f"  reference: {ref_body['moveCount']} moves ({ref_body['approachCount']} approach G0, "
          f"{ref_body['extrudingCount']} extruding)")

    print()
    print("  first 5 body moves — ours:")
    for m in ours_body_moves(ours)[:5]:
        print(f"    {_fmt_move(m)}")
    print("  first 5 body moves — reference:")
    for m in ours_body_moves(reference)[:5]:
        print(f"    {_fmt_move(m)}")

    if our_body["firstExtrudingMove"] and ref_body["firstExtrudingMove"]:
        o, r = our_body["firstExtrudingMove"], ref_body["firstExtrudingMove"]
        print()
        print(f"  first extruding move — ours: ({o['x']:.2f}, {o['y']:.2f}, Z {o['z']:.2f})  "
              f"reference: ({r['x']:.2f}, {r['y']:.2f}, Z {r['z']:.2f})")
        ref_edge = _near_edge(r["x"], r["y"])
        our_edge = _near_edge(o["x"], o["y"])
        if ref_edge and not our_edge:
            print(f"  purge/prime: reference body starts with bed-edge extrusion (prime/purge sequence, heuristic); "
                  f"ours starts extruding at the design start — expected until Phase P2 adds the purge block.")
        elif our_edge and not ref_edge:
            print(f"  purge/prime: ours starts with bed-edge extrusion; the reference starts "
                  f"elsewhere — check placement.")
        else:
            print(f"  purge/prime: both bodies start extruding near the same region — inspect the first moves above.")
        print(f"  placement: ours centres the design on the bed ({_fmt_xy(o)}); the reference places "
              f"its object at the slicer's default ({_fmt_xy(r)}) — expected until Phase P2 makes placement configurable.")

    clean = start_cmp["normalized"]["onlyInOurs"] == [] and start_cmp["normalized"]["onlyInReference"] == []         and end_cmp["normalized"]["onlyInOurs"] == [] and end_cmp["normalized"]["onlyInReference"] == []
    print()
    print("=" * 72)
    print("VERDICT:", "CLEAN template match (start/end blocks identical after normalization)" if clean else "TEMPLATE MISMATCH — see normalized diffs above")
    print("=" * 72)
    return 0 if clean else 1


def _fmt_params(params: tuple) -> str:
    return " ".join(f"{k}{v}" for k, v in params)


if __name__ == "__main__":
    raise SystemExit(main())
