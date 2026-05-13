#!/usr/bin/env python3
"""Evaluate Landed HS classification vs official CBIC / GST advance ruling labels.

Limitations (EMNLP / human-validated framing):
- CBIC (and allied AAR) rulings used here are adjudicated by trained government
  officials — useful as an India-specific human-validated tariff benchmark.
- **Corpus overlap:** these rulings (or paraphrases) may appear in Landed's
  ChromaDB retrieval corpus — **metrics can be inflated** vs cold deployment.
  Treat as ceiling / development signal unless you purge or held-out rulings.
- **Acc-4 only:** gold labels are 4-digit headings (``hs_code_ruled``); rulings do
  not provide reliable 6-digit subheadings for Acc-6.
- **Fixed request proxies:** destination AE, price ₹5000, weight 500g are placeholders;
  HS classification logic is largely destination-independent for this exercise.

CLI:
  python scripts/eval_cbic_rulings.py [--limit N] [--output PATH] [--base-url URL]
Requires: ``ANTHROPIC_API_KEY`` for title extraction; Landed API running for scoring.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import httpx

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_RULINGS = ROOT / "data" / "cbic_rulings_real" / "all_rulings.json"
DEFAULT_OUTPUT = ROOT / "scripts" / "cbic_eval_results.json"
DEFAULT_BASE = "http://localhost:8000"
TITLE_MODEL = "claude-haiku-4-5-20251001"


def hs_digits(code: str | None) -> str:
    if not code:
        return ""
    return "".join(c for c in str(code) if c.isdigit())


def hs4(code: str | None) -> str:
    d = hs_digits(code)
    return d[:4] if len(d) >= 4 else d


def hs2(code: str | None) -> str:
    d = hs_digits(code)
    return d[:2] if len(d) >= 2 else d


def extract_product_title(product_description: str, *, anthropic_client: Any) -> tuple[str, str | None]:
    """Return (title, error)."""
    snippet = (product_description or "")[:1000]
    prompt = (
        "Extract only the product name being classified "
        "(1 sentence, plain English, no legal language): "
        f"{snippet}"
    )
    try:
        msg = anthropic_client.messages.create(
            model=TITLE_MODEL,
            max_tokens=200,
            messages=[{"role": "user", "content": prompt}],
        )
        block = msg.content[0]
        text = getattr(block, "text", None) or str(block)
        title = " ".join(text.strip().split())
        if len(title) > 500:
            title = title[:497] + "..."
        return title, None
    except Exception as exc:  # noqa: BLE001 — surface to JSON
        return "", f"{type(exc).__name__}: {exc}"


def call_landed(
    base_url: str,
    *,
    title: str,
    client: httpx.Client,
) -> tuple[str | None, str | None]:
    """Return (hs_code string or None, error)."""
    try:
        resp = client.post(
            f"{base_url.rstrip('/')}/api/v1/landed-cost",
            json={
                "product_title": title,
                "price_inr": 5000.0,
                "weight_grams": 500,
                "destination_country": "AE",
            },
            timeout=120.0,
        )
        resp.raise_for_status()
        data = resp.json()
        err = data.get("error")
        raw = data.get("hs_code")
        if err and not raw:
            return None, str(err)
        return (str(raw) if raw else None), None if not err else str(err)
    except Exception as exc:  # noqa: BLE001
        return None, f"{type(exc).__name__}: {exc}"


def main() -> int:
    parser = argparse.ArgumentParser(description="CBIC rulings vs Landed (Acc-4 / Acc-2).")
    parser.add_argument("--limit", type=int, default=None, help="Max rulings to evaluate.")
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT, help="JSON results path.")
    parser.add_argument("--base-url", type=str, default=DEFAULT_BASE, help="Landed API base URL.")
    parser.add_argument(
        "--rulings",
        type=Path,
        default=DEFAULT_RULINGS,
        help="Path to all_rulings.json",
    )
    parser.add_argument(
        "--delay",
        type=float,
        default=0.25,
        help="Seconds between Haiku extraction calls (light rate-limit hygiene).",
    )
    args = parser.parse_args()

    key = os.environ.get("ANTHROPIC_API_KEY", "").strip()
    if not key:
        print("eval_cbic_rulings: missing ANTHROPIC_API_KEY in environment", file=sys.stderr)
        return 1

    path = Path(args.rulings)
    if not path.is_file():
        print(f"eval_cbic_rulings: rulings file not found: {path}", file=sys.stderr)
        return 1

    try:
        from anthropic import Anthropic
    except ImportError:
        print("eval_cbic_rulings: install anthropic (`pip install anthropic`)", file=sys.stderr)
        return 1

    ac = Anthropic(api_key=key)
    rulings: list[dict[str, Any]] = json.loads(path.read_text(encoding="utf-8"))
    if args.limit is not None:
        rulings = rulings[: max(0, args.limit)]

    rows: list[dict[str, Any]] = []
    correct4 = correct2 = 0
    landed_client = httpx.Client(timeout=120.0)

    for i, r in enumerate(rulings, 1):
        rid = r.get("ruling_id") or f"idx_{i}"
        desc = r.get("product_description") or ""
        gold_raw = str(r.get("hs_code_ruled") or "")
        gold4 = hs4(gold_raw)
        gold2 = hs2(gold_raw)
        cat = r.get("product_category")

        title, tex_err = extract_product_title(desc, anthropic_client=ac)
        if args.delay > 0:
            time.sleep(args.delay)

        pred_raw: str | None = None
        land_err: str | None = None
        if title and not tex_err:
            pred_raw, land_err = call_landed(args.base_url, title=title, client=landed_client)
        else:
            land_err = land_err or tex_err or "missing title"

        pred4 = hs4(pred_raw) if pred_raw else ""
        pred2 = hs2(pred_raw) if pred_raw else ""
        m4 = bool(gold4 and pred4 and gold4 == pred4)
        m2 = bool(gold2 and pred2 and gold2 == pred2)
        if m4:
            correct4 += 1
            correct2 += 1  # implies chapter match when 4-digit matches
        elif m2:
            correct2 += 1

        rows.append({
            "ruling_id": rid,
            "product_category": cat,
            "hs_code_ruled_gold": gold_raw,
            "gold_hs4": gold4,
            "gold_hs2": gold2,
            "extracted_title": title if title else None,
            "title_extraction_error": tex_err,
            "predicted_hs_code": pred_raw,
            "pred_hs4": pred4 or None,
            "pred_hs2": pred2 or None,
            "match_acc4": m4,
            "match_acc2": m2,
            "landed_api_error": land_err,
        })
        status = "ok" if m4 else ("ch2" if m2 else "miss")
        print(f"  [{i:>2}/{len(rulings)}] {rid[:40]:<40} {status:<5} gold={gold4} pred={pred4 or '?'} — {title[:55]}")

    landed_client.close()

    n = len(rows)
    acc4 = correct4 / n if n else 0.0
    acc2 = correct2 / n if n else 0.0

    out_doc = {
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "rulings_path": str(path.resolve()),
        "base_url": args.base_url.rstrip("/"),
        "title_model": TITLE_MODEL,
        "n_items": n,
        "summary": {
            "correct_acc4": correct4,
            "correct_acc2": correct2,
            "acc4_pct": round(100.0 * acc4, 2),
            "acc2_pct": round(100.0 * acc2, 2),
        },
        "notes": [
            "CBIC rulings may be present in retrieval corpus — possible overlap inflation.",
            "Gold labels are 4-digit heading only.",
            "Fixed AE / ₹5000 / 500g — classification is treated as destination-independent.",
        ],
        "results": rows,
    }

    out_path = Path(args.output)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(out_doc, indent=2), encoding="utf-8")

    print()
    print(f"CBIC held-out proxy eval — wrote {out_path}")
    print(f"  Items:       {n}")
    print(f"  Acc-4:       {correct4}/{n} = {acc4 * 100:.2f}%")
    print(f"  Acc-2:       {correct2}/{n} = {acc2 * 100:.2f}%")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
