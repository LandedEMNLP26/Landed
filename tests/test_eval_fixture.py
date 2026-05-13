"""Eval fixture integrity (no live API)."""

import json
from pathlib import Path

FIXTURE = Path(__file__).resolve().parent / "fixtures" / "eval_products_50.json"


def test_eval_products_fixture_has_50_rows():
    data = json.loads(FIXTURE.read_text(encoding="utf-8"))
    assert len(data) == 50


def test_eval_products_required_keys():
    data = json.loads(FIXTURE.read_text(encoding="utf-8"))
    for row in data:
        assert "id" in row
        assert "title" in row
        assert "expected_hs4" in row
        assert "difficulty" in row
        d = str(row["difficulty"]).lower()
        assert d in ("easy", "medium", "hard")
