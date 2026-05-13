#!/usr/bin/env python3
"""Fetch Seair export rows, update real_products.json, build eval_segment_*_v2.json fixtures."""

from __future__ import annotations

import json
import re
import sys
from collections import Counter
from pathlib import Path

import requests
from bs4 import BeautifulSoup

ROOT = Path(__file__).resolve().parents[1]
GROUND = ROOT / "data/ground_truth/real_products.json"
FIX_DIR = ROOT / "tests/fixtures"
SYN = FIX_DIR / "eval_products_50.json"

URLS: list[tuple[str, str]] = [
    ("https://www.seair.co.in/silver-jewellery-export-data.aspx", "jewellery"),
    ("https://www.seair.co.in/imitation-jewellery-export-data.aspx", "jewellery"),
    ("https://www.seair.co.in/leather-bag-export-data.aspx", "leather"),
    ("https://www.seair.co.in/leather-footwear-export-data.aspx", "leather"),
    ("https://www.seair.co.in/brass-handicraft-export-data.aspx", "handicraft"),
    ("https://www.seair.co.in/wooden-handicraft-export-data.aspx", "handicraft"),
    ("https://www.seair.co.in/cotton-kurta-export-data.aspx", "garments"),
    ("https://www.seair.co.in/silk-saree-export-data.aspx", "garments"),
]

HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; LandedGroundTruth/1.0)"}

# Synthetic eval_products_50 id → segment (matches prior segmentation).
SEG_BY_SYN_ID: dict[int, str] = {}
for ids, seg in [
    ({1, 5, 6, 12, 15, 22, 31, 37, 41}, "garments"),
    ({2, 21, 23, 46, 50}, "jewellery"),
    ({3, 13, 17, 20, 27, 36, 40}, "food"),
    ({4, 10, 11, 14, 16, 18, 19, 24, 25, 26, 29, 30, 32, 33, 35, 38, 39, 42, 45, 48, 49}, "handicraft"),
    ({8, 28, 34, 43}, "leather"),
    ({7, 9, 44, 47}, "cosmetic"),
]:
    for i in ids:
        SEG_BY_SYN_ID[i] = seg

FILE_SEG = {
    "garments": "eval_segment_garments_v2.json",
    "food": "eval_segment_food_v2.json",
    "handicraft": "eval_segment_handicraft_v2.json",
    "jewellery": "eval_segment_jewellery_v2.json",
    "leather": "eval_segment_leather_v2.json",
    "cosmetic": "eval_segment_cosmetic_v2.json",
}

# real_products category → fixture segment key
CAT_FIXSEG = {
    "garments": "garments",
    "food_spice": "food",
    "handicraft": "handicraft",
    "jewellery": "jewellery",
    "leather": "leather",
    "cosmetic": "cosmetic",
}


def extract_rows(html: str) -> list[tuple[str, str]]:
    """Return (8-digit CTH, description) per table row."""
    soup = BeautifulSoup(html, "html.parser")
    out: list[tuple[str, str]] = []
    for tr in soup.find_all("tr"):
        cth_td = tr.find("td", attrs={"data-label": "CTH"})
        item_td = tr.find("td", attrs={"data-label": "Item Description"})
        if not cth_td or not item_td:
            continue
        link = cth_td.find("a")
        raw_cth = link.get_text() if link else cth_td.get_text()
        digits = "".join(c for c in raw_cth if c.isdigit())
        if len(digits) < 8:
            continue
        code8 = digits[:8]
        desc = " ".join(item_td.get_text().split())
        if not desc:
            continue
        out.append((code8, desc))
    return out


def fetch_seair() -> list[dict]:
    records: list[dict] = []
    for url, category in URLS:
        try:
            r = requests.get(url, headers=HEADERS, timeout=30)
            r.raise_for_status()
        except Exception as e:
            print(f"WARN fetch failed {url}: {e}", file=sys.stderr)
            continue
        pairs = extract_rows(r.text)
        print(f"  {url}: {len(pairs)} rows")
        for code8, desc in pairs:
            h6 = code8[:6]
            records.append(
                {
                    "product_title": desc[:200],
                    "product_description": desc,
                    "hs_code": h6,
                    "hs_code_full": f"{h6[:4]}.{h6[4:6]}",
                    "category": category,
                    "source": "seair.co.in",
                    "source_url": url,
                    "language_style": "formal",
                }
            )
    return records


def merge_ground_truth(new_rows: list[dict]) -> list[dict]:
    existing = json.loads(GROUND.read_text(encoding="utf-8"))
    seen = {(str(r["hs_code"]), str(r["product_description"]).strip().lower()) for r in existing}
    added = 0
    for row in new_rows:
        key = (str(row["hs_code"]), str(row["product_description"]).strip().lower())
        if key in seen:
            continue
        seen.add(key)
        existing.append(row)
        added += 1
    GROUND.parent.mkdir(parents=True, exist_ok=True)
    GROUND.write_text(json.dumps(existing, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"Ground truth: +{added} new rows → total {len(existing)}")
    cats = Counter(r.get("category") for r in existing)
    for k in sorted(cats):
        print(f"  {k}: {cats[k]}")
    return existing


def syn_to_v2_row(p: dict, segment: str) -> dict:
    return {
        "id": p["id"],
        "title": p["title"],
        "description": p["description"],
        "material": p.get("material"),
        "weight": p.get("weight"),
        "price": p["price"],
        "country": p["country"],
        "expected_hs4": p["expected_hs4"],
        "expected_hs6": str(p.get("expected_hs6") or ""),
        "product_category": segment,
        "difficulty": p.get("difficulty", "medium"),
        "notes": p.get("notes", ""),
    }


def seair_to_v2_row(row: dict, vid: int) -> dict:
    h6 = str(row["hs_code"])
    h4 = h6[:4] if len(h6) >= 4 else h6
    desc = str(row["product_description"]).strip()
    title = str(row.get("product_title") or desc)[:120]
    seg = CAT_FIXSEG.get(str(row.get("category")), "unknown")
    return {
        "id": vid,
        "title": title,
        "description": desc,
        "material": None,
        "weight": 500,
        "price": 1500,
        "country": "US",
        "expected_hs4": h4,
        "expected_hs6": h6,
        "product_category": seg,
        "difficulty": "medium",
        "notes": "seair.co.in export declaration",
    }


def build_v2_fixtures(ground: list[dict]) -> None:
    synthetic = json.loads(SYN.read_text(encoding="utf-8"))
    buckets: dict[str, list[dict]] = {k: [] for k in FILE_SEG}

    for p in synthetic:
        sid = int(p["id"])
        seg = SEG_BY_SYN_ID.get(sid)
        if seg:
            buckets[seg].append(syn_to_v2_row(p, seg))

    next_id = 10_000
    for row in ground:
        seg = CAT_FIXSEG.get(str(row.get("category")))
        if not seg:
            continue
        buckets[seg].append(seair_to_v2_row(row, next_id))
        next_id += 1

    FIX_DIR.mkdir(parents=True, exist_ok=True)
    for seg, fname in FILE_SEG.items():
        path = FIX_DIR / fname
        path.write_text(
            json.dumps(buckets[seg], indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )
        print(f"Wrote {path.name}: {len(buckets[seg])} rows")


def main() -> None:
    print("THING 1: Fetch Seair…")
    new_rows = fetch_seair()
    ground = merge_ground_truth(new_rows)
    print("\nTHING 2: v2 fixtures…")
    build_v2_fixtures(ground)


if __name__ == "__main__":
    main()
