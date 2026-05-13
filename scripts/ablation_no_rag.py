#!/usr/bin/env python3
"""No-corpus / no-RAG baseline: local LLM only (Ollama), same Acc-4 metric as run_benchmark.

Default fixture resolves to ``data/eval/cbp_benchmark.json`` when present, otherwise
``data/eval/benchmark_us_cbp.json`` (backward compatible with the repo layout).

Examples:
  python3 scripts/ablation_no_rag.py \\
    --fixture data/eval/benchmark_atlas_india_origin.json \\
    --model llama3.1:8b \\
    --output data/eval/results_india_cbp_no_rag.json

  Ollama must be listening on ``OLLAMA_HOST`` (default http://127.0.0.1:11434).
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


def _default_fixture_path() -> Path:
    a = ROOT / "data" / "eval" / "cbp_benchmark.json"
    b = ROOT / "data" / "eval" / "benchmark_us_cbp.json"
    if a.exists():
        return a
    return b


NO_RAG_PROMPT = """You are a customs HS code classification expert.

Classify the following product into an HS (Harmonized System) tariff code (US HTS style).

Product title: {title}
Product description: {description}

Rules:
- Determine what the product IS and how it is USED before considering material
- Return a plausible 4-digit heading and 6-digit US HTS subheading

Return ONLY valid JSON:
{{
  "hs_code": "XXXX.XX.XX",
  "confidence": 0.00,
  "reasoning": "one sentence"
}}
"""


def hs4(code: str | None) -> str:
    if not code:
        return ""
    digits = "".join(c for c in str(code) if c.isdigit())
    return digits[:4] if len(digits) >= 4 else ""


def _parse_llm_json(raw_text: str) -> dict[str, Any]:
    import re as _re

    clean = (raw_text or "").strip()
    if clean.startswith("```"):
        clean = clean.split("```")[1]
        if clean.startswith("json"):
            clean = clean[4:]
    try:
        return json.loads(clean.strip())
    except Exception:
        m = _re.search(r"\{.*\}", raw_text, _re.DOTALL)
        if m:
            try:
                return json.loads(m.group())
            except Exception:
                pass
    return {}


def load_fixture(path: Path) -> list[dict[str, Any]]:
    raw = json.loads(path.read_text(encoding="utf-8"))
    if isinstance(raw, dict) and "items" in raw:
        return list(raw["items"])
    if isinstance(raw, list):
        return raw
    raise ValueError(f"Unsupported fixture format: {path}")


def normalize_item(row: dict[str, Any], idx: int) -> dict[str, Any] | None:
    """Support D2C benchmark rows and CBIC locked rows."""
    if row.get("title"):
        exp = row.get("expected_hs4") or row.get("hs4")
        if not exp:
            return None
        return {
            "id": row.get("id", f"row_{idx}"),
            "title": str(row["title"]),
            "description": str(row.get("description") or ""),
            "expected_hs4": str(exp).strip(),
            "tier": row.get("tier", ""),
            "category": row.get("category", ""),
            "india_specificity": row.get("india_specificity", ""),
            "notes": row.get("notes"),
        }
    if row.get("product_description"):
        code = row.get("hs_code_ruled") or row.get("hs_code_full")
        if not code:
            return None
        return {
            "id": row.get("ruling_id", row.get("id", f"row_{idx}")),
            "title": str(row["product_description"])[:2000],
            "description": "",
            "expected_hs4": hs4(str(code)),
            "tier": row.get("tier", "locked_cbic"),
            "category": row.get("product_category", ""),
            "india_specificity": "",
            "notes": row.get("source_url"),
        }
    return None


def ollama_chat(
    client: httpx.Client,
    base_url: str,
    model: str,
    user_content: str,
) -> str:
    url = f"{base_url.rstrip('/')}/api/chat"
    payload = {
        "model": model,
        "messages": [{"role": "user", "content": user_content}],
        "stream": False,
        "options": {"temperature": 0.1},
    }
    r = client.post(url, json=payload, timeout=300)
    r.raise_for_status()
    data = r.json()
    msg = (data.get("message") or {}).get("content") or ""
    return str(msg)


def run_ablation(
    items: list[dict[str, Any]],
    *,
    ollama_host: str,
    model: str,
    delay: float,
) -> list[dict[str, Any]]:
    results: list[dict[str, Any]] = []
    total = len(items)
    with httpx.Client(timeout=360) as client:
        for i, product in enumerate(items, 1):
            title = product["title"]
            desc = product.get("description") or ""
            exp4 = hs4(product.get("expected_hs4"))

            print(f"  [{i:>3}/{total}] {title[:55]:<55}", end=" ", flush=True)
            t0 = time.time()
            try:
                prompt = NO_RAG_PROMPT.format(title=title, description=desc or "(none)")
                raw = ollama_chat(client, ollama_host, model, prompt)
                elapsed = time.time() - t0
                parsed = _parse_llm_json(raw)
                got_raw = str(parsed.get("hs_code") or "")
                got4 = hs4(got_raw)
                conf = float(parsed.get("confidence") or 0)
                match = got4 == exp4 and bool(exp4)
                print(f"{'✅' if match else '❌'} exp={exp4} got={got4} ({elapsed:.1f}s)")
                results.append(
                    {
                        "id": product.get("id"),
                        "title": title,
                        "tier": product.get("tier"),
                        "category": product.get("category"),
                        "india_specificity": product.get("india_specificity"),
                        "expected_hs4": exp4,
                        "got_hs4": got4,
                        "got_hs_full": got_raw,
                        "match4": match,
                        "confidence": conf,
                        "reasoning": parsed.get("reasoning"),
                        "seconds": round(elapsed, 2),
                        "error": None,
                        "notes": product.get("notes"),
                        "raw_response": raw[:4000],
                    }
                )
            except Exception as exc:
                elapsed = time.time() - t0
                print(f"💥 ERROR: {exc}")
                results.append(
                    {
                        "id": product.get("id"),
                        "title": title,
                        "tier": product.get("tier"),
                        "category": product.get("category"),
                        "india_specificity": product.get("india_specificity"),
                        "expected_hs4": exp4,
                        "got_hs4": None,
                        "got_hs_full": None,
                        "match4": False,
                        "confidence": None,
                        "seconds": round(elapsed, 2),
                        "error": str(exc),
                        "notes": product.get("notes"),
                        "raw_response": None,
                    }
                )

            if delay > 0 and i < total:
                time.sleep(delay)
    return results


def compute_summary(results: list[dict]) -> dict[str, Any]:
    total = len(results)
    correct = sum(1 for r in results if r.get("match4"))
    overall_pct = round(100 * correct / total, 1) if total else 0.0
    return {
        "overall": {"correct": correct, "total": total, "pct": overall_pct},
    }


def main() -> int:
    ap = argparse.ArgumentParser(description="Ollama no-RAG HS baseline (ablation).")
    ap.add_argument(
        "--fixture",
        type=Path,
        default=None,
        help="Benchmark JSON (list or {items: [...]}). Default: data/eval/cbp_benchmark.json or benchmark_us_cbp.json",
    )
    ap.add_argument(
        "--model",
        default=os.environ.get("OLLAMA_MODEL", "llama3.1:8b"),
        help="Ollama model tag (default: llama3.1:8b)",
    )
    ap.add_argument(
        "--ollama-host",
        default=os.environ.get("OLLAMA_HOST", "http://127.0.0.1:11434"),
        help="Ollama base URL",
    )
    ap.add_argument("--delay", type=float, default=0.0, help="Seconds between requests")
    ap.add_argument("--limit", type=int, default=0, help="If >0, only first N products")
    ap.add_argument("--output", type=Path, required=True, help="JSON results path")
    args = ap.parse_args()

    if args.model.strip().lower() in ("llama", "llama3.1"):
        args.model = "llama3.1:8b"

    fixture_path = args.fixture or _default_fixture_path()
    raw_rows = load_fixture(fixture_path)
    items = []
    for idx, row in enumerate(raw_rows):
        norm = normalize_item(row, idx)
        if norm and norm["expected_hs4"]:
            items.append(norm)

    if args.limit and args.limit > 0:
        items = items[: args.limit]

    if not items:
        print("No valid benchmark rows after normalization.", file=sys.stderr)
        return 1

    print(f"\n{'='*70}")
    print(f"  ABLATION (no RAG) — Ollama  |  Model: {args.model}")
    print(f"  Fixture: {fixture_path.name}  |  Products: {len(items)}")
    print(f"  Ollama: {args.ollama_host}")
    print(f"{'='*70}\n")

    # Smoke-check Ollama
    try:
        with httpx.Client(timeout=15) as c:
            r = c.get(f"{args.ollama_host.rstrip('/')}/api/tags")
            r.raise_for_status()
            names = [x.get("name", "") for x in (r.json().get("models") or [])]
            if not any(args.model in n for n in names):
                print(
                    f"WARNING: model '{args.model}' not listed in /api/tags. "
                    f"Pull it: ollama pull {args.model}",
                    file=sys.stderr,
                )
    except Exception as e:
        print(f"ERROR: cannot reach Ollama at {args.ollama_host}: {e}", file=sys.stderr)
        return 1

    results = run_ablation(items, ollama_host=args.ollama_host, model=args.model, delay=args.delay)
    summary = compute_summary(results)

    out_doc = {
        "system": "ollama_no_rag",
        "model": args.model,
        "ollama_host": args.ollama_host,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "fixture": str(fixture_path),
        "summary": summary,
        "results": results,
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(out_doc, ensure_ascii=False, indent=2), encoding="utf-8")

    s = summary["overall"]
    print(f"\n{'='*70}")
    print(f"  OVERALL (Acc-4):  {s['correct']}/{s['total']}  ({s['pct']}%)")
    print(f"  Saved: {args.output}")
    print(f"{'='*70}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
