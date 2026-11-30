#!/usr/bin/env python3
"""Generate golden vector fixtures for the morph-mesh geometry core.

Fixtures pin the exact output of the pure Python geometry core
(services/api/app/geometry) so the TypeScript mirror in
web/src/lib/geometry can be proven equivalent (node --test) and the Python
core can be pinned across changes (pytest). Run after changing the geometry
core:

    .venv/bin/python bin/generate_golden_vectors.py

Fixtures are written to tests/fixtures/golden/<name>.json and should be
committed alongside the core change. Regenerate and commit both, never edit
fixtures by hand.

Each fixture holds: an id, a human description, the input design (a plain
dict — the same shape the pipeline consumes, no pydantic), the expected point
array [x, y, z], and the point count. Floats are serialized with repr() to
preserve full precision; consumers compare with a tolerance of 1e-6 mm.
"""

from __future__ import annotations

import json
import math
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "services" / "api"))

from app.geometry.pipeline import generate_points  # noqa: E402

FIXTURE_DIR = REPO_ROOT / "tests" / "fixtures" / "golden"


def _circle_to_star():
    return {
        "id": "circle_to_star",
        "description": "Circle (superformula m=4) morphs to a five-lobed star (m=5) with continuous twist",
        "resolution": "full",
        "design": {
            "heightMm": 12.0,
            "profile": [
                {"heightFraction": 0.0, "radiusMm": 8.0},
                {"heightFraction": 1.0, "radiusMm": 8.0},
            ],
            "risePerTurnMm": 1.0,
            "startAngleDeg": 0.0,
            "segmentsPerTurn": 48,
            "keyframes": [
                {"heightFraction": 0.0, "rotationDeg": 0.0, "easing": "smoothstep",
                 "shape": {"kind": "superformula", "m": 4, "a": 1, "b": 1, "n1": 2, "n2": 2, "n3": 2}},
                {"heightFraction": 1.0, "rotationDeg": 30.0, "easing": "smoothstep",
                 "shape": {"kind": "superformula", "m": 5, "a": 1, "b": 1, "n1": 1, "n2": 1, "n3": 1}},
            ],
            "twistPerTurnDeg": 6.0,
            "radialWobble": None,
            "zWobble": None,
        },
    }


def _polygon_to_blob_twist():
    return {
        "id": "polygon_to_blob_twist",
        "description": "Rounded polygon morphs to a fourier blob with continuous twist",
        "resolution": "full",
        "design": {
            "heightMm": 10.0,
            "profile": [
                {"heightFraction": 0.0, "radiusMm": 7.0},
                {"heightFraction": 1.0, "radiusMm": 7.0},
            ],
            "risePerTurnMm": 1.0,
            "startAngleDeg": 10.0,
            "segmentsPerTurn": 40,
            "keyframes": [
                {"heightFraction": 0.0, "rotationDeg": 0.0, "easing": "ease_in",
                 "shape": {"kind": "polygon", "sides": 7, "cornerRadiusMm": 0.12}},
                {"heightFraction": 1.0, "rotationDeg": 0.0, "easing": "ease_in",
                 "shape": {"kind": "fourier", "baseRadiusMm": 1.0,
                           "harmonics": [{"k": 3, "amplitudeMm": 0.18, "phaseDeg": 20.0}]}},
            ],
            "twistPerTurnDeg": 10.0,
            "radialWobble": None,
            "zWobble": None,
        },
    }


def _wobble_vase():
    return {
        "id": "wobble_vase",
        "description": "Circle with radial wobble and per-turn phase drift",
        "resolution": "full",
        "design": {
            "heightMm": 12.0,
            "profile": [
                {"heightFraction": 0.0, "radiusMm": 6.0},
                {"heightFraction": 1.0, "radiusMm": 6.0},
            ],
            "risePerTurnMm": 1.0,
            "startAngleDeg": 0.0,
            "segmentsPerTurn": 48,
            "keyframes": [
                {"heightFraction": 0.0, "rotationDeg": 0.0, "easing": "linear",
                 "shape": {"kind": "superformula", "m": 4, "a": 1, "b": 1, "n1": 2, "n2": 2, "n3": 2}},
                {"heightFraction": 1.0, "rotationDeg": 0.0, "easing": "linear",
                 "shape": {"kind": "superformula", "m": 4, "a": 1, "b": 1, "n1": 2, "n2": 2, "n3": 2}},
            ],
            "twistPerTurnDeg": 4.0,
            "radialWobble": {"amplitudeMm": 0.8, "lobes": 6, "phaseDeg": 15.0, "perTurnPhaseDeg": 12.0},
            "zWobble": None,
        },
    }


def _z_wobble():
    return {
        "id": "z_wobble",
        "description": "Z wobble: z oscillates within the turn (non-monotonic z, amber-warned)",
        "resolution": "full",
        "design": {
            "heightMm": 6.0,
            "profile": [
                {"heightFraction": 0.0, "radiusMm": 6.0},
                {"heightFraction": 1.0, "radiusMm": 6.0},
            ],
            "risePerTurnMm": 0.75,
            "startAngleDeg": 0.0,
            "segmentsPerTurn": 32,
            "keyframes": [
                {"heightFraction": 0.0, "rotationDeg": 0.0, "easing": "linear",
                 "shape": {"kind": "superformula", "m": 4, "a": 1, "b": 1, "n1": 2, "n2": 2, "n3": 2}},
                {"heightFraction": 1.0, "rotationDeg": 0.0, "easing": "linear",
                 "shape": {"kind": "superformula", "m": 4, "a": 1, "b": 1, "n1": 2, "n2": 2, "n3": 2}},
            ],
            "twistPerTurnDeg": 0.0,
            "radialWobble": None,
            "zWobble": {"amplitudeMm": 0.2, "lobes": 2, "phaseDeg": 0.0, "perTurnPhaseDeg": 0.0},
        },
    }


FIXTURES = [
    _circle_to_star(),
    _polygon_to_blob_twist(),
    _wobble_vase(),
    _z_wobble(),
]


def _serialize_float(value: float):
    # repr() round-trips IEEE-754 doubles exactly; integers stay ints.
    if value == int(value):
        return int(value)
    return value


def main() -> int:
    FIXTURE_DIR.mkdir(parents=True, exist_ok=True)
    for fixture in FIXTURES:
        points = generate_points(fixture["design"], resolution=fixture["resolution"])
        payload = {
            "id": fixture["id"],
            "description": fixture["description"],
            "resolution": fixture["resolution"],
            "design": fixture["design"],
            "pointCount": len(points),
            "points": [[_serialize_float(x), _serialize_float(y), _serialize_float(z)] for x, y, z in points],
        }
        out = FIXTURE_DIR / f"{fixture['id']}.json"
        out.write_text(json.dumps(payload, indent=1) + "\n")
        print(f"wrote {out.relative_to(REPO_ROOT)} ({len(points)} points)")

    manifest = {
        "fixtures": [
            {"id": f["id"], "description": f["description"], "resolution": f["resolution"]}
            for f in FIXTURES
        ]
    }
    (FIXTURE_DIR / "MANIFEST.json").write_text(json.dumps(manifest, indent=1) + "\n")
    print(f"wrote {(FIXTURE_DIR / 'MANIFEST.json').relative_to(REPO_ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
