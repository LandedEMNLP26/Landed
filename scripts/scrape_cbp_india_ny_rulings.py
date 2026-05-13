#!/usr/bin/env python3
"""
Scrape NY (CROSS ruling_type=N) rulings from rulings.cbp.gov, keep India CoO + HTS.

Pagination: GET /api/search with term, collection=ny, page, pageSize (max 100).
Detail: GET /api/ruling/<rulingNumber> for full text and tariffs.

Writes a benchmark fixture matching data/eval/benchmark_atlas_india_origin.json schema.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import time
from pathlib import Path
from typing import Any

import requests

ROOT = Path(__file__).resolve().parents[1]
API = "https://rulings.cbp.gov/api"
HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
        "AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.4 Safari/605.1.15"
    )
}

INDIA_PATTERNS = [
    r"\bfrom India\b",
    r"\bIndia origin\b",
    r"\bproduct of India\b",
    r"\bmanufactured in India\b",
    r"\bmade in India\b",
    r"\bIndian origin\b",
    r"\bcountry of origin[^\n]{0,40}\bIndia\b",
    r"\borigin[^\n]{0,40}\bis India\b",
    r"\b(?:c/o|c\.o\.|COO)[^\n]{0,20}\bIndia\b",
]


def india_origin(text: str) -> bool:
    if not text:
        return False
    tl = text
    if any(re.search(p, tl, re.IGNORECASE | re.MULTILINE) for p in INDIA_PATTERNS):
        return True
    if re.search(r"\bcountry\s+of\s+origin\s*[:\.]?\s*India\b", tl, re.I):
        return True
    if re.search(r"\bassembled\s+in\s+India\b", tl, re.I):
        return True
    return False


def tariff_from_tariffs(raw: Any) -> tuple[str | None, str | None]:
    if not raw or not isinstance(raw, list) or not raw[0]:
        return None, None
    token = str(raw[0]).strip()
    m = re.match(r"^(\d{4})(\.\d{2}(?:\.\d{2,4})?)?", token)
    if not m:
        m2 = re.search(r"\b(\d{4}\.\d{2}(?:\.\d{2,4})?)\b", token)
        if not m2:
            return None, None
        full = m2.group(1)
        return full[:4], full
    hs4 = m.group(1)
    full = token if "." in token else f"{hs4}.00"
    return hs4, full


def tariff_from_text(text: str) -> tuple[str | None, str | None]:
    if not text:
        return None, None
    m = re.search(
        r"(?:TARIFF NO\.?|HEADING|TARIFF|HTS\s*(?:NO\.|US)?|CLASSIFICATION UNDER)\s*:?\s*"
        r"(\d{4}\.\d{2}(?:\.\d{2,4})?)",
        text,
        re.IGNORECASE | re.MULTILINE,
    )
    if not m:
        return None, None
    full = m.group(1)
    return full[:4], full


def infer_category(blob: str) -> str:
    t = blob.lower()
    textile = (
        "textile fabric cotton silk wool yarn woven knit garment apparel shirt pant dress saree vest jacket ",
        ["sweater", "duvet", "textile"],
    )
    if any(w in t for w in textile[1]) or ("woman" in t and ("dress" in t or "blouse" in t)):
        return "textile"
    textile_kw = textile[0].split()
    if any(w in t for w in textile_kw):
        return "textile"
    if any(
        w in t
        for w in [
            "spice",
            "seasoned",
            "seasoning",
            "rice",
            "flour",
            "tea",
            "coffee",
            "food",
            "salt",
        ]
    ):
        return "food_spice"
    jewel_kw = ["jewelry", "jewellery", "necklace", "bracelet", "earring", "pendant"]
    ring_ok = bool(re.search(r"\bring\b", t))
    if any(w in t for w in jewel_kw) or ring_ok:
        return "jewelry"
        return "cosmetic"
    if any(w in t for w in ["furniture", "wood", "rattan"]):
        return "wood_craft"
    if any(w in t for w in ["ceramic", "pottery", "porcelain"]):
        return "ceramic"
    if any(w in t for w in ["handbag", "leather bag", "backpack"]):
        return "bag"
    return "general"


def fetch_json(
    sess: requests.Session,
    path: str,
    *,
    params: dict[str, str] | None = None,
    retries: int = 4,
) -> dict[str, Any]:
    delay = 0.6
    last_err: Exception | None = None
    url = path if path.startswith("http") else f"{API}{path}"
    for attempt in range(retries):
        try:
            r = sess.get(url, headers=HEADERS, params=params, timeout=60)
            r.raise_for_status()
            return r.json()
        except Exception as e:
            last_err = e
            time.sleep(delay * (attempt + 1))
    raise RuntimeError(f"Failed GET {url}: {last_err}")


def build_title(subject: str) -> str:
    s = " ".join((subject or "").split())
    if len(s) < 12:
        s = "imported merchandise described in ruling request?"
    elif not re.search(r"\?$", s):
        s = s.rstrip(".") + "?"
    core = s[0].lower() + s[1:] if s else ""
    return f"What is the HTS US Code for {core}"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument(
        "--output",
        type=Path,
        default=ROOT / "data/eval/benchmark_atlas_india_origin_expanded.json",
    )
    ap.add_argument("--target", type=int, default=130, help="Stop after collecting this many rows")
    ap.add_argument("--max-pages", type=int, default=40)
    ap.add_argument("--page-size", type=int, default=100)
    ap.add_argument("--pause", type=float, default=0.18, help="Seconds between detail calls")
    ap.add_argument(
        "--sort-by",
        default="RELEVANCE",
        help="Passed to api/search sortBy",
    )
    args = ap.parse_args()
    if args.page_size > 100:
        args.page_size = 100

    sess = requests.Session()
    collected: dict[str, dict[str, Any]] = {}
    page = 1

    while len(collected) < args.target and page <= args.max_pages:
        params = {
            "term": "India",
            "collection": "ny",
            "page": str(page),
            "pageSize": str(args.page_size),
            "sortBy": args.sort_by,
        }
        data = fetch_json(sess, f"{API}/search", retries=6)
        # requests doesn't use params above if we pasted wrong - fix:
        r = sess.get(f"{API}/search", headers=HEADERS, params=params, timeout=60)
        r.raise_for_status()
        data = r.json()
        rows = data.get("rulings") or []
        if not rows:
            break

        for row in rows:
            if len(collected) >= args.target:
                break
            rn = str(row.get("rulingNumber") or "").strip()
            if not rn or rn in collected:
                continue
            if row.get("operationallyRevoked"):
                continue

            time.sleep(args.pause)
            detail = fetch_json(sess, f"/ruling/{rn}")
            body = detail.get("text") or ""

            if not india_origin(body):
                continue

            hs4, hs_full = tariff_from_tariffs(detail.get("tariffs"))
            if not hs4:
                hs4, hs_full = tariff_from_text(body)
            if not hs4 or not hs_full:
                continue

            specificity = (
                "high"
                if re.search(r"\bfrom India\b", body, re.I)
                or re.search(r"\bcountry of origin\b.{0,30}India", body, re.I | re.S)
                else "medium"
            )
            subject = (detail.get("subject") or row.get("subject") or "").strip()
            item = {
                "id": f"cbp_ny_{rn}",
                "title": build_title(subject),
                "tier": "atlas_india_origin",
                "category": infer_category(subject + " " + body[:800]),
                "india_specificity": specificity,
                "expected_hs4": hs4,
                "expected_hs_full": hs_full,
                "country": "US",
                "source": f"CBP NY ruling {rn} — https://rulings.cbp.gov{detail.get('url', '')}",
                "notes": "CBP NY ruling (API collection=ny, ruling_type=N), India-origin, HTS from ruling",
            }
            collected[rn] = item

        page += 1
        sys.stderr.write(f"page {page - 1} done; collected {len(collected)}\n")

    items = list(collected.values())

    fixture = {
        "description": "CBP CROSS NY rulings with India-origin goods and usable HTS headings",
        "source": "https://rulings.cbp.gov/api/search — collection ny (New York rulings)",
        "filter": (
            'searchTerm=India, ruling_type=N (API collection=ny); '
            'full ruling text parsed; country-of-origin mentions India; HTS from tariffs '
            "or ‘TARIFF NO.’ line."
        ),
        "total": len(items),
        "items": items,
    }

    ap_path: Path = args.output
    ap_path.parent.mkdir(parents=True, exist_ok=True)
    with ap_path.open("w") as fh:
        json.dump(fixture, fh, indent=2)

    sys.stderr.write(f"wrote {ap_path} total={len(items)}\n")


if __name__ == "__main__":
    main()
