"""Indian export HS catalog used for large eval generation (no LLM / API)."""

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CATALOG = ROOT / "data" / "indian_export_hs_codes.json"


def test_indian_export_catalog_exists_and_scale():
    doc = json.loads(CATALOG.read_text(encoding="utf-8"))
    meta = doc.get("metadata") or {}
    assert meta.get("heading_count", 0) >= 200
    sections = doc.get("sections") or []
    assert len(sections) >= 5
    total = sum(len(s.get("headings") or []) for s in sections)
    assert total == meta.get("heading_count")
    for sec in sections:
        for h in sec.get("headings") or []:
            hs4 = "".join(c for c in str(h.get("hs4", "")) if c.isdigit())
            assert len(hs4) == 4, h
            assert str(h.get("description", "")).strip()
