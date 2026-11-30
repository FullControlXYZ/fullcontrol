"""Golden vector test: the Python expression engine must reproduce the
expression_shape fixture committed under tests/fixtures/golden/ exactly
(tolerance 1e-9).

The same fixture is consumed by the TypeScript mirror (web/src/lib/geometry,
node --test, tolerance 1e-6). Regenerate with bin/generate_golden_vectors.py
after any expression-engine change — never edit the fixture by hand.
"""

import json
from pathlib import Path

import pytest

from app.geometry.expr import Expr

FIXTURE_DIR = Path(__file__).resolve().parents[1] / "fixtures" / "golden"

EXPRESSION_FIXTURES = sorted(
    p for p in FIXTURE_DIR.glob("*.json")
    if p.stem != "MANIFEST" and json.loads(p.read_text()).get("kind") == "expression"
)

ALL_SAMPLES = []
for path in EXPRESSION_FIXTURES:
    fixture = json.loads(path.read_text())
    for sample in fixture["samples"]:
        ALL_SAMPLES.append((fixture["id"], sample))


@pytest.mark.parametrize(
    "fixture_id,sample",
    ALL_SAMPLES,
    ids=lambda v: f"{v[0]}:{v[1]['source'][:40]}" if isinstance(v, tuple) else str(v),
)
def test_expression_golden_sample(fixture_id, sample):
    expr = Expr(sample["source"])
    actual = expr.eval({"theta": sample["theta"], "u": sample["u"], "t": sample["t"], "z": sample["z"]})
    assert actual == pytest.approx(sample["expected"], abs=1e-9)
