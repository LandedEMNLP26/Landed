#!/usr/bin/env python3
"""Large-scale HS4 eval against live API; incremental saves, resume, concurrency, confusion matrix."""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
import time
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import httpx

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_FIXTURE = ROOT / "tests" / "fixtures" / "eval_products_large.json"
OUTPUT_PATH = ROOT / "docs" / "eval_results_large.json"
NORTH_STAR_PCT = 80.0


def _api_key_headers() -> dict[str, str]:
    k = os.environ.get("LANDED_API_KEY", "").strip()
    return {"X-API-Key": k} if k else {}


def hs_digits_heading4(hs_code: str | None) -> str:
    if not hs_code:
        return ""
    digits = "".join(c for c in str(hs_code) if c.isdigit())
    if len(digits) < 4:
        return digits.zfill(4) if digits else ""
    return digits[:4]


def norm_expected(h4: str | None) -> str:
    if not h4:
        return ""
    d = "".join(c for c in str(h4) if c.isdigit())
    if len(d) < 4:
        return d.zfill(4)
    return d[:4]


def _summarize(results: list[dict[str, Any]]) -> dict[str, Any]:
    by_diff: dict[str, dict[str, int]] = defaultdict(lambda: {"correct": 0, "total": 0})
    by_sec: dict[str, dict[str, int]] = defaultdict(lambda: {"correct": 0, "total": 0})
    mismatch_pairs: Counter[tuple[str, str]] = Counter()

    for row in results:
        diff = str(row.get("difficulty", "medium")).lower()
        sec = str(row.get("section") or "—")
        by_diff[diff]["total"] += 1
        by_sec[sec]["total"] += 1
        if row.get("match"):
            by_diff[diff]["correct"] += 1
            by_sec[sec]["correct"] += 1
        else:
            e = str(row.get("expected_hs4") or "")
            g = str(row.get("got_hs4") or "")
            if e and g and e != g:
                mismatch_pairs[(e, g)] += 1

    def _tier_out(d: dict[str, dict[str, int]]) -> dict[str, Any]:
        out: dict[str, Any] = {}
        for k in sorted(d.keys()):
            c, t = d[k]["correct"], d[k]["total"]
            out[k] = {"correct": c, "total": t, "pct": round(100.0 * c / t, 1) if t else 0.0}
        return out

    total = len(results)
    correct = sum(1 for r in results if r.get("match"))
    overall_pct = (100.0 * correct / total) if total else 0.0

    confusion_top = [
        {"expected_hs4": e, "got_hs4": g, "count": n}
        for (e, g), n in mismatch_pairs.most_common(40)
    ]

    return {
        "overall": {"correct": correct, "total": total, "pct": round(overall_pct, 1)},
        "by_difficulty": _tier_out(by_diff),
        "by_section": _tier_out(by_sec),
        "confusion_matrix_top": confusion_top,
        "north_star_met": overall_pct >= NORTH_STAR_PCT,
    }


def _build_doc(
    *,
    results: list[dict[str, Any]],
    base_url: str,
    fixture_path: Path,
    north_star: float,
) -> dict[str, Any]:
    return {
        "meta": {
            "title": "LANDED — Large classification evaluation",
            "product_count": len(results),
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "api_base": base_url.rstrip("/"),
            "north_star_threshold_pct": north_star,
            "fixture_path": str(fixture_path),
        },
        "summary": _summarize(results),
        "results": results,
    }


def _save_atomic(path: Path, doc: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(doc, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    tmp.replace(path)


async def _classify_one(
    client: httpx.AsyncClient,
    sem: asyncio.Semaphore,
    url: str,
    p: dict[str, Any],
    timeout: float,
) -> dict[str, Any]:
    async with sem:
        payload = {
            "product_title": p["title"],
            "product_description": p.get("description"),
            "material": p.get("material"),
            "weight_grams": p.get("weight"),
            "price_inr": float(p["price"]),
            "destination_country": p["country"],
        }
        difficulty = str(p.get("difficulty", "medium")).lower()
        exp4 = norm_expected(p.get("expected_hs4"))

        t0 = time.perf_counter()
        api_response: dict[str, Any] | None = None
        err_msg: str | None = None
        try:
            r = await client.post(url, json=payload, headers=_api_key_headers())
            api_response = r.json()
            if r.status_code >= 400:
                detail = api_response.get("detail", str(api_response)) if isinstance(api_response, dict) else str(api_response)
                err_msg = str(detail)
        except Exception as e:
            err_msg = str(e)
        elapsed = time.perf_counter() - t0

        got_code = ""
        conf = 0.0
        if api_response and isinstance(api_response, dict):
            got_code = str(api_response.get("hs_code") or "")
            try:
                conf = float(api_response.get("classification_confidence") or 0)
            except (TypeError, ValueError):
                conf = 0.0

        got4 = hs_digits_heading4(got_code)
        match = bool(got4 and exp4 and got4 == exp4)

        return {
            "id": p["id"],
            "title": p["title"],
            "description": p.get("description"),
            "material": p.get("material"),
            "weight": p.get("weight"),
            "price": p.get("price"),
            "country": p.get("country"),
            "section": p.get("section", ""),
            "expected_hs4": exp4,
            "difficulty": difficulty,
            "notes": p.get("notes", ""),
            "got_hs_code": got_code,
            "got_hs4": got4,
            "match": match,
            "confidence": conf,
            "seconds": round(float(elapsed), 2),
            "http_error": err_msg,
            "api_response": api_response,
        }


async def run_async(
    *,
    base_url: str,
    fixture_path: Path,
    output_path: Path,
    timeout: float,
    concurrency: int,
    resume: bool,
) -> None:
    products: list[dict[str, Any]] = json.loads(fixture_path.read_text(encoding="utf-8"))
    url = f"{base_url.rstrip('/')}/api/v1/landed-cost"

    existing: dict[int, dict[str, Any]] = {}
    if resume and output_path.exists():
        try:
            prev = json.loads(output_path.read_text(encoding="utf-8"))
            for row in prev.get("results") or []:
                if isinstance(row, dict) and "id" in row:
                    existing[int(row["id"])] = row
            print(f"Resume: loaded {len(existing)} results from {output_path}", flush=True)
        except Exception as e:
            print(f"Resume: could not read {output_path}: {e}", file=sys.stderr, flush=True)

    pending = [p for p in products if int(p["id"]) not in existing]
    results_by_id: dict[int, dict[str, Any]] = dict(existing)
    completed_since_save = 0

    print(f"API: {url}", flush=True)
    print(f"Total fixture rows: {len(products)} | Pending: {len(pending)} | Concurrency: {concurrency}", flush=True)

    sem = asyncio.Semaphore(max(1, concurrency))
    limits = httpx.Limits(max_connections=concurrency + 2, max_keepalive_connections=concurrency + 2)
    async with httpx.AsyncClient(timeout=timeout, limits=limits) as client:
        for batch_start in range(0, len(pending), concurrency):
            chunk = pending[batch_start : batch_start + concurrency]
            tasks = [_classify_one(client, sem, url, p, timeout) for p in chunk]
            done = await asyncio.gather(*tasks)
            for row in done:
                results_by_id[int(row["id"])] = row
                completed_since_save += 1

            ordered = [results_by_id[int(p["id"])] for p in products if int(p["id"]) in results_by_id]
            doc = _build_doc(
                results=ordered,
                base_url=base_url,
                fixture_path=fixture_path,
                north_star=NORTH_STAR_PCT,
            )

            if completed_since_save >= 10:
                _save_atomic(output_path, doc)
                print(f"  checkpoint: saved {len(ordered)} rows → {output_path}", flush=True)
                completed_since_save = 0

    ordered_final = [results_by_id[int(p["id"])] for p in products if int(p["id"]) in results_by_id]
    doc_final = _build_doc(
        results=ordered_final,
        base_url=base_url,
        fixture_path=fixture_path,
        north_star=NORTH_STAR_PCT,
    )
    _save_atomic(output_path, doc_final)
    print(f"Done: {len(ordered_final)} results → {output_path}", flush=True)

    s = doc_final["summary"]
    o = s["overall"]
    print(f"Overall: {o['correct']}/{o['total']} = {o['pct']}%", flush=True)
    print("By section:", flush=True)
    for sk, sv in sorted(
        (s.get("by_section") or {}).items(), key=lambda x: (-(x[1].get("total") or 0), x[0])
    ):
        pct = sv.get("pct", 0)
        print(f"  {sk[:72]}{'…' if len(sk) > 72 else ''}: {sv.get('correct', 0)}/{sv.get('total', 0)} ({pct}%)", flush=True)
    print("Top mismatches (expected → got):", flush=True)
    for row in s.get("confusion_matrix_top", [])[:10]:
        print(f"  {row['expected_hs4']} → {row['got_hs4']}: {row['count']}", flush=True)


def main() -> None:
    ap = argparse.ArgumentParser(description="Run large HS4 eval against live Landed API.")
    ap.add_argument("--base-url", default="http://127.0.0.1:8000", help="API origin")
    ap.add_argument("--fixture", type=Path, default=DEFAULT_FIXTURE, help="Products JSON")
    ap.add_argument("--output", type=Path, default=OUTPUT_PATH, help="eval_results_large.json path")
    ap.add_argument("--timeout", type=float, default=120.0, help="HTTP timeout seconds")
    ap.add_argument("--concurrency", type=int, default=3, help="Max parallel requests")
    ap.add_argument("--resume", action="store_true", help="Continue from existing output file by product id")
    args = ap.parse_args()

    if not args.fixture.exists():
        print(f"Fixture not found: {args.fixture}", file=sys.stderr)
        sys.exit(1)

    asyncio.run(
        run_async(
            base_url=args.base_url,
            fixture_path=args.fixture,
            output_path=args.output,
            timeout=args.timeout,
            concurrency=args.concurrency,
            resume=args.resume,
        )
    )


if __name__ == "__main__":
    main()
