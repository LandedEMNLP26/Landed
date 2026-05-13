#!/usr/bin/env python3
"""Load ATLAS (HF or cached jsonl), infer country from user text, write per-country fixtures.

Normalized cache: ``data/eval/atlas_hf_cache/normalized_rows.jsonl`` (+ manifest).
Fixtures: ``data/eval/atlas_by_country/<ISO2>.json`` and ``ALL_COUNTRIES.json``.

Requires: pip install datasets
"""

from __future__ import annotations

import argparse
import json
import random
import re
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator

ROOT = Path(__file__).resolve().parents[1]
CACHE_DIR = ROOT / "data" / "eval" / "atlas_hf_cache"
JSONL_PATH = CACHE_DIR / "normalized_rows.jsonl"
MANIFEST_PATH = CACHE_DIR / "manifest.json"
BY_COUNTRY_DIR = ROOT / "data" / "eval" / "atlas_by_country"


def extract_hs_code(text: str) -> str | None:
    match = re.search(r"\b(\d{4})\.\d{2}", text)
    if match:
        return match.group(1)
    match = re.search(r"\b(\d{4})\b", text)
    if match:
        return match.group(1)
    return None


def extract_hs_full(text: str) -> str | None:
    match = re.search(r"\b(\d{4}\.\d{2}(?:\.\d{2,4})?)", text)
    return match.group(1) if match else None


def infer_category(title: str) -> str:
    title_lower = title.lower()
    if any(
        w in title_lower
        for w in [
            "textile",
            "fabric",
            "cotton",
            "silk",
            "wool",
            "yarn",
            "woven",
            "knit",
            "garment",
            "apparel",
            "shirt",
            "pant",
            "dress",
            "saree",
            "dhoti",
            "dupatta",
        ]
    ):
        return "textile"
    if any(
        w in title_lower
        for w in [
            "jewelry",
            "jewellery",
            "ring",
            "necklace",
            "bracelet",
            "earring",
            "pendant",
            "kundan",
            "meenakari",
        ]
    ):
        return "jewelry"
    if any(
        w in title_lower
        for w in [
            "food",
            "spice",
            "rice",
            "wheat",
            "flour",
            "oil",
            "masala",
            "tea",
            "coffee",
            "pickle",
            "chutney",
            "papad",
        ]
    ):
        return "food_spice"
    if any(
        w in title_lower
        for w in ["cosmetic", "skin", "cream", "lotion", "shampoo", "soap", "perfume", "beauty"]
    ):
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


# (iso2, slug for tier atlas_<slug>_origin, regex patterns) — first match wins; order matters.
_COUNTRY_RULES: list[tuple[str, str, list[str]]] = [
    (
        "KP",
        "north_korea",
        [r"\bfrom North Korea\b", r"\bNorth Korean origin\b", r"DPRK\b"],
    ),
    (
        "KR",
        "korea",
        [
            r"\bfrom (?:the )?Republic of Korea\b",
            r"\bfrom South Korea\b",
            r"\bSouth Korean origin\b",
            r"\bKorea, Republic of\b",
            r"\bROK origin\b",
        ],
    ),
    (
        "KR",
        "korea",
        [r"\bfrom Korea\b", r"\bKorean origin\b"],
    ),
    (
        "GB",
        "united_kingdom",
        [
            r"\bfrom (?:the )?United Kingdom\b",
            r"\bfrom Great Britain\b",
            r"\bBritish origin\b",
            r"\bUK origin\b",
            r"\bfrom England\b",
            r"\bEnglish origin\b",
        ],
    ),
    (
        "AE",
        "uae",
        [
            r"\bfrom (?:the )?United Arab Emirates\b",
            r"\bUAE origin\b",
            r"\bEmirati origin\b",
        ],
    ),
    (
        "CZ",
        "czech_republic",
        [r"\bfrom (?:the )?Czech Republic\b", r"\bCzech origin\b"],
    ),
    (
        "DO",
        "dominican_republic",
        [r"\bfrom (?:the )?Dominican Republic\b", r"\bDominican Republic origin\b"],
    ),
    ("CN", "china", [r"\bfrom (?:the )?(?:People'?s Republic of )?China\b", r"\bChinese origin\b", r"\bPRC origin\b"]),
    ("TW", "taiwan", [r"\bfrom Taiwan\b", r"\bTaiwan(?:ese)? origin\b", r"\bROC \(Taiwan\)\b"]),
    ("HK", "hong_kong", [r"\bfrom Hong Kong\b", r"\bHong Kong origin\b"]),
    ("MO", "macau", [r"\bfrom Macau\b", r"\bfrom Macao\b", r"\bMacanese origin\b"]),
    ("IN", "india", [r"\bfrom India\b", r"\bIndia origin\b", r"\bproduct of India\b", r"\bIndian origin\b", r"\bmade in India\b"]),
    ("JP", "japan", [r"\bfrom Japan\b", r"\bJapanese origin\b"]),
    ("VN", "vietnam", [r"\bfrom Vietnam\b", r"\bVietnamese origin\b"]),
    ("TH", "thailand", [r"\bfrom Thailand\b", r"\bThai origin\b"]),
    ("MY", "malaysia", [r"\bfrom Malaysia\b", r"\bMalaysian origin\b"]),
    ("ID", "indonesia", [r"\bfrom Indonesia\b", r"\bIndonesian origin\b"]),
    ("PH", "philippines", [r"\bfrom (?:the )?Philippines\b", r"\bPhilippine origin\b", r"\bFilipino origin\b"]),
    ("MX", "mexico", [r"\bfrom Mexico\b", r"\bMexican origin\b"]),
    ("CA", "canada", [r"\bfrom Canada\b", r"\bCanadian origin\b"]),
    ("BR", "brazil", [r"\bfrom Brazil\b", r"\bBrazilian origin\b"]),
    ("DE", "germany", [r"\bfrom Germany\b", r"\bGerman origin\b"]),
    ("FR", "france", [r"\bfrom France\b", r"\bFrench origin\b"]),
    ("IT", "italy", [r"\bfrom Italy\b", r"\bItalian origin\b"]),
    ("ES", "spain", [r"\bfrom Spain\b", r"\bSpanish origin\b"]),
    ("NL", "netherlands", [r"\bfrom (?:the )?Netherlands\b", r"\bDutch origin\b", r"\bfrom Holland\b"]),
    ("BE", "belgium", [r"\bfrom Belgium\b", r"\bBelgian origin\b"]),
    ("PL", "poland", [r"\bfrom Poland\b", r"\bPolish origin\b"]),
    ("TR", "turkey", [r"\bfrom Turkey\b", r"\bTurkish origin\b"]),
    ("BD", "bangladesh", [r"\bfrom Bangladesh\b", r"\bBangladeshi origin\b"]),
    ("PK", "pakistan", [r"\bfrom Pakistan\b", r"\bPakistani origin\b"]),
    ("LK", "sri_lanka", [r"\bfrom Sri Lanka\b", r"\bSri Lankan origin\b"]),
    ("IL", "israel", [r"\bfrom Israel\b", r"\bIsraeli origin\b"]),
    ("EG", "egypt", [r"\bfrom Egypt\b", r"\bEgyptian origin\b"]),
    ("ZA", "south_africa", [r"\bfrom South Africa\b", r"\bSouth African origin\b"]),
    ("AU", "australia", [r"\bfrom Australia\b", r"\bAustralian origin\b"]),
    ("NZ", "new_zealand", [r"\bfrom New Zealand\b", r"\bNew Zealand origin\b"]),
    ("CH", "switzerland", [r"\bfrom Switzerland\b", r"\bSwiss origin\b"]),
    ("AT", "austria", [r"\bfrom Austria\b", r"\bAustrian origin\b"]),
    ("SE", "sweden", [r"\bfrom Sweden\b", r"\bSwedish origin\b"]),
    ("NO", "norway", [r"\bfrom Norway\b", r"\bNorwegian origin\b"]),
    ("DK", "denmark", [r"\bfrom Denmark\b", r"\bDanish origin\b"]),
    ("FI", "finland", [r"\bfrom Finland\b", r"\bFinnish origin\b"]),
    ("IE", "ireland", [r"\bfrom Ireland\b", r"\bIrish origin\b"]),
    ("PT", "portugal", [r"\bfrom Portugal\b", r"\bPortuguese origin\b"]),
    ("GR", "greece", [r"\bfrom Greece\b", r"\bGreek origin\b"]),
    ("RU", "russia", [r"\bfrom Russia\b", r"\bRussian origin\b"]),
    ("UA", "ukraine", [r"\bfrom Ukraine\b", r"\bUkrainian origin\b"]),
    ("US", "united_states", [r"\bfrom (?:the )?United States\b", r"\bUS origin\b", r"\bU\.S\. origin\b", r"\bAmerican origin\b"]),
    ("SG", "singapore", [r"\bfrom Singapore\b", r"\bSingaporean origin\b"]),
]

_COMPILED: list[tuple[str, str, list[re.Pattern[str]]]] = []
for iso, slug, pats in _COUNTRY_RULES:
    _COMPILED.append((iso, slug, [re.compile(p, re.IGNORECASE) for p in pats]))


def detect_country_iso(user_text: str) -> tuple[str | None, str | None]:
    for iso, slug, patterns in _COMPILED:
        for cre in patterns:
            if cre.search(user_text):
                return iso, slug
    return None, None


def _count_jsonl_lines(path: Path) -> int:
    n = 0
    with path.open("r", encoding="utf-8") as f:
        for _ in f:
            n += 1
    return n


def _iter_jsonl(path: Path) -> Iterator[dict[str, Any]]:
    with path.open("r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            yield json.loads(line)


def ensure_normalized_jsonl(
    *,
    force: bool,
    hf_cache_dir: Path,
    splits: list[str],
    flush_every: int,
) -> tuple[int, dict[str, int]]:
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    hf_cache_dir.mkdir(parents=True, exist_ok=True)

    expected_lines: int | None = None
    man: dict[str, Any] = {}
    if MANIFEST_PATH.exists():
        try:
            man = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
            expected_lines = int(man.get("line_count", 0))
        except (OSError, json.JSONDecodeError, ValueError):
            expected_lines = None

    if (
        not force
        and JSONL_PATH.exists()
        and expected_lines
        and _count_jsonl_lines(JSONL_PATH) == expected_lines
    ):
        return expected_lines, {k: int(v) for k, v in (man.get("split_counts") or {}).items()}

    try:
        from datasets import load_dataset
    except ImportError:
        print("ERROR: pip install datasets", file=sys.stderr)
        raise SystemExit(1)

    split_counts: dict[str, int] = {}
    pending: list[str] = []

    def flush_pending(fh: Any) -> None:
        if not pending:
            return
        fh.write("".join(pending))
        fh.flush()
        pending.clear()

    with JSONL_PATH.open("w", encoding="utf-8") as out:
        for split in splits:
            ds = load_dataset(
                "flexifyai/cross_rulings_hts_dataset_for_tariffs",
                split=split,
                cache_dir=str(hf_cache_dir),
                download_mode="reuse_cache_if_exists",
            )
            split_counts[split] = len(ds)
            for i, row in enumerate(ds):
                messages = row.get("messages") or []
                if len(messages) < 2:
                    continue
                user_content = str(messages[0].get("content") or "")
                assistant_content = str(messages[1].get("content") or "")
                hs4 = extract_hs_code(assistant_content)
                if not hs4:
                    continue
                hs_full = extract_hs_full(assistant_content)
                iso, _slug = detect_country_iso(user_content)
                title = user_content.strip().split("\n")[0][:200]
                if len(title) < 10:
                    title = user_content.strip()[:200]
                rec = {
                    "split": split,
                    "idx": i,
                    "country_iso2": iso,
                    "user_excerpt": title,
                    "expected_hs4": hs4,
                    "expected_hs_full": hs_full,
                }
                pending.append(json.dumps(rec, ensure_ascii=False) + "\n")
                if len(pending) >= flush_every:
                    flush_pending(out)
            flush_pending(out)

    manifest = {
        "dataset": "flexifyai/cross_rulings_hts_dataset_for_tariffs",
        "created_at": datetime.now(timezone.utc).isoformat(),
        "jsonl": str(JSONL_PATH.relative_to(ROOT)),
        "split_counts": split_counts,
        "line_count": _count_jsonl_lines(JSONL_PATH),
        "hf_cache_dir": str(hf_cache_dir.relative_to(ROOT)),
    }
    MANIFEST_PATH.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return manifest["line_count"], split_counts


def rows_to_fixture_records(rows: list[dict[str, Any]], iso: str, slug: str) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for r in rows:
        split = r["split"]
        i = r["idx"]
        title = r["user_excerpt"]
        spec: dict[str, Any] = {
            "id": f"atlas_{split}_{i:05d}",
            "title": title,
            "tier": f"atlas_{slug}_origin",
            "category": infer_category(title),
            "expected_hs4": r["expected_hs4"],
            "expected_hs_full": r.get("expected_hs_full"),
            "country": "US",
            "source": f"ATLAS/{split}/row_{i}",
            "notes": f"ATLAS CBP CROSS ruling, {slug.replace('_', ' ')}-origin ({iso})",
        }
        if iso == "IN":
            spec["india_specificity"] = "medium"
        elif iso == "CN":
            spec["china_specificity"] = "medium"
        out.append(spec)
    return out


def _fixture_ok(path: Path, expected_n: int, sample_ids: set[str]) -> bool:
    if not path.exists():
        return False
    try:
        doc = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return False
    items = doc.get("items")
    if not isinstance(items, list) or len(items) != expected_n:
        return False
    got_ids = {str(x.get("id")) for x in items if isinstance(x, dict)}
    return sample_ids.issubset(got_ids)


def main() -> int:
    ap = argparse.ArgumentParser(description="Prepare ATLAS per-country benchmark fixtures.")
    ap.add_argument("--force-cache", action="store_true", help="Rebuild normalized jsonl from HF.")
    ap.add_argument("--min-count", type=int, default=20)
    ap.add_argument("--cap", type=int, default=400)
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--splits", default="train,validation,test")
    ap.add_argument(
        "--flush-every",
        type=int,
        default=256,
        help="Flush HF→jsonl batches every N lines (smaller = more durable, slower).",
    )
    args = ap.parse_args()

    splits = [s.strip() for s in args.splits.split(",") if s.strip()]
    hf_cache = CACHE_DIR / "hf_datasets_cache"

    line_count, _sc = ensure_normalized_jsonl(
        force=args.force_cache,
        hf_cache_dir=hf_cache,
        splits=splits,
        flush_every=args.flush_every,
    )
    _ = line_count

    by_iso: dict[str, list[dict[str, Any]]] = {}
    for rec in _iter_jsonl(JSONL_PATH):
        iso = rec.get("country_iso2")
        if not iso:
            continue
        by_iso.setdefault(iso, []).append(rec)

    counts = Counter({iso: len(rows) for iso, rows in by_iso.items()})
    BY_COUNTRY_DIR.mkdir(parents=True, exist_ok=True)

    counts_md_path = BY_COUNTRY_DIR / "country_counts.md"
    eligible = sorted([(iso, n) for iso, n in counts.items() if n >= args.min_count], key=lambda x: -x[1])
    lines = [
        "# ATLAS rows by inferred country of origin",
        "",
        f"_min_count={args.min_count}, total labeled rows={sum(counts.values())}, jsonl lines≈dataset labeled_",
        "",
        "| ISO2 | n |",
        "|------|--:|",
    ]
    for iso, n in sorted(counts.items(), key=lambda x: (-x[1], x[0])):
        flag = "✓" if n >= args.min_count else ""
        lines.append(f"| {iso} | {n} | {flag}")
    lines.append("")
    counts_md_path.write_text("\n".join(lines), encoding="utf-8")

    iso_to_slug: dict[str, str] = {}
    for iso, slug, _ in _COMPILED:
        if iso not in iso_to_slug:
            iso_to_slug[iso] = slug

    manifest_countries: list[dict[str, Any]] = []

    for iso, total_n in eligible:
        slug = iso_to_slug.get(iso)
        if not slug:
            continue
        rows_all = list(by_iso[iso])
        iso_rng = random.Random()
        iso_rng.seed(f"{args.seed}:{iso}")
        iso_rng.shuffle(rows_all)
        take = min(len(rows_all), args.cap)
        sample = rows_all[:take]
        sample_ids = {f"atlas_{r['split']}_{r['idx']:05d}" for r in sample}
        out_path = BY_COUNTRY_DIR / f"{iso}.json"
        if _fixture_ok(out_path, take, sample_ids):
            manifest_countries.append(
                {
                    "code": iso,
                    "slug": slug,
                    "total_pool": total_n,
                    "fixture_n": take,
                    "fixture": str(out_path.relative_to(ROOT)),
                    "skipped_write": True,
                }
            )
            continue

        items = rows_to_fixture_records(sample, iso, slug)
        fixture_doc = {
            "description": f"ATLAS CBP CROSS rulings filtered to {slug.replace('_', ' ')}-origin goods",
            "source": "flexifyai/cross_rulings_hts_dataset_for_tariffs (Apache 2.0)",
            "filter": f"regex country patterns → {iso}",
            "total": len(items),
            "items": items,
        }
        out_path.write_text(json.dumps(fixture_doc, ensure_ascii=False, indent=2), encoding="utf-8")
        manifest_countries.append(
            {
                "code": iso,
                "slug": slug,
                "total_pool": total_n,
                "fixture_n": len(items),
                "fixture": str(out_path.relative_to(ROOT)),
                "skipped_write": False,
            }
        )

    ALL_PATH = BY_COUNTRY_DIR / "ALL_COUNTRIES.json"
    ALL_PATH.write_text(
        json.dumps(
            {
                "generated_at": datetime.now(timezone.utc).isoformat(),
                "min_count": args.min_count,
                "cap": args.cap,
                "seed": args.seed,
                "countries": manifest_countries,
            },
            indent=2,
        ),
        encoding="utf-8",
    )

    print(json.dumps({"wrote": str(counts_md_path.relative_to(ROOT)), "n_eligible": len(eligible)}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
