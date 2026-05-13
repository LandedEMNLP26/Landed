#!/usr/bin/env python3
"""
Experiment 1: Download ATLAS dataset, filter India-origin rulings, output fixture.

Usage:
    pip install datasets
    python scripts/fetch_atlas_india_items.py --output data/eval/benchmark_atlas_india_origin.json

Output format is compatible with run_benchmark.py.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

INDIA_PATTERNS = [
    r"\bfrom India\b",
    r"\bIndia origin\b",
    r"\bproduct of India\b",
    r"\bmanufactured in India\b",
    r"\bmade in India\b",
    r"\bIndian origin\b",
    r"\bcountry of origin.{0,20}India\b",
    r"\bIndia\b.{0,30}\borigin\b",
]

def extract_hs_code(text: str) -> str | None:
    """Extract first HTS code from assistant response."""
    # CBP HTS codes look like: 1234.56.78.90 or 1234.56
    match = re.search(r'\b(\d{4})\.\d{2}', text)
    if match:
        return match.group(1)
    # Fallback: bare 4-digit code
    match = re.search(r'\b(\d{4})\b', text)
    if match:
        return match.group(1)
    return None

def extract_hs_full(text: str) -> str | None:
    match = re.search(r'\b(\d{4}\.\d{2}(?:\.\d{2,4})?)', text)
    return match.group(1) if match else None

def is_india_origin(content: str) -> bool:
    for pattern in INDIA_PATTERNS:
        if re.search(pattern, content, re.IGNORECASE):
            return True
    return False

def infer_category(title: str) -> str:
    title_lower = title.lower()
    if any(w in title_lower for w in ["textile", "fabric", "cotton", "silk", "wool", "yarn", "woven", "knit", "garment", "apparel", "shirt", "pant", "dress", "saree", "dhoti", "dupatta"]):
        return "textile"
    if any(w in title_lower for w in ["jewelry", "jewellery", "ring", "necklace", "bracelet", "earring", "pendant", "kundan", "meenakari"]):
        return "jewelry"
    if any(w in title_lower for w in ["food", "spice", "rice", "wheat", "flour", "oil", "masala", "tea", "coffee", "pickle", "chutney", "papad"]):
        return "food_spice"
    if any(w in title_lower for w in ["cosmetic", "skin", "cream", "lotion", "shampoo", "soap", "perfume", "beauty"]):
        return "cosmetic"
    if any(w in title_lower for w in ["wood", "furniture", "bamboo", "cane", "rattan"]):
        return "wood_craft"
    if any(w in title_lower for w in ["ceramic", "pottery", "terracotta", "clay", "porcelain"]):
        return "ceramic"
    if any(w in title_lower for w in ["bag", "handbag", "purse", "leather", "wallet"]):
        return "bag"
    if any(w in title_lower for w in ["toy", "game", "doll", "puzzle"]):
        return "toy"
    return "general"

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", default="data/eval/benchmark_atlas_india_origin.json")
    parser.add_argument("--max-items", type=int, default=0, help="0 = no limit")
    parser.add_argument("--splits", default="train,validation,test", help="Dataset splits to search")
    args = parser.parse_args()

    try:
        from datasets import load_dataset
    except ImportError:
        print("ERROR: Run `pip install datasets` first.")
        sys.exit(1)

    print("Downloading ATLAS dataset from HuggingFace (flexifyai/cross_rulings_hts_dataset_for_tariffs)...")
    print("This may take a few minutes on first download (~500MB).")

    dataset = load_dataset("flexifyai/cross_rulings_hts_dataset_for_tariffs")

    results = []
    splits = [s.strip() for s in args.splits.split(",")]

    for split in splits:
        if split not in dataset:
            print(f"  Split '{split}' not found, skipping.")
            continue
        print(f"  Scanning {split} split ({len(dataset[split])} rows)...")

        for i, row in enumerate(dataset[split]):
            messages = row.get("messages", [])
            if len(messages) < 2:
                continue

            user_content = messages[0].get("content", "")
            assistant_content = messages[1].get("content", "")

            if not is_india_origin(user_content):
                continue

            hs4 = extract_hs_code(assistant_content)
            hs_full = extract_hs_full(assistant_content)
            if not hs4:
                continue

            # Extract a clean title (first sentence of user content)
            title = user_content.strip().split("\n")[0][:200]
            if len(title) < 10:
                title = user_content.strip()[:200]

            item = {
                "id": f"atlas_{split}_{i:05d}",
                "title": title,
                "tier": "atlas_india_origin",
                "category": infer_category(title),
                "india_specificity": "medium",  # conservative default
                "expected_hs4": hs4,
                "expected_hs_full": hs_full,
                "country": "US",
                "source": f"ATLAS/{split}/row_{i}",
                "notes": f"ATLAS CBP CROSS ruling, India-origin"
            }
            results.append(item)

            if args.max_items and len(results) >= args.max_items:
                break

        print(f"  Found {len([r for r in results if f'atlas_{split}' in r['id']])} India-origin items in {split}.")

    print(f"\nTotal India-origin items found: {len(results)}")

    out_path = Path(args.output)
    out_path.parent.mkdir(parents=True, exist_ok=True)

    fixture = {
        "description": "ATLAS CBP CROSS rulings filtered to India-origin goods",
        "source": "flexifyai/cross_rulings_hts_dataset_for_tariffs (Apache 2.0)",
        "filter": "content mentions India origin",
        "total": len(results),
        "items": results
    }

    with open(out_path, "w") as f:
        json.dump(fixture, f, indent=2)

    print(f"Saved to {out_path}")
    print("\nNext step:")
    print(f"  python scripts/run_benchmark.py --fixture {out_path} --system landed --output data/eval/results_atlas_india_landed.json")


if __name__ == "__main__":
    main()
