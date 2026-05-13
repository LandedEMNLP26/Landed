"""Fetch product pages and extract title/description for URL-based classification."""

from __future__ import annotations

import re
from typing import Optional
from urllib.parse import urlparse

import requests
from bs4 import BeautifulSoup

DEFAULT_UA = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36 Landed/1.0"
)

_SKIP_SEGMENTS = frozenset(
    {
        "dp",
        "gp",
        "product",
        "products",
        "listing",
        "item",
        "p",
        "d",
        "www",
    }
)


def url_is_public_http(url: str) -> bool:
    try:
        p = urlparse(url.strip())
    except Exception:
        return False
    if p.scheme not in ("http", "https"):
        return False
    host = (p.hostname or "").lower()
    if not host or host == "localhost":
        return False
    if host in {"127.0.0.1", "::1", "0.0.0.0"}:
        return False
    if host.endswith(".local") or host.endswith(".localhost"):
        return False
    if re.match(r"^(10\.|172\.(1[6-9]|2[0-9]|3[0-1])\.|192\.168\.)", host):
        return False
    return True


def _clean(s: Optional[str]) -> Optional[str]:
    if not s:
        return None
    t = re.sub(r"\s+", " ", str(s)).strip()
    return t if t else None


def _meta(soup: BeautifulSoup, *, prop: Optional[str] = None, name: Optional[str] = None) -> Optional[str]:
    if prop:
        tag = soup.find("meta", property=prop)
        if tag and tag.get("content"):
            return _clean(tag["content"])
    if name:
        tag = soup.find("meta", attrs={"name": name})
        if tag and tag.get("content"):
            return _clean(tag["content"])
    return None


def keywords_from_url_path(url: str) -> str:
    """
    Build a product-ish phrase from the URL path when the page cannot be fetched.
    Drops numeric IDs, tokens containing digits (sizes/SKUs), and hyphen splits slug text.
    """
    try:
        p = urlparse(url.strip())
    except Exception:
        return "product"

    segments = [s for s in p.path.strip("/").split("/") if s]
    cand = [s for s in segments if not re.fullmatch(r"\d+", s)]
    if not cand:
        return "product"

    slug = ""
    for s in reversed(cand):
        low = s.lower()
        if low in _SKIP_SEGMENTS:
            continue
        if re.fullmatch(r"[a-z]{2}-[a-z]{2}", low):
            continue
        if re.search(r"[a-zA-Z]", s):
            slug = s
            break
    if not slug:
        slug = cand[-1]

    slug = re.sub(r"\.[a-zA-Z0-9]+$", "", slug)
    parts = re.split(r"[-_]+", slug)
    out: list[str] = []
    for part in parts:
        part_l = part.lower().strip()
        if not part_l or len(part_l) <= 1:
            continue
        if re.search(r"\d", part_l):
            continue
        if part_l in _SKIP_SEGMENTS:
            continue
        out.append(part_l)

    return " ".join(out) if out else "product"


def extract_product_from_url(url: str, timeout: float = 22.0) -> tuple[str, str, bool]:
    """
    Return (title, description, used_keyword_fallback).

    On network/HTML parse failure or unusable body text, falls back to
    `keywords_from_url_path` and sets `used_keyword_fallback` True.
    """
    headers = {
        "User-Agent": DEFAULT_UA,
        "Accept": "text/html,application/xhtml+xml;q=0.9,*/*;q=0.8",
        "Accept-Language": "en-IN,en;q=0.9",
    }
    try:
        r = requests.get(url.strip(), headers=headers, timeout=timeout, allow_redirects=True)
        r.raise_for_status()
    except requests.RequestException:
        kw = keywords_from_url_path(url)
        return (kw if kw else "product", "", True)

    soup = BeautifulSoup(r.text, "html.parser")

    title = (
        _meta(soup, prop="og:title")
        or _meta(soup, name="twitter:title")
        or _clean(soup.title.string if soup.title and soup.title.string else None)
    )
    if not title:
        h1 = soup.find("h1")
        if h1:
            title = _clean(h1.get_text())

    desc = (
        _meta(soup, prop="og:description")
        or _meta(soup, name="twitter:description")
        or _meta(soup, name="description")
    )

    if not desc:
        for sel in (
            "[data-product-description]",
            ".product-single__description",
            ".product__description",
            ".product-description",
            "#ProductDescription",
            "#product-description",
            "[itemprop='description']",
            ".rte",
        ):
            node = soup.select_one(sel)
            if node:
                desc = _clean(node.get_text())
                if desc and len(desc) > 15:
                    break

    title = title or ""
    desc = desc or ""
    combined_len = len(title) + len(desc)
    if combined_len < 8:
        kw = keywords_from_url_path(url)
        return (kw if kw else "product", "", True)
    if not title:
        title = desc[:120].rsplit(" ", 1)[0] if len(desc) > 120 else desc
        title = _clean(title) or "Product"

    return (str(title), str(desc), False)
