#!/usr/bin/env python3
"""Fetch US CBP (Customs and Border Protection) advance rulings from rulings.cbp.gov.

CBP CROSS (Customs Rulings Online Search System) is public.
This script fetches rulings and extracts product description + HS code,
building a US benchmark dataset comparable to the Judy 2024 arxiv paper.

Output: data/eval/benchmark_us_cbp.json

Usage:
  python3 scripts/fetch_cbp_rulings.py
  python3 scripts/fetch_cbp_rulings.py --limit 100 --output data/eval/benchmark_us_cbp.json
"""
from __future__ import annotations

import argparse
import json
import re
import time
from pathlib import Path
from typing import Any

import httpx

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUTPUT = ROOT / "data" / "eval" / "benchmark_us_cbp.json"

# CBP CROSS search endpoint — returns JSON with ruling metadata
CBP_SEARCH_URL = "https://rulings.cbp.gov/api/search"
CBP_RULING_URL = "https://rulings.cbp.gov/api/ruling/{ruling_number}"

# Product categories to search — chosen to be comparable to the paper's dataset
# and to include products relevant to Indian exports
SEARCH_QUERIES = [
    ("jewelry precious metal", "jewelry"),
    ("imitation jewelry brass", "jewelry"),
    ("textile fabric woven", "textile"),
    ("clothing garment apparel", "clothing"),
    ("food snack biscuit", "food"),
    ("essential oil", "cosmetic"),
    ("wooden article decorative", "wood_craft"),
    ("ceramic porcelain decorative", "ceramic"),
    ("leather bag handbag", "bag"),
    ("toy wooden plastic", "toy"),
    ("incense sticks", "personal_care"),
    ("spice dried herb", "food_spice"),
    ("coconut oil vegetable fat", "food_oil"),
    ("cotton fabric woven", "textile"),
    ("silk fabric woven", "textile"),
]

# HS code regex — matches 4-10 digit codes in various formats
HS_PATTERN = re.compile(
    r'\b(?:HS|HTS|HSN|subheading|heading|classified under|classifiable under)'
    r'\s*(?:code\s*)?(?:number\s*)?'
    r'(\d{4}[\.\s]\d{2}(?:[\.\s]\d{2,4})?|\d{6,10})'
    r'|\b(\d{4}\.\d{2}(?:\.\d{2,4})?)\b',
    re.IGNORECASE
)


def extract_hs_from_text(text: str) -> str | None:
    """Extract the most specific HS code from ruling text."""
    matches = HS_PATTERN.findall(text)
    codes = []
    for m in matches:
        raw = (m[0] or m[1]).strip().replace(" ", "")
        digits = re.sub(r'[^\d]', '', raw)
        if 6 <= len(digits) <= 10:
            # Format as XXXX.XX
            code = f"{digits[:4]}.{digits[4:6]}"
            if len(digits) >= 8:
                code += f".{digits[6:8]}"
            codes.append(code)
    # Return the most common code (majority vote)
    if not codes:
        return None
    from collections import Counter
    return Counter(codes).most_common(1)[0][0]


def fetch_rulings_page(query: str, page: int = 1, page_size: int = 20) -> dict:
    """Fetch a page of rulings matching the query."""
    client = httpx.Client(timeout=30, follow_redirects=True)
    try:
        resp = client.get(
            CBP_SEARCH_URL,
            params={
                "term": query,
                "pageSize": page_size,
                "page": page,
            },
            headers={"Accept": "application/json"},
        )
        if resp.status_code == 200:
            return resp.json()
    except Exception as e:
        print(f"    Search error: {e}")
    finally:
        client.close()
    return {}


def fetch_ruling_detail(ruling_number: str) -> dict:
    """Fetch full ruling detail including text."""
    client = httpx.Client(timeout=30, follow_redirects=True)
    try:
        resp = client.get(
            CBP_RULING_URL.format(ruling_number=ruling_number),
            headers={"Accept": "application/json"},
        )
        if resp.status_code == 200:
            return resp.json()
    except Exception as e:
        print(f"    Ruling fetch error for {ruling_number}: {e}")
    finally:
        client.close()
    return {}


def clean_description(text: str) -> str:
    """Extract a clean product description from ruling text."""
    if not text:
        return ""
    # Take first 500 chars, strip legal boilerplate
    text = text[:1000].strip()
    # Remove common boilerplate starts
    for prefix in [
        "Dear", "DEPARTMENT OF THE TREASURY", "U.S. CUSTOMS", "CUSTOMS SERVICE",
        "This is in response", "You have requested", "In your letter"
    ]:
        if text.upper().startswith(prefix.upper()):
            # Try to find the actual product description after the intro
            lines = text.split("\n")
            for i, line in enumerate(lines[2:], 2):
                if len(line.strip()) > 30 and not any(
                    line.strip().upper().startswith(p.upper())
                    for p in ["Dear", "This is", "You have", "In your", "We have"]
                ):
                    text = " ".join(lines[i:i+3])
                    break
    return text[:400].strip()


def parse_ruling(data: dict, category: str) -> dict[str, Any] | None:
    """Parse a CBP ruling response into benchmark format."""
    ruling_num = str(data.get("rulingNumber") or data.get("id") or "").strip()
    if not ruling_num:
        return None

    title = str(data.get("subject") or data.get("title") or "").strip()[:200]

    # tariffs is a list of HTS codes like ["7113.11.2000", "7113.19.5000"]
    tariffs: list[str] = data.get("tariffs") or []
    hts_code = ""
    if tariffs:
        # Use the first classification code
        hts_code = str(tariffs[0]).strip()
    if not hts_code:
        ruling_text = str(data.get("rulingText") or data.get("text") or "").strip()
        hts_code = extract_hs_from_text(ruling_text) or ""

    if not title or not hts_code:
        return None

    # Only keep "Classification" rulings with a clear tariff code
    cats = data.get("categories") or ""
    if isinstance(cats, list):
        cats = " ".join(cats)
    if "classification" not in str(cats).lower():
        return None

    digits = re.sub(r'[^\d]', '', hts_code)
    if len(digits) < 4:
        return None

    expected_hs4 = digits[:4]
    expected_hs6 = digits[:6] if len(digits) >= 6 else ""
    # Format nicely
    expected_hs_full = f"{digits[:4]}.{digits[4:6]}" if len(digits) >= 6 else digits[:4]

    ruling_text = str(data.get("rulingText") or data.get("text") or "").strip()
    description = clean_description(ruling_text) or title

    return {
        "id": f"cbp_{ruling_num}",
        "title": title,
        "description": description,
        "source_ruling": ruling_num,
        "expected_hs4": expected_hs4,
        "expected_hs6": expected_hs6,
        "expected_hs_full": expected_hs_full,
        "tier": "us_cbp",
        "category": category,
        "india_specificity": "low",
        "notes": f"CBP ruling {ruling_num}",
    }


def build_us_benchmark(limit: int = 50, delay: float = 0.5) -> list[dict]:
    results: list[dict] = []
    seen_titles: set[str] = set()
    ruling_ids_fetched: set[str] = set()

    for query, category in SEARCH_QUERIES:
        if len(results) >= limit:
            break

        print(f"  Searching: '{query}' [{category}]")
        page_data = fetch_rulings_page(query, page=1, page_size=10)

        # Handle both list and dict response formats
        items = []
        if isinstance(page_data, list):
            items = page_data
        elif isinstance(page_data, dict):
            items = (
                page_data.get("results")
                or page_data.get("rulings")
                or page_data.get("data")
                or []
            )

        print(f"    Got {len(items)} results")

        for item in items:
            if len(results) >= limit:
                break
            if not isinstance(item, dict):
                continue

            ruling_num = str(item.get("rulingNumber") or item.get("id") or "").strip()
            if not ruling_num or ruling_num in ruling_ids_fetched:
                continue
            ruling_ids_fetched.add(ruling_num)

            # Try to parse from search result first
            parsed = parse_ruling(item, category)
            if not parsed:
                # Fetch full detail
                time.sleep(delay)
                detail = fetch_ruling_detail(ruling_num)
                if detail:
                    merged = {**item, **detail}
                    parsed = parse_ruling(merged, category)

            if not parsed:
                continue

            # Deduplicate by title
            title_key = parsed["title"].lower()[:60]
            if title_key in seen_titles:
                continue
            seen_titles.add(title_key)

            results.append(parsed)
            print(f"    ✓ {parsed['id']}: {parsed['title'][:60]} → {parsed['expected_hs4']}")
            time.sleep(delay)

    return results


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=50)
    ap.add_argument("--delay", type=float, default=0.8)
    ap.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    args = ap.parse_args()

    print(f"\n{'='*60}")
    print(f"  Fetching CBP rulings (limit={args.limit})")
    print(f"{'='*60}\n")

    rulings = build_us_benchmark(limit=args.limit, delay=args.delay)

    if not rulings:
        print("No rulings fetched. The CBP CROSS API may have changed.")
        print("Manual alternative: download from https://rulings.cbp.gov/search")
        return

    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(rulings, ensure_ascii=False, indent=2))

    print(f"\n  Fetched {len(rulings)} rulings → {args.output}")
    print(f"  Run benchmark: python3 scripts/run_benchmark.py --fixture {args.output}")


if __name__ == "__main__":
    main()
