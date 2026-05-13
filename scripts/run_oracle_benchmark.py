#!/usr/bin/env python3
"""EXP-D: Oracle tariff retrieval — inject ruling narrative as the sole tariff chunk.

ATLAS HuggingFace rows store only a short question in ``messages[0]``; the longer
classification rationale lives in ``messages[1]``. We concatenate both and redact
HTS-shaped digit spans so labels are not literally present in injected context.

Usage:
  python3 scripts/run_oracle_benchmark.py \\
    --fixture data/eval/benchmark_atlas_india_origin.json \\
    --output data/eval/results_india_cbp_oracle.json
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Final, cast

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.agent.graph import build_agent_graph
from src.agent.state import AgentState

_ID_RE: Final = re.compile(r"^atlas_(train|validation|test)_(\d+)$")
_SRC_RE: Final = re.compile(r"ATLAS/(train|validation|test)/row_(\d+)", re.I)


def hs4(code: str | None) -> str:
    if not code:
        return ""
    digits = "".join(c for c in str(code) if c.isdigit())
    return digits[:4] if len(digits) >= 4 else ""


def load_fixture(path: Path) -> list[dict[str, Any]]:
    raw = json.loads(path.read_text(encoding="utf-8"))
    if isinstance(raw, dict) and "items" in raw:
        return list(raw["items"])
    if isinstance(raw, list):
        return raw
    raise ValueError(f"Bad fixture: {path}")


def _split_idx_from_item(item: dict[str, Any]) -> tuple[str, int] | None:
    m = _ID_RE.match(str(item.get("id") or ""))
    if m:
        return m.group(1), int(m.group(2))
    src = str(item.get("source") or "")
    m2 = _SRC_RE.search(src)
    if m2:
        return m2.group(1).lower(), int(m2.group(2))
    return None


class AtlasMessageCache:
    """Lazy HF rows by split (train/validation/test)."""

    def __init__(self) -> None:
        self._splits: dict[str, Any] = {}

    def row(self, split: str, row_idx: int) -> dict[str, Any]:
        from datasets import load_dataset

        if split not in self._splits:
            self._splits[split] = load_dataset(
                "flexifyai/cross_rulings_hts_dataset_for_tariffs",
                split=split,
            )
        return self._splits[split][row_idx]


def redact_hts_spans(text: str) -> str:
    """Remove HTS-shaped digit groups so oracle context isn't a trivial copy-paste target."""
    return re.sub(
        r"\b\d{4}(?:\.\d{2}(?:\.[\d.]*)?)?\b",
        "[HTS]",
        text,
        flags=re.MULTILINE,
    )


def oracle_document_for_item(item: dict[str, Any], cache: AtlasMessageCache) -> str:
    """Prefer fixture ``description``; else HF user message + assistant ruling narrative (codes redacted)."""
    desc = str(item.get("description") or "").strip()
    if len(desc) >= 400:
        return desc
    parsed = _split_idx_from_item(item)
    if parsed:
        split, idx = parsed
        try:
            row = cache.row(split, idx)
            messages = row.get("messages") or []
            user = str(messages[0].get("content") or "").strip() if messages else ""
            assist_raw = str(messages[1].get("content") or "").strip() if len(messages) > 1 else ""
            assist = redact_hts_spans(assist_raw)
            body = "\n\n".join(x for x in (user, assist) if x).strip()
            if body:
                return body
        except Exception as e:
            print(f"  [warn] HF load failed for {item.get('id')}: {e}", file=sys.stderr)
    return str(item.get("title") or "").strip()


def run_item(graph: Any, item: dict[str, Any], oracle_doc: str) -> dict[str, Any]:
    title = str(item.get("title") or "")
    exp4 = hs4(item.get("expected_hs4"))
    t0 = time.time()
    init = cast(
        AgentState,
        {
            "product_title": title,
            "product_description": None,
            "material_input": None,
            "weight_grams": None,
            "price_inr": 1000.0,
            "destination_country": "US",
            "oracle_retrieval_document": oracle_doc,
            "reasoning_chain": [],
            "retry_count": 0,
            "needs_retry": False,
            "is_retry": False,
        },
    )
    try:
        final = graph.invoke(init)
        elapsed = time.time() - t0
        clf = final.get("classification") or {}
        ver = final.get("verification") or {}
        got_raw = str(clf.get("hs_code") or "")
        got4 = hs4(got_raw)
        conf = float(ver.get("final_confidence", clf.get("confidence") or 0))
        match = got4 == exp4 and bool(exp4)
        identity = None
        for step in final.get("reasoning_chain") or []:
            if isinstance(step, dict) and step.get("step") == "identity_resolution":
                identity = step.get("summary", "")
                break
        return {
            "id": item.get("id"),
            "title": title,
            "tier": item.get("tier"),
            "category": item.get("category"),
            "india_specificity": item.get("india_specificity"),
            "expected_hs4": exp4,
            "got_hs4": got4,
            "got_hs_full": got_raw,
            "match4": match,
            "confidence": conf,
            "confidence_label": None,
            "identity_step": identity,
            "seconds": round(elapsed, 2),
            "error": None,
            "notes": item.get("notes"),
            "oracle_chars": len(oracle_doc),
        }
    except Exception as exc:
        elapsed = time.time() - t0
        return {
            "id": item.get("id"),
            "title": title,
            "tier": item.get("tier"),
            "category": item.get("category"),
            "india_specificity": item.get("india_specificity"),
            "expected_hs4": exp4,
            "got_hs4": None,
            "got_hs_full": None,
            "match4": False,
            "confidence": None,
            "confidence_label": None,
            "identity_step": None,
            "seconds": round(elapsed, 2),
            "error": str(exc),
            "notes": item.get("notes"),
            "oracle_chars": len(oracle_doc),
        }


def compute_summary(results: list[dict[str, Any]]) -> dict[str, Any]:
    total = len(results)
    correct = sum(1 for r in results if r.get("match4"))
    return {
        "overall": {
            "correct": correct,
            "total": total,
            "pct": round(100 * correct / total, 1) if total else 0.0,
        }
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--fixture", type=Path, default=ROOT / "data/eval/benchmark_atlas_india_origin.json")
    ap.add_argument("--output", type=Path, default=ROOT / "data/eval/results_india_cbp_oracle.json")
    ap.add_argument("--delay", type=float, default=0.0)
    ap.add_argument("--limit", type=int, default=0)
    args = ap.parse_args()

    items = load_fixture(args.fixture)
    if args.limit > 0:
        items = items[: args.limit]

    print(f"\n{'='*70}")
    print("  EXP-D ORACLE RETRIEVAL (tariff vector bypass; ruling text as sole chunk)")
    print(f"  Items: {len(items)}  |  Fixture: {args.fixture.name}")
    print(f"{'='*70}\n")

    cache = AtlasMessageCache()
    graph = build_agent_graph()
    results: list[dict[str, Any]] = []
    for i, item in enumerate(items, 1):
        doc = oracle_document_for_item(item, cache)
        print(f"  [{i:>3}/{len(items)}] {str(item.get('title',''))[:52]:<52}", end=" ", flush=True)
        row = run_item(graph, item, doc)
        results.append(row)
        if row.get("error"):
            print(f"💥 {row['error'][:40]}")
        else:
            st = "✅" if row.get("match4") else "❌"
            print(f"{st} exp={row['expected_hs4']} got={row.get('got_hs4')} ({row['seconds']:.1f}s)")
        if args.delay > 0 and i < len(items):
            time.sleep(args.delay)

    summary = compute_summary(results)
    out = {
        "system": "landed_oracle_retrieval",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "fixture": str(args.fixture),
        "summary": summary,
        "results": results,
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")

    s = summary["overall"]
    print(f"\n{'='*70}")
    print(f"  ORACLE Acc-4:  {s['correct']}/{s['total']}  ({s['pct']}%)")
    print(f"  Saved: {args.output}")
    print(f"{'='*70}\n")
    print("  Compare (paper baselines):")
    print("    No-RAG:  22.6%")
    print("    RAG:     45.3%")
    print(f"    Oracle:  {s['pct']}%")
    print()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
