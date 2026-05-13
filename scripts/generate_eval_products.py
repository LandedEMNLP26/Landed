#!/usr/bin/env python3
"""Generate synthetic eval fixtures from data/indian_export_hs_codes.json via Groq/Ollama (no keys hardcoded)."""

from __future__ import annotations

import argparse
import json
import random
import sys
import time
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.config import get_settings
from src.utils.llm import build_llm, parse_json_response

DEFAULT_HS = ROOT / "data" / "indian_export_hs_codes.json"
DEFAULT_OUT = ROOT / "tests" / "fixtures" / "eval_products_large.json"

COUNTRY_POOL = ("AE", "US", "GB", "AU", "SA")


def _norm_hs4_heading(h4: str | None) -> str:
    if not h4:
        return ""
    d = "".join(c for c in str(h4) if c.isdigit())
    if len(d) < 4:
        return d.zfill(4) if d else ""
    return d[:4]


def _invoke_with_retry(llm: Any, prompt: str, *, max_retries: int = 6) -> str:
    last: Exception | None = None
    for attempt in range(max_retries):
        try:
            return llm.invoke_text(prompt)
        except Exception as e:
            last = e
            msg = str(e).lower()
            if "429" in msg or "rate limit" in msg or "too many requests" in msg:
                wait = min(2**attempt, 90)
                print(f"  rate limited ({e!s}); sleeping {wait}s…", flush=True)
                time.sleep(wait)
                continue
            raise
    raise RuntimeError(f"LLM failed after retries: {last}")


def _prompt_for_heading(
    hs4: str,
    description: str,
    examples: list[str],
    section_name: str,
    n: int,
) -> str:
    ex = ", ".join(examples[:6]) if examples else "(none)"
    return f"""You are helping build an HS classification evaluation dataset for Indian D2C exports.

Target 4-digit HS heading: {hs4}
Official heading description (approx): {description}
Section context: {section_name}
Indian product cue words: {ex}

Generate exactly {n} distinct, realistic Indian-made products that a small D2C brand might ship internationally.
Each item MUST be classifiable to heading {hs4} (not a subheading string — the expert label is the 4-digit {hs4}).

Return ONLY valid JSON (no markdown fences) with this shape:
{{
  "products": [
    {{
      "title": "short product name",
      "description": "2-4 sentences: use, materials, construction, pack size if relevant",
      "material": "primary materials/composition for customs",
      "weight_grams": <integer 20-15000>,
      "price_inr": <number 100-80000>,
      "destination_country": "one of AE US GB AU SA",
      "difficulty": "easy|medium|hard",
      "notes": "one line: why {hs4} is the right bucket or a common confusion to avoid"
    }}
  ]
}}

Rules:
- JSON only. Double quotes for strings.
- destination_country must be one code from: AE, US, GB, AU, SA (rotate variety across items).
- weight_grams and price_inr must be plausible for the product.
- Do not copy cue words verbatim for every item; vary brands, regions, and pack sizes.
"""


def main() -> None:
    ap = argparse.ArgumentParser(description="Generate eval_products_large.json from HS heading catalog.")
    ap.add_argument("--input", type=Path, default=DEFAULT_HS, help="Path to indian_export_hs_codes.json")
    ap.add_argument("--output", type=Path, default=DEFAULT_OUT, help="Output fixture path")
    ap.add_argument("--per-heading", type=int, default=3, help="Products per HS4 heading")
    ap.add_argument("--seed", type=int, default=42, help="RNG seed for heading shuffle (0 = no shuffle)")
    ap.add_argument("--limit-headings", type=int, default=0, help="If >0, only first N headings after shuffle")
    ap.add_argument(
        "--sleep",
        type=float,
        default=0.5,
        help="Seconds to sleep after each successful LLM call (rate limiting)",
    )
    args = ap.parse_args()

    get_settings()  # loads .env from project root
    llm = build_llm()

    doc = json.loads(Path(args.input).read_text(encoding="utf-8"))
    sections = doc.get("sections") or []
    rows: list[tuple[str, str, str, list[str], str]] = []
    for sec in sections:
        sid = str(sec.get("section_id", ""))
        sname = str(sec.get("name", ""))
        label = f"{sid} — {sname}".strip()
        for h in sec.get("headings") or []:
            h4 = _norm_hs4_heading(str(h.get("hs4", "")).strip())
            if not h4:
                continue
            rows.append(
                (
                    h4,
                    str(h.get("description", "")),
                    str(h.get("chapter", "")),
                    list(h.get("indian_examples") or []),
                    label,
                )
            )

    if args.seed:
        rng = random.Random(args.seed)
        rng.shuffle(rows)
    if args.limit_headings and args.limit_headings > 0:
        rows = rows[: args.limit_headings]

    out_list: list[dict[str, Any]] = []
    next_id = 1
    total = len(rows)
    print(f"Generating {args.per_heading} products × {total} headings via LLM…", flush=True)

    for i, (hs4, desc, _ch, examples, section_label) in enumerate(rows, start=1):
        prompt = _prompt_for_heading(hs4, desc, examples, section_label, args.per_heading)
        raw = _invoke_with_retry(llm, prompt)
        parsed = parse_json_response(raw)
        prods = parsed.get("products")
        if not isinstance(prods, list):
            raise RuntimeError(f"Heading {hs4}: expected products array, got {type(prods)}")

        for p in prods:
            if not isinstance(p, dict):
                continue
            title = str(p.get("title", "")).strip()
            if not title:
                continue
            dest = str(p.get("destination_country", "")).upper().strip()
            if dest not in COUNTRY_POOL:
                dest = COUNTRY_POOL[next_id % len(COUNTRY_POOL)]

            w = p.get("weight_grams")
            try:
                w_int = int(w) if w is not None else 500
            except (TypeError, ValueError):
                w_int = 500
            w_int = max(20, min(150000, w_int))

            try:
                price = float(p.get("price_inr", 999))
            except (TypeError, ValueError):
                price = 999.0
            if price <= 0:
                price = 999.0

            diff = str(p.get("difficulty", "medium")).lower()
            if diff not in ("easy", "medium", "hard"):
                diff = "medium"

            out_list.append(
                {
                    "id": next_id,
                    "title": title,
                    "description": str(p.get("description", "")).strip(),
                    "material": (str(p.get("material", "")).strip() or None),
                    "weight": w_int,
                    "price": price,
                    "country": dest,
                    "expected_hs4": hs4,
                    "section": section_label,
                    "difficulty": diff,
                    "notes": str(p.get("notes", "")).strip(),
                }
            )
            next_id += 1

        print(f"  [{i}/{total}] {hs4} → {len(prods)} products (total rows {len(out_list)})", flush=True)
        time.sleep(max(0.0, float(args.sleep)))

    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(out_list, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"Wrote {len(out_list)} products to {args.output}", flush=True)


if __name__ == "__main__":
    main()
