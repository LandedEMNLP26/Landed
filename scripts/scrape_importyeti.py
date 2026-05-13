#!/usr/bin/env python3
"""Scrape US import shipment ground truth from ImportYeti (Bill of Lading–based).

Exploration summary (static ``requests`` + headless Playwright, Mar 2026):
  - Product copy and HS codes are **not** available in the raw HTML returned to
    typical scripted clients: responses are a **Cloudflare** interstitial
    ("Just a moment…"), not search results.
  - **JavaScript rendering alone is not enough**: headless Chromium still
    receives the challenge page after long waits, so **HS/description are not
    reliably reachable without** passing Cloudflare (e.g. headed browser and
    manual check, residential-like IP, or a compliant third-party data path).
  - **Blocks scrapers**: yes, for common automation fingerprints.

This script tries ``requests`` first, then optional Playwright (install with
``pip install 'landed[scraping]'`` and ``playwright install chromium``).

Outputs one JSON **array** of records:
  product_description, hs_code, exporter_country, shipment_date, product_category

Usage:
  python3 scripts/scrape_importyeti.py --query \"india textile\" --max-pages 3
  python3 scripts/scrape_importyeti.py --headed --query \"india garment\"   # manual CF if needed
  python3 scripts/scrape_importyeti.py --probe
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import time
from pathlib import Path
from typing import Any
from urllib.parse import quote_plus

import requests
from bs4 import BeautifulSoup

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUT = ROOT / "data" / "ground_truth" / "importyeti_records.json"

SESSION = requests.Session()
SESSION.headers.update(
    {
        "User-Agent": (
            "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
            "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36"
        ),
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        "Accept-Language": "en-US,en;q=0.9",
    }
)

# Broad HS / HSU / HTS digit runs (US may show 6–10 digits).
HS_RE = re.compile(r"\b(\d{6,10})\b")

CATEGORY_TERMS = [
    ("textiles", re.compile(r"textile|fabric|yarn|linen|woven", re.I)),
    ("garments", re.compile(r"garment|apparel|wear|dress|shirt|skirt|kurta|saree", re.I)),
    ("jewellery", re.compile(r"jewel|necklace|bracelet|ring|earring|silver|gold.?plated", re.I)),
    ("handicrafts", re.compile(r"handicraft|hand.?made|brass|wooden|carved|artifact", re.I)),
    ("food_spices", re.compile(r"spice|masala|tea|food|pickle|snack|coffee", re.I)),
    ("leather", re.compile(r"leather|wallet|belt|footwear|shoe", re.I)),
    ("ceramics", re.compile(r"ceramic|pottery|porcelain|stoneware", re.I)),
    ("ayurveda", re.compile(r"ayurved|herbal|medic", re.I)),
]


def _is_cloudflare_shell(html: str) -> bool:
    h = html[:8000].lower()
    return "just a moment" in h or "challenges.cloudflare.com" in h or "cf-browser-verification" in h


def _infer_category(text: str) -> str:
    blob = text or ""
    hits = [name for name, rx in CATEGORY_TERMS if rx.search(blob)]
    return ", ".join(hits) if hits else "general"


def _normalize_hs(raw: str | None) -> str:
    if not raw:
        return ""
    d = "".join(c for c in raw if c.isdigit())
    return d[:10] if len(d) >= 6 else ""


def _walk_next_data(obj: Any, acc: list[dict[str, Any]]) -> None:
    """Collect dicts that look like shipment rows (description + HS)."""

    if isinstance(obj, dict):
        lk = {str(k).lower(): v for k, v in obj.items()}
        desc = (
            lk.get("description")
            or lk.get("productdescription")
            or lk.get("goodsdescription")
            or lk.get("product_description")
            or lk.get("productname")
        )
        hs_raw = (
            lk.get("hscode")
            or lk.get("hs_code")
            or lk.get("hts")
            or lk.get("htscode")
            or lk.get("hts_code")
            or lk.get("harmonizedtariff")
        )
        if desc and isinstance(desc, str) and hs_raw:
            hs = _normalize_hs(str(hs_raw))
            if len(hs) >= 6:
                origin = str(
                    lk.get("countryoforigin")
                    or lk.get("origin_country")
                    or lk.get("shippercountry")
                    or lk.get("exportercountry")
                    or "India",
                )
                ship_date = str(
                    lk.get("shipdate")
                    or lk.get("shipmentdate")
                    or lk.get("date")
                    or lk.get("bol_date")
                    or "",
                )
                acc.append(
                    {
                        "product_description": desc.strip(),
                        "hs_code": hs,
                        "exporter_country": origin,
                        "shipment_date": ship_date,
                        "product_category": _infer_category(desc),
                    }
                )
        for v in obj.values():
            _walk_next_data(v, acc)
    elif isinstance(obj, list):
        for x in obj:
            _walk_next_data(x, acc)


def parse_importyeti_html(html: str) -> list[dict[str, Any]]:
    if _is_cloudflare_shell(html):
        return []

    soup = BeautifulSoup(html, "html.parser")
    el = soup.find("script", id="__NEXT_DATA__")
    if el and el.string:
        try:
            data = json.loads(el.string)
        except json.JSONDecodeError:
            data = None
        if data:
            out: list[dict[str, Any]] = []
            _walk_next_data(data, out)
            if out:
                return _filter_india_records(out)

    # Fallback: very loose — pairs lines mentioning India with nearby HS tokens.
    text = soup.get_text("\n", strip=True)
    if "india" not in text.lower():
        return []
    out2: list[dict[str, Any]] = []
    for m in HS_RE.finditer(text):
        hs = _normalize_hs(m.group(1))
        if len(hs) < 6:
            continue
        window = text[max(0, m.start() - 200) : m.end() + 200]
        if "india" not in window.lower():
            continue
        line = next((ln for ln in window.splitlines() if len(ln) > 20), window[:240])
        out2.append(
            {
                "product_description": line.strip(),
                "hs_code": hs,
                "exporter_country": "India",
                "shipment_date": "",
                "product_category": _infer_category(line),
            }
        )
    # Dedupe by hs+desc
    seen: set[tuple[str, str]] = set()
    deduped: list[dict[str, Any]] = []
    for r in out2:
        key = (r["hs_code"], r["product_description"][:120])
        if key in seen:
            continue
        seen.add(key)
        deduped.append(r)
    return deduped


def _filter_india_records(records: list[dict[str, Any]]) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for r in records:
        blob = " ".join(
            str(r.get(k, ""))
            for k in ("product_description", "exporter_country", "shipment_date")
        ).lower()
        if "india" not in blob:
            continue
        r = dict(r)
        r.setdefault("exporter_country", "India")
        if not r.get("product_category"):
            r["product_category"] = _infer_category(r.get("product_description", ""))
        out.append(r)
    return out


def fetch_with_requests(url: str) -> str:
    r = SESSION.get(url, timeout=60)
    r.raise_for_status()
    return r.text


def fetch_with_playwright(url: str, *, headed: bool) -> str:
    from playwright.sync_api import sync_playwright

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=not headed)
        page = browser.new_page()
        page.goto(url, wait_until="domcontentloaded", timeout=120_000)
        if headed:
            input("If a Cloudflare check appears, complete it in the window, then press Enter here… ")
        else:
            time.sleep(12)
        html = page.content()
        browser.close()
        return html


def build_search_urls(queries: list[str]) -> list[str]:
    return [f"https://www.importyeti.com/search?q={quote_plus(q)}" for q in queries]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--query",
        action="append",
        dest="queries",
        help="Search query (repeatable). Default: India + D2C-related terms.",
    )
    parser.add_argument("--max-pages", type=int, default=1, help="Pages per query (best-effort).")
    parser.add_argument(
        "--out",
        type=Path,
        default=DEFAULT_OUT,
        help=f"Output JSON path (default: {DEFAULT_OUT})",
    )
    parser.add_argument("--playwright", action="store_true", help="Use Playwright after requests fails CF.")
    parser.add_argument("--headed", action="store_true", help="Non-headless Playwright (for manual Cloudflare).")
    parser.add_argument("--probe", action="store_true", help="Fetch one URL via requests and print CF/length only.")
    args = parser.parse_args()

    default_queries = [
        "india textile",
        "india garment",
        "india handicraft",
        "india jewellery",
        "india spice",
        "india leather",
        "india ceramic",
        "india ayurveda",
    ]
    queries = args.queries or default_queries
    urls = build_search_urls(queries)

    if args.probe:
        u = urls[0]
        try:
            html = fetch_with_requests(u)
        except requests.RequestException as e:
            print("requests error:", e)
            return 1
        print("url:", u)
        print("bytes:", len(html))
        print("cloudflare_interstitial:", _is_cloudflare_shell(html))
        return 0

    all_records: list[dict[str, Any]] = []
    seen: set[tuple[str, str, str]] = set()

    for url in urls:
        html = ""
        try:
            html = fetch_with_requests(url)
        except requests.RequestException:
            html = ""

        if _is_cloudflare_shell(html) or not html.strip():
            if args.playwright or args.headed:
                try:
                    html = fetch_with_playwright(url, headed=args.headed)
                except Exception as e:
                    print(f"Playwright failed for {url}: {e}", file=sys.stderr)
                    continue
            else:
                print(
                    f"Skipping (Cloudflare / empty): {url}\n"
                    "  Re-run with --playwright or --headed after `playwright install chromium`,\n"
                    "  or use another BoL source.",
                    file=sys.stderr,
                )
                continue

        for rec in parse_importyeti_html(html):
            key = (rec.get("hs_code", ""), rec.get("product_description", "")[:160], rec.get("shipment_date", ""))
            if key in seen:
                continue
            seen.add(key)
            all_records.append(rec)

        time.sleep(1.5)

    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(all_records, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"Wrote {len(all_records)} records to {args.out}")
    if len(all_records) < 300:
        print(
            "Note: target was 300+ records — automated runs often get 0 until Cloudflare is cleared.",
            file=sys.stderr,
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
