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
from app.geometry.expr import Expr  # noqa: E402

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


HEIGHT_MODULATION_SAMPLE_EXPRESSIONS = [
    "0.4*sin(4*theta)*sin(pi*u)",
    "0.3*sin(theta + tau*t)",
    "1.5*u*(u-1)",
    "0.2*sin(2*pi*u)*u",
    "0.5*(u-0.5)",
]

EXPRESSION_SAMPLE_EXPRESSIONS = [
    "2 + 0.5*sin(3*theta)",
    "8 + 3*sin(3*theta) + 1.5*cos(7*theta)",
    "u * 0.5 * sin(pi * u)",
    "0.3*sin(theta + tau*t)",
    "1.5*u*(u-1)",
    "clamp(2 + 1.5*sin(3*theta), 0.5, 3.5)",
    "hypot(2, 3*sin(theta))",
    "min(max(0.2, sin(theta)*0.4 + 1.0), 1.4)",
    "mod(theta, pi)",
]


def _expression_shape():
    """Expression engine golden vector: several expressions over a theta/u/z grid.

    Each sample is (source, theta, u, t, z, expected) — the same grid is
    replayed by the TypeScript mirror (web/src/lib/geometry/expr.test.ts,
    tolerance 1e-6) and by pytest (tests/geometry/test_expr_golden.py,
    tolerance 1e-9).
    """
    samples = []
    for source in EXPRESSION_SAMPLE_EXPRESSIONS:
        expr = Expr(source)
        for theta_i in range(24):
            theta = 2.0 * math.pi * theta_i / 24
            for u_i, u in enumerate((0.0, 0.5, 1.0)):
                for z_i, z in enumerate((0.0, 12.0)):
                    t = 2.0 * u  # turn coordinate, so theta+t vary together
                    env = {"theta": theta, "u": u, "t": t, "z": z}
                    samples.append({
                        "source": source,
                        "theta": theta,
                        "u": u,
                        "t": t,
                        "z": z,
                        "expected": expr.eval(env),
                    })
    return {
        "id": "expression_shape",
        "description": "Expression engine: several expressions sampled over a theta/u/t/z grid",
        "kind": "expression",
        "samples": samples,
    }


def _expression_vase():
    return {
        "id": "expression_vase",
        "description": "Expression shape (safe typed math, no eval) morphs to a scalloped star with continuous twist",
        "resolution": "full",
        "design": {
            "heightMm": 12.0,
            "profile": [
                {"heightFraction": 0.0, "radiusMm": 8.0},
                {"heightFraction": 1.0, "radiusMm": 8.0},
            ],
            "risePerTurnMm": 1.5,
            "startAngleDeg": 0.0,
            "segmentsPerTurn": 48,
            "keyframes": [
                {"heightFraction": 0.0, "rotationDeg": 0.0, "easing": "smoothstep",
                 "shape": {"kind": "expression", "expression": "2 + 0.6*sin(3*theta)"}},
                {"heightFraction": 1.0, "rotationDeg": 0.0, "easing": "smoothstep",
                 "shape": {"kind": "expression", "expression": "2 + 1.1*sin(5*theta) + 0.35*cos(7*theta)"}},
            ],
            "twistPerTurnDeg": 8.0,
            "radialWobble": None,
            "zWobble": None,
        },
    }


def _height_modulation():
    """Height-modulation golden vector: several dz expressions sampled over a
    theta/u/t/z grid (same format as expression_shape.json)."""
    samples = []
    for source in HEIGHT_MODULATION_SAMPLE_EXPRESSIONS:
        expr = Expr(source)
        for theta_i in range(24):
            theta = 2.0 * math.pi * theta_i / 24
            for u_i, u in enumerate((0.0, 0.25, 0.5, 0.75, 1.0)):
                for z_i, z in enumerate((0.0, 6.0, 12.0)):
                    t = 2.0 * u
                    env = {"theta": theta, "u": u, "t": t, "z": z}
                    samples.append({
                        "source": source,
                        "theta": theta,
                        "u": u,
                        "t": t,
                        "z": z,
                        "expected": expr.eval(env),
                    })
    return {
        "id": "height_modulation",
        "description": "Height modulation: dz expressions sampled over a theta/u/t/z grid",
        "kind": "expression",
        "samples": samples,
    }


def _height_modulation_vase():
    return {
        "id": "height_modulation_vase",
        "description": "Height modulation (expression-based dz) added to the base z, with a bell-envelope radial wobble",
        "resolution": "full",
        "design": {
            "heightMm": 12.0,
            "profile": [
                {"heightFraction": 0.0, "radiusMm": 8.0},
                {"heightFraction": 1.0, "radiusMm": 8.0},
            ],
            "risePerTurnMm": 1.5,
            "startAngleDeg": 0.0,
            "segmentsPerTurn": 48,
            "keyframes": [
                {"heightFraction": 0.0, "rotationDeg": 0.0, "easing": "linear",
                 "shape": {"kind": "superformula", "m": 4, "a": 1, "b": 1, "n1": 2, "n2": 2, "n3": 2}},
                {"heightFraction": 1.0, "rotationDeg": 0.0, "easing": "linear",
                 "shape": {"kind": "superformula", "m": 4, "a": 1, "b": 1, "n1": 2, "n2": 2, "n3": 2}},
            ],
            "twistPerTurnDeg": 4.0,
            "radialWobble": {"amplitudeMm": 1.5, "lobes": 4, "phaseDeg": 15.0, "perTurnPhaseDeg": 10.0, "envelope": "bell"},
            "zWobble": None,
            "heightModulation": {"expression": "0.4*sin(4*theta)*sin(pi*u)"},
        },
    }


def _theta_warp_vase():
    return {
        "id": "theta_warp_vase",
        "description": "Theta warp (angle distortion) shearing the nozzle around the section",
        "resolution": "full",
        "design": {
            "heightMm": 12.0,
            "profile": [
                {"heightFraction": 0.0, "radiusMm": 8.0},
                {"heightFraction": 1.0, "radiusMm": 8.0},
            ],
            "risePerTurnMm": 1.5,
            "startAngleDeg": 0.0,
            "segmentsPerTurn": 48,
            "keyframes": [
                {"heightFraction": 0.0, "rotationDeg": 0.0, "easing": "linear",
                 "shape": {"kind": "superformula", "m": 4, "a": 1, "b": 1, "n1": 2, "n2": 2, "n3": 2}},
                {"heightFraction": 1.0, "rotationDeg": 0.0, "easing": "linear",
                 "shape": {"kind": "superformula", "m": 4, "a": 1, "b": 1, "n1": 2, "n2": 2, "n3": 2}},
            ],
            "twistPerTurnDeg": 8.0,
            "radialWobble": None,
            "zWobble": None,
            "heightModulation": None,
            "thetaWarp": {"expression": "0.5*sin(3*theta)"},
        },
    }


def _twist_oscillation_vase():
    return {
        "id": "twist_oscillation_vase",
        "description": "Twist oscillation: rotation oscillates along the height (star shape so the rotation is visible)",
        "resolution": "full",
        "design": {
            "heightMm": 12.0,
            "profile": [
                {"heightFraction": 0.0, "radiusMm": 8.0},
                {"heightFraction": 1.0, "radiusMm": 8.0},
            ],
            "risePerTurnMm": 1.5,
            "startAngleDeg": 0.0,
            "segmentsPerTurn": 48,
            "keyframes": [
                {"heightFraction": 0.0, "rotationDeg": 0.0, "easing": "linear",
                 "shape": {"kind": "superformula", "m": 5, "a": 1, "b": 1, "n1": 1, "n2": 1, "n3": 1}},
                {"heightFraction": 1.0, "rotationDeg": 0.0, "easing": "linear",
                 "shape": {"kind": "superformula", "m": 5, "a": 1, "b": 1, "n1": 1, "n2": 1, "n3": 1}},
            ],
            "twistPerTurnDeg": 4.0,
            "radialWobble": None,
            "zWobble": None,
            "heightModulation": None,
            "thetaWarp": None,
            "twistOscillation": {"amplitudeDeg": 30.0, "cycles": 2.0, "phaseDeg": 15.0},
        },
    }


def _anisotropic_scale_vase():
    return {
        "id": "anisotropic_scale_vase",
        "description": "Anisotropic scale: circle morphs into an ellipse (scaleX 1.5, scaleY 0.6)",
        "resolution": "full",
        "design": {
            "heightMm": 12.0,
            "profile": [
                {"heightFraction": 0.0, "radiusMm": 8.0},
                {"heightFraction": 1.0, "radiusMm": 8.0},
            ],
            "risePerTurnMm": 1.5,
            "startAngleDeg": 0.0,
            "segmentsPerTurn": 48,
            "keyframes": [
                {"heightFraction": 0.0, "rotationDeg": 0.0, "easing": "smoothstep",
                 "shape": {"kind": "superformula", "m": 4, "a": 1, "b": 1, "n1": 2, "n2": 2, "n3": 2},
                 "scaleX": 1.0, "scaleY": 1.0},
                {"heightFraction": 1.0, "rotationDeg": 0.0, "easing": "smoothstep",
                 "shape": {"kind": "superformula", "m": 4, "a": 1, "b": 1, "n1": 2, "n2": 2, "n3": 2},
                 "scaleX": 1.5, "scaleY": 0.6},
            ],
            "twistPerTurnDeg": 4.0,
            "radialWobble": None,
            "zWobble": None,
            "heightModulation": None,
            "thetaWarp": None,
            "twistOscillation": None,
        },
    }


def _noise_wobble_vase():
    return {
        "id": "noise_wobble_vase",
        "description": "Noise-source wobble: seeded fbm displacement (radial + z)",
        "resolution": "full",
        "design": {
            "heightMm": 12.0,
            "profile": [
                {"heightFraction": 0.0, "radiusMm": 8.0},
                {"heightFraction": 1.0, "radiusMm": 8.0},
            ],
            "risePerTurnMm": 1.5,
            "startAngleDeg": 0.0,
            "segmentsPerTurn": 48,
            "keyframes": [
                {"heightFraction": 0.0, "rotationDeg": 0.0, "easing": "smoothstep",
                 "shape": {"kind": "superformula", "m": 4, "a": 1, "b": 1, "n1": 2, "n2": 2, "n3": 2},
                 "scaleX": 1.0, "scaleY": 1.0},
                {"heightFraction": 1.0, "rotationDeg": 0.0, "easing": "smoothstep",
                 "shape": {"kind": "superformula", "m": 4, "a": 1, "b": 1, "n1": 2, "n2": 2, "n3": 2},
                 "scaleX": 1.0, "scaleY": 1.0},
            ],
            "twistPerTurnDeg": 4.0,
            "radialWobble": {"amplitudeMm": 1.5, "lobes": 6.0, "phaseDeg": 0.0, "perTurnPhaseDeg": 0.0, "envelope": "constant", "source": "noise", "scale": 2.0, "octaves": 3, "seed": 7},
            "zWobble": {"amplitudeMm": 0.8, "lobes": 6.0, "phaseDeg": 0.0, "perTurnPhaseDeg": 0.0, "envelope": "constant", "source": "noise", "scale": 1.5, "octaves": 2, "seed": 11},
            "heightModulation": None,
            "thetaWarp": None,
            "twistOscillation": None,
        },
    }


def _blend_mode_vase():
    return {
        "id": "blend_mode_vase",
        "description": "Superellipse blend (k=4): metaball-like bulging between circle and star",
        "resolution": "full",
        "design": {
            "heightMm": 12.0,
            "profile": [
                {"heightFraction": 0.0, "radiusMm": 8.0},
                {"heightFraction": 1.0, "radiusMm": 8.0},
            ],
            "risePerTurnMm": 1.5,
            "startAngleDeg": 0.0,
            "segmentsPerTurn": 48,
            "keyframes": [
                {"heightFraction": 0.0, "rotationDeg": 0.0, "easing": "smoothstep",
                 "shape": {"kind": "superformula", "m": 4, "a": 1, "b": 1, "n1": 2, "n2": 2, "n3": 2},
                 "scaleX": 1.0, "scaleY": 1.0},
                {"heightFraction": 1.0, "rotationDeg": 0.0, "easing": "smoothstep",
                 "shape": {"kind": "superformula", "m": 5, "a": 1, "b": 1, "n1": 1, "n2": 1, "n3": 1},
                 "scaleX": 1.0, "scaleY": 1.0},
            ],
            "twistPerTurnDeg": 4.0,
            "radialWobble": None,
            "zWobble": None,
            "heightModulation": None,
            "thetaWarp": None,
            "twistOscillation": None,
            "blendMode": "superellipse",
            "blendExponent": 4.0,
        },
    }


FIXTURES = [
    _blend_mode_vase(),
    _noise_wobble_vase(),
    _anisotropic_scale_vase(),
    _twist_oscillation_vase(),
    _theta_warp_vase(),
    _circle_to_star(),
    _polygon_to_blob_twist(),
    _wobble_vase(),
    _z_wobble(),
    _expression_vase(),
    _height_modulation_vase(),
]
EXPRESSION_FIXTURES = [
    _expression_shape(),
    _height_modulation(),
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

    for fixture in EXPRESSION_FIXTURES:
        payload = {
            "id": fixture["id"],
            "description": fixture["description"],
            "kind": fixture["kind"],
            "samples": fixture["samples"],
        }
        out = FIXTURE_DIR / f"{fixture['id']}.json"
        out.write_text(json.dumps(payload, indent=1) + "\n")
        print(f"wrote {out.relative_to(REPO_ROOT)} ({len(payload['samples'])} samples)")

    manifest = {
        "fixtures": [
            {"id": f["id"], "description": f["description"], "resolution": f.get("resolution"), "kind": f.get("kind", "pipeline")}
            for f in FIXTURES
        ] + [
            {"id": f["id"], "description": f["description"], "resolution": None, "kind": f["kind"]}
            for f in EXPRESSION_FIXTURES
        ]
    }
    (FIXTURE_DIR / "MANIFEST.json").write_text(json.dumps(manifest, indent=1) + "\n")
    print(f"wrote {(FIXTURE_DIR / 'MANIFEST.json').relative_to(REPO_ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
