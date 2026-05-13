#!/usr/bin/env python3
"""Harvest GST Authority for Advance Ruling (AAR) rows with confident HSN / tariff codes.

Uses requests + BeautifulSoup for HTML; pdfplumber for PDF text. Tries official entry
points *in order* (per site policy in code):

  1. https://cbic-gst.gov.in/gst-advance-ruling.html
  2. https://gstcouncil.gov.in/advance-ruling  (often a 404 shell; listing then uses
     the working paginated index on the same host:
     /authority-for-advance-ruling — still GST Council domain)
  3. https://cbic.gov.in/htdocs-cbec/gst/AAR/  (Angular SPA: no static list without JS)

Rows are deduped by ``source_url``. HTTP pacing: ``--delay`` seconds (default 1.5) between
successive requests.

Usage:
  python3 scripts/fetch_cbic_rulings.py [--target 220] [--output PATH]
"""
from __future__ import annotations

import argparse
import io
import json
import random
import re
import sys
import time
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import urljoin

import pdfplumber
import requests
from bs4 import BeautifulSoup

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUT = ROOT / "data" / "cbic_rulings_real" / "scraped_rulings.json"

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36 Landed-AAR-Scraper/1.0"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-IN,en;q=0.9",
}

# User-requested probe order (1) → (2) → (3)
URL_CBIC_GST_ADVANCE = "https://cbic-gst.gov.in/gst-advance-ruling.html"
URL_GSTCOUNCIL_ADVANCE_RULING = "https://gstcouncil.gov.in/advance-ruling"
URL_CBIC_AAR_NONWWW = "https://cbic.gov.in/htdocs-cbec/gst/AAR/"
URL_CBIC_AAR_WWW = "https://www.cbic.gov.in/htdocs-cbec/gst/AAR/"

# Working GST Council paginated table (same registrable domain as (2))
URL_GSTCOUNCIL_AUTHORITY = "https://gstcouncil.gov.in/authority-for-advance-ruling"

# ---------------------------------------------------------------------------
# HSN / tariff extraction
# ---------------------------------------------------------------------------

_DATE_IN_ORDER = re.compile(
    r"(?:dated|date\s*[:])\s*(\d{1,2})[./-](\d{1,2})[./-](\d{2,4})",
    re.I,
)


def _normalize_code(raw: str) -> str | None:
    digits = re.sub(r"\D", "", raw)
    if len(digits) < 4:
        return None
    return digits[:8] if len(digits) > 8 else digits


def extract_primary_tariff_code(full_text: str) -> str | None:
    """Primary code from ruling PDF text (first numbered item in the ruling / conclusion)."""
    t = full_text.replace("\r", "\n")
    low = t.lower()
    start = low.rfind("we rule")
    block = t[start:] if start != -1 else t
    m0 = re.search(
        r"\(\s*i\s*\).{0,1400}?(?:Tariff\s+Heading|HSN|heading)\s*[:\s]*(\d{4,8})",
        block,
        re.I | re.S,
    )
    if m0:
        return _normalize_code(m0.group(1))
    m1 = re.search(
        r"(?:Tariff\s+Heading|HSN\s*(?:Code)?|sub[-\s]?heading)\s*[:\s]*(\d{4}(?:\.\d{2}){0,2})",
        block,
        re.I,
    )
    if m1:
        return _normalize_code(m1.group(1))
    ms = re.search(
        r"(?:Service\s+Accounting\s+Code|(?<!\d)SAC)\s*[:\s]*(\d{6})\b",
        block,
        re.I,
    )
    if ms:
        return ms.group(1)
    tails = [block[len(block) // 2 :], block]
    for tail in tails:
        for m in re.finditer(
            r"(?:Tariff\s+Heading|HSN\s*(?:Code)?)\s*[:\s]*(\d{4,8})",
            tail,
            re.I,
        ):
            code = _normalize_code(m.group(1))
            if code:
                return code
    return None


def extract_hsn_from_html_brief(html_text: str) -> str | None:
    """Conservative extraction from listing 'Brief' cell."""
    patterns = (
        r"HSN\s*(?:[Cc]ode)?\s*[:.\s]+\s*(\d{4,8})\b",
        r"\(HSN\s*(\d{4,8})\)",
        r"under\s+HSN\s*(\d{4,8})\b",
        r"Chapter\s+\d+\s*\(?\s*HSN\s*(\d{4,8})\s*\)?",
        r"classified\s+under\s+(\d{8})\b",
        r"classification\s+.{0,40}?\b(\d{4,8})\b",
        r"classification\s+under\s+(?:Chapter\s+\d+\s+)?(?:HSN\s*)?(\d{4,8})\b",
    )
    for pat in patterns:
        m = re.search(pat, html_text, re.I | re.S)
        if m:
            code = _normalize_code(m.group(1))
            if code:
                return code
    return None


def pdf_full_text(pdf_bytes: bytes, max_pages: int = 28) -> str:
    with pdfplumber.open(io.BytesIO(pdf_bytes)) as pdf:
        parts: list[str] = []
        for i, page in enumerate(pdf.pages):
            if i >= max_pages:
                break
            parts.append(page.extract_text() or "")
    return "\n".join(parts)


def parse_ruling_date(order_cell: str) -> str | None:
    m = _DATE_IN_ORDER.search(order_cell)
    if not m:
        return None
    d, mo, y = int(m.group(1)), int(m.group(2)), m.group(3)
    if len(y) == 2:
        y_i = 2000 + int(y) if int(y) < 70 else 1900 + int(y)
    else:
        y_i = int(y)
    try:
        return date(y_i, mo, d).isoformat()
    except ValueError:
        return None


def probe_response(url: str, r: requests.Response) -> dict[str, Any]:
    """Classify a successful HTTP response (no exception)."""
    body = (r.text or "").lower()
    rec: dict[str, Any] = {
        "url": url,
        "final_url": r.url,
        "http_status": r.status_code,
        "body_chars": len(r.text or ""),
    }
    if r.status_code == 403:
        rec["outcome"] = "blocked_403"
    elif r.status_code >= 500:
        rec["outcome"] = f"server_{r.status_code}"
    elif r.status_code == 404:
        rec["outcome"] = "not_found_404"
    elif "cbic-main" in body and (
        "enable javascript" in body
        or "you must enable javascript" in body
        or "<noscript>" in body
    ):
        rec["outcome"] = "angular_spa_shell"
    elif r.url.rstrip("/") in ("https://www.cbic.gov.in", "https://cbic.gov.in") and "aar" not in r.url.lower():
        rec["outcome"] = "redirected_to_homepage"
    else:
        rec["outcome"] = "ok"
    return rec


def probe_url(session: requests.Session, url: str, timeout: float = 35.0) -> dict[str, Any]:
    """HTTP GET with outcome classification (timeouts / errors)."""
    rec: dict[str, Any] = {"url": url}
    try:
        r = session.get(url, timeout=timeout, allow_redirects=True)
        rec.update(probe_response(url, r))
    except requests.Timeout:
        rec["outcome"] = "timeout"
    except requests.RequestException as e:
        rec["outcome"] = "request_error"
        rec["error"] = str(e)
    return rec


def _get_with_retries(
    session: requests.Session,
    url: str,
    *,
    params: dict[str, Any] | None = None,
    timeout: int = 120,
    retries: int = 4,
    pace: float = 1.5,
) -> requests.Response:
    """GET with exponential backoff on timeouts (remote hosts often stall)."""
    last: Exception | None = None
    for attempt in range(retries):
        try:
            r = session.get(url, params=params, timeout=timeout)
            r.raise_for_status()
            return r
        except (requests.Timeout, requests.ConnectionError) as e:
            last = e
            time.sleep(pace * (2**attempt) + random.uniform(0, 1.5))
    assert last is not None
    raise last


def parse_listing_rows(html: str) -> list[dict[str, Any]]:
    soup = BeautifulSoup(html, "html.parser")
    rows_out: list[dict[str, Any]] = []
    for tr in soup.select("table.customdatatable tbody tr"):
        tds = tr.find_all("td")
        if len(tds) < 7:
            continue
        applicant = tds[1].get_text(" ", strip=True)
        state = tds[2].get_text(" ", strip=True)
        brief = tds[3].get_text(" ", strip=True)
        order_cell = tds[4].get_text(" ", strip=True)
        pdf_a = tds[5].find("a", href=re.compile(r"\.pdf", re.I))
        if not pdf_a:
            continue
        href = (pdf_a.get("href") or "").strip()
        rows_out.append(
            {
                "applicant_name": applicant,
                "state": state,
                "brief": brief,
                "order_cell": order_cell,
                "pdf_href": href,
            }
        )
    return rows_out


def harvest_from_gstcouncil_pages(
    session: requests.Session,
    *,
    target: int,
    delay: float,
    max_pages: int,
    seen_urls: set[str],
    items: list[dict[str, Any]],
    checkpoint_path: Path | None,
    source_probes: list[dict[str, Any]],
) -> tuple[int, int, dict[str, int]]:
    """Paginate authority table; download PDFs; append valid-H SN rows. Returns pdf_attempts, pages_touched, extraction_counts."""
    pdf_attempts = 0
    pages_touched = 0
    counts = {"pdf_ruling": 0, "html_brief": 0}

    def save_checkpoint(partial: bool = False) -> None:
        if not checkpoint_path:
            return
        scraped_at = datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
        if not scraped_at.endswith("Z"):
            scraped_at += "Z"
        csum = sum(1 for x in items if (x.get("hsn_code") or "").strip())
        payload = {
            "total": len(items),
            "source": "CBIC AAR scraper",
            "scraped_at": scraped_at,
            "items": list(items),
            "meta": {
                "source_probes": source_probes,
                "pdf_downloads_attempted": pdf_attempts,
                "listing_pages_touched": pages_touched,
                "hsn_from_pdf_text": counts["pdf_ruling"],
                "hsn_from_html_brief_only": counts["html_brief"],
                "with_hsn_code": csum,
                "checkpoint": partial,
            },
        }
        checkpoint_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")

    for page_idx in range(max_pages - 1, -1, -1):
        if len(items) >= target:
            break
        time.sleep(delay)
        try:
            r = _get_with_retries(
                session,
                URL_GSTCOUNCIL_AUTHORITY,
                params={"page": page_idx},
                timeout=120,
                retries=5,
                pace=delay,
            )
        except requests.RequestException:
            save_checkpoint(partial=True)
            raise
        pages_touched += 1
        rows = parse_listing_rows(r.text)

        for row in rows:
            if len(items) >= target:
                break
            href = row["pdf_href"]
            abs_url = urljoin("https://gstcouncil.gov.in/", href)
            if abs_url in seen_urls:
                continue
            seen_urls.add(abs_url)

            hsn_html = extract_hsn_from_html_brief(row["brief"])
            hsn_final: str | None = None
            extraction = "none"

            time.sleep(delay)
            pdf_attempts += 1
            try:
                pr = _get_with_retries(session, abs_url, timeout=180, retries=3, pace=delay)
                px = pr.content
            except requests.RequestException:
                continue

            ptext = pdf_full_text(px)
            if len(ptext.strip()) > 80:
                hsn_pdf = extract_primary_tariff_code(ptext)
                if hsn_pdf:
                    hsn_final = hsn_pdf
                    extraction = "pdf_ruling"
            if not hsn_final and hsn_html:
                hsn_final = hsn_html
                extraction = "html_brief"

            if not hsn_final:
                continue

            rdate = parse_ruling_date(row["order_cell"]) or ""

            items.append(
                {
                    "applicant_name": row["applicant_name"],
                    "product_description": row["brief"][:8000],
                    "hsn_code": hsn_final,
                    "ruling_date": rdate,
                    "state": row["state"],
                    "source_url": abs_url,
                }
            )
            if extraction in counts:
                counts[extraction] += 1
                if len(items) % 25 == 0:
                    save_checkpoint(partial=True)

        if pages_touched % 10 == 0:
            save_checkpoint(partial=True)

    return pdf_attempts, pages_touched, counts


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--target", type=int, default=220, help="Stop after this many rows with confident HSN")
    ap.add_argument(
        "--max-pages",
        type=int,
        default=320,
        help="Pager uses page=0 .. max-pages-1 for GST Council listing",
    )
    ap.add_argument("--delay", type=float, default=1.5, help="Seconds between HTTP calls (pacing)")
    ap.add_argument("--output", type=Path, default=DEFAULT_OUT)
    args = ap.parse_args()

    args.output.parent.mkdir(parents=True, exist_ok=True)

    session = requests.Session()
    session.headers.update(HEADERS)

    source_events: list[dict[str, Any]] = []
    items: list[dict[str, Any]] = []
    seen_urls: set[str] = set()

    # --- (1) cbic-gst.gov.in -------------------------------------------------
    time.sleep(args.delay)
    p1: dict[str, Any] = {"label": "source_1_cbic_gst_advance_ruling_html", "url": URL_CBIC_GST_ADVANCE}
    try:
        r1 = session.get(URL_CBIC_GST_ADVANCE, timeout=35)
        p1.update(probe_response(URL_CBIC_GST_ADVANCE, r1))
        p1["listing_rows"] = len(parse_listing_rows(r1.text))
    except requests.Timeout:
        p1["outcome"] = "timeout"
        p1["listing_rows"] = 0
    except requests.RequestException as e:
        p1["outcome"] = "request_error"
        p1["error"] = str(e)
        p1["listing_rows"] = 0
    source_events.append(p1)

    # --- (2) gstcouncil.gov.in/advance-ruling --------------------------------
    time.sleep(args.delay)
    p2: dict[str, Any] = {"label": "source_2_gstcouncil_advance_ruling", "url": URL_GSTCOUNCIL_ADVANCE_RULING}
    try:
        r2 = session.get(URL_GSTCOUNCIL_ADVANCE_RULING, timeout=35)
        p2.update(probe_response(URL_GSTCOUNCIL_ADVANCE_RULING, r2))
        p2["listing_rows_from_slug_html"] = len(parse_listing_rows(r2.text))
    except requests.Timeout:
        p2["outcome"] = "timeout"
        p2["listing_rows_from_slug_html"] = 0
    except requests.RequestException as e:
        p2["outcome"] = "request_error"
        p2["error"] = str(e)
        p2["listing_rows_from_slug_html"] = 0
    p2["note"] = (
        "Slug is often a 404 Drupal shell without AAR table; "
        f"bulk harvest uses `{URL_GSTCOUNCIL_AUTHORITY}` (same registrable domain)."
    )
    source_events.append(p2)

    # --- (3) cbic.gov.in .../AAR/ --------------------------------------------
    time.sleep(args.delay)
    p3a = probe_url(session, URL_CBIC_AAR_NONWWW)
    p3a["label"] = "source_3_cbic_aar_non_www"
    source_events.append(p3a)

    time.sleep(args.delay)
    p3b = probe_url(session, URL_CBIC_AAR_WWW)
    p3b["label"] = "source_3_cbic_aar_www"
    p3b["note"] = "Angular / JHipster shell — listing requires client-side rendering."
    source_events.append(p3b)

    # --- Harvest (GST Council paginated index — only source with bulk PDFs) --
    pdf_attempts = 0
    pages_touched = 0
    ext_counts = {"pdf_ruling": 0, "html_brief": 0}

    pa, pt, ec = harvest_from_gstcouncil_pages(
        session,
        target=args.target,
        delay=args.delay,
        max_pages=args.max_pages,
        seen_urls=seen_urls,
        items=items,
        checkpoint_path=args.output,
        source_probes=source_events,
    )
    pdf_attempts += pa
    pages_touched += pt
    ext_counts["pdf_ruling"] += ec["pdf_ruling"]
    ext_counts["html_brief"] += ec["html_brief"]

    scraped_at = datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
    if not scraped_at.endswith("Z"):
        scraped_at += "Z"

    payload = {
        "total": len(items),
        "source": "CBIC AAR scraper",
        "scraped_at": scraped_at,
        "items": items,
        "meta": {
            "source_probes": source_events,
            "pdf_downloads_attempted": pdf_attempts,
            "listing_pages_touched": pages_touched,
            "hsn_from_pdf_text": ext_counts["pdf_ruling"],
            "hsn_from_html_brief_only": ext_counts["html_brief"],
            "with_hsn_code": sum(1 for x in items if (x.get("hsn_code") or "").strip()),
            "checkpoint": False,
        },
    }
    args.output.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")

    report = {
        "written": str(args.output),
        "items_rows": len(items),
        "pdf_downloads_attempted": pdf_attempts,
        "listing_pages_touched": pages_touched,
        "with_hsn_code": sum(1 for x in items if (x.get("hsn_code") or "").strip()),
        "hsn_from_pdf_text": ext_counts["pdf_ruling"],
        "hsn_from_html_brief_only": ext_counts["html_brief"],
        "source_probes": source_events,
    }
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
