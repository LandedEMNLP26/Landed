#!/usr/bin/env python3
"""Generate informal marketplace-style eval variants via Claude (Part D).

Reads ``tests/fixtures/eval_products_50.json`` and ``data/indian_trade_language.json``,
writes ``tests/fixtures/eval_products_informal.json`` (150 rows: 3 variants × 50).

Requires: ``ANTHROPIC_API_KEY`` and network. Model: claude-sonnet-4-20250514.
"""

from __future__ import annotations

import json
import os
import re
import time
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / ".env")
FIXTURE_IN = ROOT / "tests" / "fixtures" / "eval_products_50.json"
VOCAB = ROOT / "data" / "indian_trade_language.json"
OUT = ROOT / "tests" / "fixtures" / "eval_products_informal.json"
MODEL = "claude-sonnet-4-20250514"


def main() -> int:
    key = (os.environ.get("ANTHROPIC_API_KEY") or "").strip()
    if not key:
        print("ANTHROPIC_API_KEY is not set; cannot generate informal variants.", flush=True)
        return 1

    from anthropic import Anthropic

    products: list[dict[str, object]] = json.loads(FIXTURE_IN.read_text(encoding="utf-8"))
    vocab_text = "(missing indian_trade_language.json)"
    if VOCAB.is_file():
        vobj = json.loads(VOCAB.read_text(encoding="utf-8"))
        slim = {
            "term_mapping": (vobj.get("term_mapping") or [])[:80],
            "product_pattern_mapping": vobj.get("product_pattern_mapping") or {},
            "disambiguation_rules": vobj.get("disambiguation_rules") or [],
        }
        vocab_text = json.dumps(slim, ensure_ascii=False, indent=2)

    client = Anthropic(api_key=key)
    out_rows: list[dict[str, object]] = []

    for p in products:
        pid = p.get("id")
        sys_h = (
            "You rewrite Indian export product listings into informal, colloquial marketplace Hindi-English "
            "('Hinglish') and Indian e-commerce phrasing. Use terms from the provided vocabulary JSON when they fit. "
            "Output ONLY valid JSON, no markdown."
        )
        user_h = f"""Vocabulary JSON (style guide):\n{vocab_text}\n\n---\nProduct to vary (JSON):\n{json.dumps(p, ensure_ascii=False)}\n\nReturn JSON object with key \"variants\": an array of exactly 3 objects. Each variant has keys: \"title\", \"description\", \"material\" (strings). Mirror realistic Indian marketplace typos, transliterations (e.g. nariyal tel, kesar, attar), and wholesale/export phrasing. Keep the same physical product. Do not mention HS codes."""

        raw = client.messages.create(
            model=MODEL,
            max_tokens=2048,
            temperature=0.35,
            system=sys_h,
            messages=[{"role": "user", "content": user_h}],
        )
        block = raw.content[0]
        text = block.text if hasattr(block, "text") else str(block)
        m = re.search(r"\{[\s\S]*\}", text)
        if not m:
            print(f"Failed to parse JSON for product id={pid}", flush=True)
            return 1
        parsed = json.loads(m.group(0))
        vars_ = parsed.get("variants") or []
        if len(vars_) != 3:
            print(f"Expected 3 variants for id={pid}, got {len(vars_)}", flush=True)
            return 1
        for i, v in enumerate(vars_):
            row = {
                "id": f"{pid}-v{i}",
                "parent_id": pid,
                "variant_index": i,
                "title": v.get("title", ""),
                "description": v.get("description", ""),
                "material": v.get("material", p.get("material", "")),
                "weight": p.get("weight"),
                "price": p.get("price"),
                "country": p.get("country"),
                "expected_hs4": p.get("expected_hs4"),
                "difficulty": p.get("difficulty"),
                "notes": f"informal_variant_{i};{p.get('notes', '')}",
            }
            out_rows.append(row)
        time.sleep(0.4)

    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(out_rows, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"Wrote {len(out_rows)} rows to {OUT}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
