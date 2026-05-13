#!/usr/bin/env python3
"""Filter Seair ground truth → real_products_clean.json; rebuild eval_segment_*_v2.json."""

from __future__ import annotations

import json
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "data/ground_truth/real_products.json"
OUT = ROOT / "data/ground_truth/real_products_clean.json"
FIX_DIR = ROOT / "tests/fixtures"
SYN = FIX_DIR / "eval_products_50.json"

FOOD_PREFIXES = ("09", "15", "20", "21", "22")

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

CAT_FIXSEG = {
    "garments": "garments",
    "food_spice": "food",
    "handicraft": "handicraft",
    "jewellery": "jewellery",
    "leather": "leather",
    "cosmetic": "cosmetic",
}


def keep_food_row(hs: str) -> bool:
    h = "".join(c for c in hs if c.isdigit())
    if len(h) < 2:
        return False
    return any(h.startswith(p) for p in FOOD_PREFIXES)


def keep_handicraft_row(hs: str) -> tuple[bool, bool]:
    """(keep, ambiguous_7419)"""
    h = "".join(c for c in hs if c.isdigit())
    if h.startswith("7419"):
        return True, True
    for p in ("44", "69", "83", "97"):
        if h.startswith(p):
            return True, False
    return False, False


def clean_records(rows: list[dict]) -> list[dict]:
    out: list[dict] = []
    for r in rows:
        cat = str(r.get("category") or "")
        hs = str(r.get("hs_code") or "")
        if cat == "food_spice":
            if not keep_food_row(hs):
                continue
            row = dict(r)
            row.pop("tariff_ambiguous", None)
            out.append(row)
            continue
        if cat == "handicraft":
            ok, amb = keep_handicraft_row(hs)
            if not ok:
                continue
            row = dict(r)
            if amb:
                row["tariff_ambiguous"] = True
            else:
                row.pop("tariff_ambiguous", None)
            out.append(row)
            continue
        row = dict(r)
        row.pop("tariff_ambiguous", None)
        out.append(row)
    return out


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
    notes = "seair.co.in export declaration"
    if row.get("tariff_ambiguous"):
        notes += "; tariff ambiguous (7419 vs 8306)"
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
        "notes": notes,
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
        print(f"  {path.name}: {len(buckets[seg])} rows")


def main() -> None:
    raw = json.loads(SRC.read_text(encoding="utf-8"))
    cleaned = clean_records(raw)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(cleaned, indent=2, ensure_ascii=False), encoding="utf-8")

    print("THING 1 — real_products_clean.json")
    print(f"  Source rows: {len(raw)} → Cleaned: {len(cleaned)} (removed {len(raw) - len(cleaned)})")
    cats = Counter(d.get("category") for d in cleaned)
    amb = sum(1 for d in cleaned if d.get("tariff_ambiguous"))
    print("  Per segment (category):")
    for k in sorted(cats):
        print(f"    {k}: {cats[k]}")
    print(f"  Handicraft rows flagged tariff_ambiguous (7419): {amb}")

    print("\nTHING 2 — v2 fixtures (from clean ground truth)")
    build_v2_fixtures(cleaned)
    print("Done.")


if __name__ == "__main__":
    main()
