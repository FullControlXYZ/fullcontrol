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

FIXTURE_PATH = Path(__file__).resolve().parents[1] / "fixtures" / "golden" / "expression_shape.json"
FIXTURE = json.loads(FIXTURE_PATH.read_text())


@pytest.mark.parametrize("sample", FIXTURE["samples"], ids=lambda s: f"{s['source'][:40]}")
def test_expression_golden_sample(sample):
    expr = Expr(sample["source"])
    actual = expr.eval({"theta": sample["theta"], "u": sample["u"], "t": sample["t"], "z": sample["z"]})
    assert actual == pytest.approx(sample["expected"], abs=1e-9)
