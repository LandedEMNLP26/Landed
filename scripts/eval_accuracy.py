#!/usr/bin/env python3
"""Evaluate HS classification accuracy against a JSON fixture via the live API.

Default fixture: tests/fixtures/eval_products_50.json
CBIC / AAR fixtures: data/eval/development_set.json (product_description + hs_code_ruled)

Usage:
  python3 scripts/eval_accuracy.py
  python3 scripts/eval_accuracy.py --fixture data/eval/development_set.json
"""

from __future__ import annotations

import argparse
import hashlib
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
FIXTURE_PATH = ROOT / "tests" / "fixtures" / "eval_products_50.json"
OUTPUT_PATH = ROOT / "docs" / "eval_results.json"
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


def hs_digits_heading6(hs_code: str | None) -> str:
    if not hs_code:
        return ""
    digits = "".join(c for c in str(hs_code) if c.isdigit())
    if len(digits) < 6:
        return ""
    return digits[:6]


def norm_expected(h4: str | None) -> str:
    if not h4:
        return ""
    d = "".join(c for c in str(h4) if c.isdigit())
    if len(d) < 4:
        return d.zfill(4)
    return d[:4]


def norm_expected6_from_field(hs_ruled: str | None, hs_full: str | None) -> str:
    for h in (hs_full, hs_ruled):
        if not h:
            continue
        d = "".join(c for c in str(h) if c.isdigit())
        if len(d) >= 6:
            return d[:6]
    return ""


def truncate(s: str, max_len: int) -> str:
    s = str(s)
    return s if len(s) <= max_len else s[: max_len - 1] + "…"


def _progress_bar(done: int, total: int, width: int = 32) -> str:
    if total <= 0:
        return "[" + "-" * width + "]"
    filled = int(width * done / total)
    filled = min(max(filled, 0), width)
    return "[" + "#" * filled + "-" * (width - filled) + "]"


def _print_progress(
    done: int,
    total: int,
    title: str,
    match: bool | None,
    *,
    bar_width: int = 32,
) -> None:
    pct = 100 * done / total if total else 0
    if match is True:
        mark = "ok "
    elif match is False:
        mark = "XX "
    else:
        mark = ".. "
    line = (
        f"  {_progress_bar(done, total, bar_width)} {done:>2}/{total} ({pct:>3.0f}%) "
        f"{mark}{truncate(title, 44)}"
    )
    sys.stdout.write("\r" + line.ljust(100)[:100])
    sys.stdout.flush()


def load_fixture_rows(path: Path) -> tuple[list[dict[str, Any]], str]:
    """Return normalized rows and a short fixture label."""
    raw: list[dict[str, Any]] = json.loads(path.read_text(encoding="utf-8"))
    label = path.name
    out: list[dict[str, Any]] = []
    for i, p in enumerate(raw):
        if "product_description" in p and ("hs_code_ruled" in p or "expected_hs4" in p):
            desc = str(p["product_description"] or "").strip()
            exp_raw = p.get("hs_code_ruled") or p.get("expected_hs4") or ""
            exp4 = norm_expected(str(exp_raw))
            exp6 = norm_expected6_from_field(str(p.get("hs_code_ruled") or ""), str(p.get("hs_code_full") or ""))
            rid = str(p.get("ruling_id") or "")
            oid = rid if rid else hashlib.sha1(desc[:500].encode()).hexdigest()[:10]
            out.append(
                {
                    "id": oid,
                    "title": truncate(desc.replace("\n", " "), 120),
                    "description": desc,
                    "material": p.get("material"),
                    "weight": p.get("weight"),
                    "price": float(p.get("price", 1500)),
                    "country": str(p.get("country") or "US"),
                    "expected_hs4": exp4,
                    "expected_hs6": exp6,
                    "difficulty": str(p.get("difficulty", "medium")).lower(),
                    "notes": (str(p.get("notes") or "") or (f"ruling_id={rid}" if rid else "")),
                    "product_category": str(p.get("product_category") or "unknown"),
                    "ruling_id": rid,
                }
            )
        elif "title" in p and "description" in p:
            pid = p.get("id", i + 1)
            out.append(
                {
                    "id": pid,
                    "title": p["title"],
                    "description": p["description"],
                    "material": p.get("material"),
                    "weight": p.get("weight"),
                    "price": float(p["price"]),
                    "country": p["country"],
                    "expected_hs4": norm_expected(p.get("expected_hs4")),
                    "expected_hs6": "",
                    "difficulty": str(p.get("difficulty", "medium")).lower(),
                    "notes": p.get("notes", ""),
                    "product_category": str(p.get("product_category") or "fixture_default"),
                    "ruling_id": "",
                }
            )
        else:
            raise ValueError(f"Unrecognized row shape in {path}: keys {list(p.keys())}")
    return out, label


def run_evaluation(
    base_url: str,
    timeout: float,
    fixture_path: Path,
    *,
    show_progress: bool = True,
    request_delay_sec: float = 0.0,
) -> dict[str, Any]:
    products, fix_label = load_fixture_rows(fixture_path)
    url = f"{base_url.rstrip('/')}/api/v1/landed-cost"
    results: list[dict[str, Any]] = []
    by_diff: dict[str, dict[str, int]] = defaultdict(lambda: {"correct": 0, "total": 0})
    by_cat: dict[str, dict[str, int]] = defaultdict(
        lambda: {"correct4": 0, "total": 0, "correct6": 0, "total6": 0}
    )
    total_n = len(products)

    if show_progress:
        print(f"  API: {url}", flush=True)
        print(f"  Fixture: {fixture_path} ({fix_label}) — {total_n} rows", flush=True)
        print(f"  Classifying (this can take several minutes)…", flush=True)

    conf_buckets = [
        ("0.00–0.49", 0.0, 0.5),
        ("0.50–0.69", 0.5, 0.7),
        ("0.70–0.84", 0.7, 0.85),
        ("0.85–1.00", 0.85, 1.01),
    ]
    bucket_stats: dict[str, dict[str, int]] = {
        label: {"correct": 0, "total": 0} for label, _, _ in conf_buckets
    }

    with httpx.Client(timeout=timeout) as client:
        for i, p in enumerate(products):
            if show_progress:
                _print_progress(i, total_n, str(p["title"]), None)
            payload = {
                "product_title": str(p["title"]),
                "product_description": p.get("description"),
                "material": p.get("material"),
                "weight_grams": p.get("weight"),
                "price_inr": float(p["price"]),
                "destination_country": p["country"],
            }
            difficulty = str(p.get("difficulty", "medium")).lower()
            by_diff[difficulty]["total"] += 1
            cat = str(p.get("product_category") or "unknown")
            by_cat[cat]["total"] += 1
            exp6 = str(p.get("expected_hs6") or "")
            if exp6:
                by_cat[cat]["total6"] += 1

            t0 = __import__("time").perf_counter()
            api_response: dict[str, Any] | None = None
            err_msg: str | None = None
            try:
                r = client.post(url, json=payload, headers=_api_key_headers())
                api_response = r.json()
                if r.status_code >= 400:
                    err_msg = (
                        api_response.get("detail", str(api_response))
                        if isinstance(api_response, dict)
                        else str(api_response)
                    )
            except Exception as e:
                err_msg = str(e)
            elapsed = __import__("time").perf_counter() - t0

            got_code = ""
            conf = 0.0
            if api_response and isinstance(api_response, dict):
                got_code = str(api_response.get("hs_code") or "")
                try:
                    conf = float(api_response.get("classification_confidence") or 0)
                except (TypeError, ValueError):
                    conf = 0.0

            got4 = hs_digits_heading4(got_code)
            exp4 = str(p.get("expected_hs4") or "")
            match4 = bool(got4 and exp4 and got4 == exp4)

            got6 = hs_digits_heading6(got_code)
            match6: bool | None = None
            if exp6:
                match6 = bool(got6 and got6 == exp6)

            if match4:
                by_diff[difficulty]["correct"] += 1
            if match4:
                by_cat[cat]["correct4"] += 1
            if match6:
                by_cat[cat]["correct6"] += 1

            for label, lo, hi in conf_buckets:
                if lo <= conf < hi:
                    bucket_stats[label]["total"] += 1
                    if match4:
                        bucket_stats[label]["correct"] += 1
                    break

            results.append(
                {
                    "id": p["id"],
                    "title": p["title"],
                    "description": p.get("description"),
                    "material": p.get("material"),
                    "weight": p.get("weight"),
                    "price": p.get("price"),
                    "country": p.get("country"),
                    "expected_hs4": exp4,
                    "expected_hs6": exp6 or None,
                    "product_category": cat,
                    "ruling_id": p.get("ruling_id"),
                    "difficulty": difficulty,
                    "notes": p.get("notes", ""),
                    "got_hs_code": got_code,
                    "got_hs4": got4,
                    "got_hs6": got6 or None,
                    "match4": match4,
                    "match6": match6,
                    "confidence": conf,
                    "seconds": round(elapsed, 2),
                    "http_error": err_msg,
                    "api_response": api_response,
                }
            )
            if show_progress:
                _print_progress(i + 1, total_n, str(p["title"]), match4)
            if request_delay_sec > 0 and i + 1 < total_n:
                time.sleep(request_delay_sec)

    if show_progress:
        sys.stdout.write("\n\n")
        sys.stdout.flush()

    total = len(products)
    correct4 = sum(1 for row in results if row["match4"])
    overall_pct4 = (100.0 * correct4 / total) if total else 0.0
    with6 = [r for r in results if r.get("expected_hs6")]
    correct6 = sum(1 for r in with6 if r.get("match6"))
    overall_pct6 = (100.0 * correct6 / len(with6)) if with6 else None

    by_difficulty_out: dict[str, Any] = {}
    for d in sorted(by_diff.keys()):
        c, t = by_diff[d]["correct"], by_diff[d]["total"]
        by_difficulty_out[d] = {
            "correct": c,
            "total": t,
            "pct": round(100.0 * c / t, 1) if t else 0.0,
        }

    by_category_out: dict[str, Any] = {}
    for ckey in sorted(by_cat.keys()):
        b = by_cat[ckey]
        by_category_out[ckey] = {
            "correct4": b["correct4"],
            "total": b["total"],
            "pct4": round(100.0 * b["correct4"] / b["total"], 1) if b["total"] else 0.0,
            "correct6": b["correct6"],
            "total6": b["total6"],
            "pct6": round(100.0 * b["correct6"] / b["total6"], 1) if b["total6"] else None,
        }

    fail_counter: Counter[str] = Counter()
    for r in results:
        if not r["match4"]:
            key = f"expected_{r['expected_hs4']}_got_{r['got_hs4'] or 'none'}"
            fail_counter[key] += 1
    failure_patterns_top5 = fail_counter.most_common(5)

    cal_out = [
        {
            "bucket": label,
            "correct": bucket_stats[label]["correct"],
            "total": bucket_stats[label]["total"],
            "pct": round(100.0 * bucket_stats[label]["correct"] / bucket_stats[label]["total"], 1)
            if bucket_stats[label]["total"]
            else None,
        }
        for label, _, _ in conf_buckets
    ]

    north_star_met = overall_pct4 >= NORTH_STAR_PCT

    out_doc: dict[str, Any] = {
        "meta": {
            "title": "LANDED — Classification Accuracy Evaluation",
            "product_count": total,
            "fixture_path": str(fixture_path),
            "fixture_label": fix_label,
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "api_base": base_url.rstrip("/"),
            "north_star_threshold_pct": NORTH_STAR_PCT,
        },
        "summary": {
            "overall_hs4": {"correct": correct4, "total": total, "pct": round(overall_pct4, 1)},
            "overall_hs6": {
                "correct": correct6,
                "total": len(with6),
                "pct": round(overall_pct6, 1) if overall_pct6 is not None else None,
            },
            "by_difficulty": by_difficulty_out,
            "by_product_category": by_category_out,
            "failure_patterns_top5": [{"pattern": k, "count": v} for k, v in failure_patterns_top5],
            "confidence_calibration": cal_out,
            "north_star_met": north_star_met,
        },
        "results": results,
    }
    return out_doc


def print_report(doc: dict[str, Any]) -> None:
    meta = doc["meta"]
    summary = doc["summary"]
    results = doc["results"]
    ts = meta.get("generated_at", "")
    if ts:
        try:
            ts = ts.replace("+00:00", " UTC")
        except Exception:
            pass

    print()
    print("=" * 80)
    print("  LANDED — Classification Accuracy Evaluation")
    print(f"  {meta.get('product_count', 50)} items | {meta.get('fixture_label', '')} | {ts}")
    print("=" * 80)
    print()
    print(f"  {'#':<14} {'Product':<36} {'Exp4':<8} {'Got4':<8} {'M4':<5} {'Conf':<8} {'Time':<6}")
    print(f"  {'-' * 14} {'-' * 36} {'-' * 8} {'-' * 8} {'-' * 5} {'-' * 8} {'-' * 6}")

    for row in results:
        mark = "✅" if row["match4"] else "❌"
        title = truncate(str(row["title"]), 36)
        exp = row.get("expected_hs4") or "—"
        got = row.get("got_hs4") or "—"
        conf_pct = f"{int(round(float(row.get('confidence') or 0) * 100))}%"
        tsec = f"{float(row.get('seconds') or 0):.1f}s"
        rid = str(row.get("id", ""))[:14]
        print(f"  {rid:<14} {title:<36} {exp:<8} {got:<8} {mark:<5} {conf_pct:<8} {tsec:<6}")

    print()
    print("=" * 80)
    print("  RESULTS SUMMARY")
    print("=" * 80)
    o4 = summary["overall_hs4"]
    print(f"  HS4 overall:  {o4['correct']}/{o4['total']}  ({o4['pct']}%)")
    o6 = summary["overall_hs6"]
    if o6.get("total"):
        p6 = o6.get("pct")
        print(f"  HS6 overall:  {o6['correct']}/{o6['total']}  ({p6}%) [rows with 6-digit expected only]")
    print()
    by_cat = summary.get("by_product_category") or {}
    if by_cat:
        print("  By product_category (HS4)")
        for ck, b in sorted(by_cat.items()):
            print(f"    {ck:<28} {b['correct4']}/{b['total']}  ({b['pct4']}%)")

    print()
    for tier in ("easy", "medium", "hard"):
        if tier not in summary["by_difficulty"]:
            continue
        b = summary["by_difficulty"][tier]
        print(f"  Difficulty {tier.capitalize():<8}  {b['correct']}/{b['total']}  ({b['pct']}%)")

    fps = summary.get("failure_patterns_top5") or []
    if fps:
        print()
        print("  Top failure patterns (HS4 expected vs got):")
        for fp in fps:
            print(f"    {fp['pattern']}: {fp['count']}")

    cal = summary.get("confidence_calibration") or []
    if cal:
        print()
        print("  Confidence calibration (HS4 accuracy per predicted-confidence bucket):")
        for c in cal:
            pct = c.get("pct")
            pct_s = f"{pct}%" if pct is not None else "n/a"
            print(f"    {c['bucket']:<12} {c['correct']}/{c['total']} ({pct_s})")

    print()
    if summary["north_star_met"]:
        print(f"  🎯 PASS — North Star target met (≥{meta.get('north_star_threshold_pct', 80)}% at 4-digit level)")
    else:
        print(f"  ⛔ BELOW — North Star target (need ≥{meta.get('north_star_threshold_pct', 80)}% at 4-digit level)")

    mis = [r for r in results if not r["match4"]]
    if mis:
        print()
        print("  MISCLASSIFIED:")
        print("  " + "-" * 70)
        for r in mis:
            print(f"  {r['id']}. {truncate(str(r['title']), 66)}")
            print(
                f"     Expected: {r['expected_hs4']} | Got: {r['got_hs4'] or '—'} | "
                f"Confidence: {int(round(float(r['confidence'] or 0) * 100))}%"
            )
            if r.get("notes"):
                print(f"     Note: {r['notes']}")
            if r.get("http_error"):
                print(f"     HTTP/parse: {r['http_error']}")
    print()
    print("=" * 80)


def main() -> None:
    ap = argparse.ArgumentParser(description="HS classification accuracy eval against Landed API")
    ap.add_argument(
        "--base-url",
        default="http://127.0.0.1:8000",
        help="API origin (default: http://127.0.0.1:8000)",
    )
    ap.add_argument(
        "--timeout",
        type=float,
        default=300.0,
        help="Per-request timeout seconds (default: 300)",
    )
    ap.add_argument(
        "--fixture",
        type=Path,
        default=None,
        help="Eval JSON (default: tests/fixtures/eval_products_50.json). "
        "Supports CBIC rows: product_description, hs_code_ruled, ruling_id.",
    )
    ap.add_argument(
        "-o",
        "--output",
        type=Path,
        default=OUTPUT_PATH,
        help=f"JSON output path (default: {OUTPUT_PATH})",
    )
    ap.add_argument(
        "--no-progress",
        action="store_true",
        help="Disable live progress bar (cleaner for logs)",
    )
    ap.add_argument(
        "--request-delay",
        type=float,
        default=1.0,
        help=(
            "Seconds to sleep after each API request (before the next product). "
            "Default 1.0 to reduce Anthropic rate limiting during eval; use 0 to disable."
        ),
    )
    args = ap.parse_args()

    fixture = args.fixture if args.fixture is not None else FIXTURE_PATH

    doc = run_evaluation(
        args.base_url,
        args.timeout,
        fixture,
        show_progress=not args.no_progress,
        request_delay_sec=max(0.0, float(args.request_delay)),
    )
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(doc, ensure_ascii=False, indent=2), encoding="utf-8")
    print_report(doc)
    print(f"  Full results written to: {args.output}")
    print()


if __name__ == "__main__":
    main()
