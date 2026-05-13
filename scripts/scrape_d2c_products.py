#!/usr/bin/env python3
"""Scrape real Indian D2C product pages and run them through the Landed pipeline.

Reads URLs from data/eval/d2c_product_urls.txt (or --urls-file).
Extracts title + description using existing url_scrape.py infrastructure.
Calls the Landed API for each product.
Saves results to docs/benchmark/d2c_live_results.json.

Then the same results file can be used as input to compare_live_d2c.py,
which adds competitor (Zonos, GPT-4o) results for a publishable comparison.

Usage:
  python3 scripts/scrape_d2c_products.py
  python3 scripts/scrape_d2c_products.py --urls-file data/eval/d2c_product_urls.txt
  python3 scripts/scrape_d2c_products.py --limit 10   # quick test
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.url_scrape import extract_product_from_url

URLS_FILE = ROOT / "data" / "eval" / "d2c_product_urls.txt"
OUTPUT = ROOT / "docs" / "benchmark" / "d2c_live_results.json"

# Price patterns for INR
PRICE_RE = re.compile(r"(?:₹|Rs\.?|INR)\s*([\d,]+(?:\.\d+)?)", re.IGNORECASE)


def parse_urls_file(path: Path) -> list[dict]:
    """Parse URL file. Lines: URL | category | brand  (# lines = comments)."""
    entries = []
    for line in path.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        parts = [p.strip() for p in line.split("|")]
        url = parts[0]
        category = parts[1] if len(parts) > 1 else "unknown"
        brand = parts[2] if len(parts) > 2 else "unknown"
        entries.append({"url": url, "category": category, "brand": brand})
    return entries


def call_landed(
    base_url: str,
    title: str,
    description: str,
    price_inr: float,
    destination: str,
    timeout: float = 90,
) -> dict:
    """Call Landed /api/v1/landed-cost endpoint."""
    payload = {
        "product_title": title,
        "product_description": description or None,
        "price_inr": price_inr,
        "destination_country": destination,
    }
    with httpx.Client(timeout=timeout) as client:
        resp = client.post(f"{base_url.rstrip('/')}/api/v1/landed-cost", json=payload)
        resp.raise_for_status()
        return resp.json()


def run(
    entries: list[dict],
    base_url: str,
    destination: str,
    default_price: float,
    delay: float,
) -> list[dict]:
    results = []
    total = len(entries)

    for i, entry in enumerate(entries, 1):
        url = entry["url"]
        category = entry.get("category", "unknown")
        brand = entry.get("brand", "unknown")

        print(f"\n[{i:>2}/{total}] {brand} / {category}")
        print(f"  URL: {url[:80]}")

        # Step 1: Scrape product page
        t0 = time.time()
        try:
            title, description, used_fallback = extract_product_from_url(url, timeout=20)
        except Exception as exc:
            print(f"  ⚠ Scrape error: {exc}")
            results.append({
                "url": url, "brand": brand, "category": category,
                "title": "", "description": "", "scrape_error": str(exc),
                "landed": None,
            })
            continue

        scrape_time = time.time() - t0
        flag = " [URL fallback]" if used_fallback else ""
        print(f"  Title: {title[:70]}{flag}")
        print(f"  Desc:  {(description or '')[:100]}...")
        print(f"  Scraped in {scrape_time:.1f}s")

        if not title or title == "product":
            print("  ⚠ Could not extract title — skipping")
            results.append({
                "url": url, "brand": brand, "category": category,
                "title": title, "description": description,
                "scrape_error": "could not extract meaningful title",
                "landed": None,
            })
            if delay > 0:
                time.sleep(delay)
            continue

        # Step 2: Call Landed API
        t1 = time.time()
        landed_result = None
        landed_error = None
        try:
            landed_result = call_landed(
                base_url, title, description, default_price, destination
            )
            api_time = time.time() - t1
            hs = landed_result.get("hs_code", "?")
            conf = landed_result.get("classification_confidence", 0)
            label = landed_result.get("confidence_label", "")
            print(f"  Landed → HS {hs}  conf={int(conf*100)}%  [{label}]  ({api_time:.1f}s)")
        except Exception as exc:
            landed_error = str(exc)
            print(f"  ✗ Landed API error: {exc}")

        results.append({
            "url": url,
            "brand": brand,
            "category": category,
            "title": title,
            "description": description,
            "used_url_fallback": used_fallback,
            "scrape_error": None,
            "landed": landed_result,
            "landed_error": landed_error,
            # Slots for competitor results (filled manually or by other scripts)
            "zonos": None,
            "gpt4o": None,
        })

        if delay > 0 and i < total:
            time.sleep(delay)

    return results


def print_summary(results: list[dict]) -> None:
    print(f"\n{'='*70}")
    print(f"  LIVE D2C BENCHMARK — {len(results)} products")
    print(f"{'='*70}")
    print(f"\n  {'Brand':<15} {'Category':<15} {'Title':<35} {'HS Code':<10} {'Conf'}")
    print(f"  {'-'*15} {'-'*15} {'-'*35} {'-'*10} {'-'*6}")

    for r in results:
        l = r.get("landed") or {}
        hs = l.get("hs_code") or r.get("landed_error") or "ERROR"
        conf = l.get("classification_confidence")
        conf_str = f"{int(conf*100)}%" if conf is not None else "—"
        title = r["title"][:35] if r["title"] else "(no title)"
        print(f"  {r['brand']:<15} {r['category']:<15} {title:<35} {hs:<10} {conf_str}")

    landed_ok = [r for r in results if r.get("landed")]
    if landed_ok:
        confs = [r["landed"]["classification_confidence"] for r in landed_ok]
        high_conf = sum(1 for c in confs if c >= 0.85)
        avg_conf = sum(confs) / len(confs)
        print(f"\n  Landed: {len(landed_ok)}/{len(results)} successful")
        print(f"  Average confidence: {avg_conf:.1%}")
        print(f"  HIGH confidence (≥85%): {high_conf}/{len(landed_ok)} ({100*high_conf//len(landed_ok)}%)")

    print()


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--urls-file", type=Path, default=URLS_FILE)
    ap.add_argument("--base-url", default="http://127.0.0.1:8080")
    ap.add_argument("--destination", default="US", help="Destination country code (default: US)")
    ap.add_argument("--price", type=float, default=2000.0, help="Default price INR if not on page")
    ap.add_argument("--delay", type=float, default=2.0, help="Seconds between requests")
    ap.add_argument("--limit", type=int, default=0, help="Only process first N URLs (0=all)")
    ap.add_argument("-o", "--output", type=Path, default=OUTPUT)
    args = ap.parse_args()

    if not args.urls_file.exists():
        print(f"ERROR: URLs file not found: {args.urls_file}")
        sys.exit(1)

    entries = parse_urls_file(args.urls_file)
    if not entries:
        print("No URLs found in file.")
        sys.exit(1)

    if args.limit > 0:
        entries = entries[:args.limit]

    print(f"\n{'='*70}")
    print(f"  Live D2C Benchmark  |  {len(entries)} products  |  → {args.destination}")
    print(f"  Landed: {args.base_url}")
    print(f"{'='*70}")

    results = run(entries, args.base_url, args.destination, args.price, args.delay)

    args.output.parent.mkdir(parents=True, exist_ok=True)
    doc = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "destination": args.destination,
        "base_url": args.base_url,
        "product_count": len(results),
        "results": results,
    }
    args.output.write_text(json.dumps(doc, ensure_ascii=False, indent=2))

    print_summary(results)
    print(f"  Saved to: {args.output}")
    print(f"\n  Next: add competitor results with scripts/compare_live_d2c.py")
    print(f"{'='*70}\n")


if __name__ == "__main__":
    main()
