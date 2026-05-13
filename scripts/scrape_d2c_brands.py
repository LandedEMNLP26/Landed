#!/usr/bin/env python3
"""Collect Indian D2C marketing copy from public brand sites (no HS codes).

Sites:
  - Kalki Fashion (Shopify JSON)
  - Jaypore (sitemap → product HTML → meta description)
  - Tribe Amrapali (CatalogSEO/getItemsFromDB JSON API)

Usage:
  python3 scripts/scrape_d2c_brands.py kalki --min-products 300
  python3 scripts/scrape_d2c_brands.py jaypore --min-products 300
  python3 scripts/scrape_d2c_brands.py tribe --min-products 300
  python3 scripts/scrape_d2c_brands.py all --min-products 300
  python3 scripts/scrape_d2c_brands.py brands15 --min-products 300
"""

from __future__ import annotations

import argparse
import json
import re
import time
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any

import httpx
import requests
from bs4 import BeautifulSoup

ROOT = Path(__file__).resolve().parents[1]
OUT_DIR = ROOT / "data" / "d2c_products"

SESSION = requests.Session()
SESSION.headers.update(
    {
        "User-Agent": (
            "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
            "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36"
        ),
        "Accept-Language": "en-US,en;q=0.9",
    }
)

FABRIC_WORDS = (
    "cotton",
    "silk",
    "linen",
    "wool",
    "viscose",
    "polyester",
    "georgette",
    "chiffon",
    "velvet",
    "satin",
    "organza",
    "rayon",
    "modal",
    "crepe",
    "jacquard",
    "khadi",
    "chanderi",
    "banarasi",
    "net",
    "muslin",
    "denim",
    "brocade",
    "zari",
    "leather",
    "alloy",
    "brass",
    "silver",
    "gold-plated",
    "sterling",
    "copper",
    "wood",
    "marble",
    "ceramic",
    "porcelain",
    "resin",
    "enamel",
    "bead",
    "thread",
    "jute",
    "canvas",
    "velvet",
    "suede",
)

JAYPORE_URL_FILTER = re.compile(
    r"kurta|saree|sari|dupatta|textile|cotton|silk|rug|carpet|block.?print|"
    r"hand.?woven|handicraft|brass|necklace|earring|jewel|spice|masala|tea|"
    r"ceramic|pottery|leather|ayurved|stole|shawl|scarf|table.?linen|napkin|"
    r"bedsheet|cushion|wall.?hanging|wooden|marble|basket|tray|metal|traditional|ethnic|rug|durrie",
    re.I,
)

NS = {"sm": "http://www.sitemaps.org/schemas/sitemap/0.9"}

# (domain, file_slug, display_brand) — Part A batch
BRANDS_15: list[tuple[str, str, str]] = [
    ("biba.in", "biba", "Biba"),
    ("libas.in", "libas", "Libas"),
    ("wforwoman.com", "wforwoman", "W for Woman"),
    ("aurelia.co.in", "aurelia", "Aurelia"),
    ("soch.com", "soch", "Soch"),
    ("jaipurkurti.com", "jaipurkurti", "Jaipur Kurti"),
    ("fabindia.com", "fabindia", "Fabindia"),
    ("okhai.com", "okhai", "Okhai"),
    ("exclusivelane.com", "exclusivelane", "ExclusiveLane"),
    ("indianshelf.in", "indianshelf", "Indian Shelf"),
    ("tarinika.com", "tarinika", "Tarinika"),
    ("kamaayurveda.com", "kamaayurveda", "Kama Ayurveda"),
    ("forestessentialsindia.com", "forestessentialsindia", "Forest Essentials"),
    ("monsoonharvest.com", "monsoonharvest", "Monsoon Harvest"),
    ("hidesign.com", "hidesign", "Hidesign"),
]

SKIP_URL_SUBSTR = (
    "/cart",
    "/account",
    "/login",
    "/register",
    "/policy",
    "/policies",
    "/blog",
    "/blogs",
    "/contact",
    "/search",
    "sitemap",
)


def _http_client() -> httpx.Client:
    return httpx.Client(
        timeout=45.0,
        follow_redirects=True,
        max_redirects=15,
        headers={
            "User-Agent": (
                "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36"
            ),
            "Accept-Language": "en-US,en;q=0.9",
        },
    )


def _shopify_product_rows(p: dict[str, Any], base_public: str, brand: str) -> dict[str, Any]:
    title = (p.get("title") or "").strip()
    body = p.get("body_html") or ""
    soup = BeautifulSoup(body, "html.parser")
    desc_text = soup.get_text("\n", strip=True)
    v0 = (p.get("variants") or [{}])[0]
    price_raw = v0.get("price")
    try:
        price = float(price_raw) if price_raw is not None else 0.0
    except (TypeError, ValueError):
        price = 0.0
    handle = p.get("handle") or ""
    return {
        "brand": brand,
        "title": title,
        "description": desc_text,
        "fabric": extract_fabric(f"{title} {desc_text}"),
        "category": (p.get("product_type") or "").strip()
        or infer_category_from_text(title, desc_text),
        "price": price,
        "url": f"{base_public.rstrip('/')}/products/{handle}" if handle else "",
    }


def _try_shopify(client: httpx.Client, base: str, brand: str, min_products: int) -> list[dict[str, Any]] | None:
    """Return rows if this host exposes Shopify ``products.json``."""
    out: list[dict[str, Any]] = []
    for page in range(1, 250):
        url = f"{base.rstrip('/')}/products.json?limit=250&page={page}"
        try:
            r = client.get(url)
        except httpx.RequestError:
            return None
        if r.status_code != 200:
            if page == 1:
                return None
            break
        try:
            data = r.json()
        except json.JSONDecodeError:
            return None
        products = data.get("products") or []
        if not products:
            if page == 1:
                return None
            break
        for p in products:
            out.append(_shopify_product_rows(p, base, brand))
            if len(out) >= min_products:
                return out
        time.sleep(0.15)
    return out if out else None


def _discover_myshopify(client: httpx.Client, base: str) -> str | None:
    try:
        r = client.get(base.rstrip("/") + "/")
    except httpx.RequestError:
        return None
    if r.status_code != 200:
        return None
    m = re.search(r"([\w\-]+\.myshopify\.com)", r.text, re.I)
    return f"https://{m.group(1)}" if m else None


def _sitemap_urls(client: httpx.Client, base: str, cap: int = 8000) -> list[str]:
    seen_sitemaps: set[str] = set()
    queue: list[str] = [f"{base.rstrip('/')}/sitemap.xml"]
    urls: list[str] = []
    while queue and len(urls) < cap:
        sm = queue.pop(0)
        if sm in seen_sitemaps:
            continue
        seen_sitemaps.add(sm)
        try:
            r = client.get(sm, timeout=60.0)
        except httpx.RequestError:
            continue
        if r.status_code != 200:
            continue
        try:
            root = ET.fromstring(r.content)
        except ET.ParseError:
            continue
        tag = root.tag.split("}")[-1]
        locs = [el.text.strip() for el in root.findall(".//{http://www.sitemaps.org/schemas/sitemap/0.9}loc") if el.text]
        # FabIndia-style: root <urlset> whose <loc> entries are child *.xml sitemaps (not page URLs).
        xml_children = bool(locs) and all(
            loc.split("?", 1)[0].lower().endswith(".xml") for loc in locs
        )
        if tag == "sitemapindex" or xml_children:
            for loc in locs:
                if loc.split("?", 1)[0].lower().endswith(".xml"):
                    queue.append(loc)
            continue
        for loc in locs:
            if not loc or not loc.startswith("http"):
                continue
            low = loc.lower()
            if any(s in low for s in SKIP_URL_SUBSTR):
                continue
            urls.append(loc)
    return urls


def _url_is_plausibly_product(url: str) -> bool:
    low = url.lower().rstrip("/")
    path = url.split("?", 1)[0]
    if "/product/" in low or "/products/" in low or "/p/" in low:
        return True
    # Slug-id pattern (e.g. FabIndia)
    last = path.rsplit("/", 1)[-1]
    if re.search(r".-\d{4,}$", last):
        return True
    if re.search(r"\d{5,}", last) and "-" in last:
        return True
    return False


def _meta_product_row(html: str, url: str, brand: str) -> dict[str, Any]:
    soup = BeautifulSoup(html, "html.parser")
    og_title = ""
    og_desc = ""
    for m in soup.find_all("meta"):
        prop = m.get("property") or ""
        if prop == "og:title":
            og_title = (m.get("content") or "").strip()
        if prop == "og:description":
            og_desc = (m.get("content") or "").strip()
    meta_desc = ""
    m2 = soup.find("meta", attrs={"name": "description"})
    if m2 and m2.get("content"):
        meta_desc = m2["content"].strip()
    description = meta_desc or og_desc
    title = og_title or ""
    price = 0.0
    blob = og_desc + " " + meta_desc + " " + title
    pm = re.search(r"₹\s*([\d,]+(?:\.\d+)?)", blob)
    if pm:
        try:
            price = float(pm.group(1).replace(",", ""))
        except ValueError:
            price = 0.0
    if not title:
        t_el = soup.find("title")
        if t_el and t_el.string:
            title = t_el.string.strip()
    title = re.sub(r"\s+\d{5,}\s*$", "", title).strip()
    return {
        "brand": brand,
        "title": title,
        "description": description,
        "fabric": extract_fabric(f"{title} {description}"),
        "category": infer_category_from_text(title, description),
        "price": price,
        "url": url,
    }


def scrape_brand_domain(*, domain: str, brand_label: str, min_products: int) -> tuple[str, list[dict[str, Any]]]:
    """Try Shopify (incl. myshopify discovery) then sitemap+meta. Two base-host attempts."""
    bases = [f"https://www.{domain}", f"https://{domain}"]
    with _http_client() as client:
        for base in bases[:2]:
            rows = _try_shopify(client, base, brand_label, min_products)
            if rows and len(rows) >= min(min_products, 1):
                return "shopify", rows[:min_products]

        shop = _discover_myshopify(client, bases[0]) or _discover_myshopify(client, bases[1])
        if shop:
            rows = _try_shopify(client, shop, brand_label, min_products)
            if rows:
                return "myshopify", rows[:min_products]

        product_urls: list[str] = []
        for base in bases[:2]:
            cand = _sitemap_urls(client, base)
            product_urls.extend([u for u in cand if _url_is_plausibly_product(u)])
            if len(product_urls) >= min_products + 100:
                break
        # de-dupe
        seen: set[str] = set()
        uniq_p: list[str] = []
        for u in product_urls:
            if u in seen:
                continue
            seen.add(u)
            uniq_p.append(u)
        out: list[dict[str, Any]] = []
        for u in uniq_p:
            if len(out) >= min_products:
                break
            try:
                r = client.get(u)
            except httpx.RequestError:
                continue
            if r.status_code != 200:
                continue
            out.append(_meta_product_row(r.text, u, brand_label))
            time.sleep(0.08)
        if out:
            return "sitemap_meta", out[:min_products]
    return "blocked", []


def _sleep_polite() -> None:
    time.sleep(0.35)


def extract_fabric(text: str) -> str:
    if not text:
        return ""
    lower = text.lower()
    found = [w for w in FABRIC_WORDS if w in lower]
    return ", ".join(dict.fromkeys(found)) if found else ""


def infer_category_from_text(title: str, desc: str, extra: str = "") -> str:
    blob = f"{title} {desc} {extra}".lower()
    tags: list[str] = []
    if re.search(r"jewel|necklace|earring|ring|bangle|pendant|bracelet|anklet", blob):
        tags.append("jewellery")
    if re.search(r"kurta|saree|lehenga|ethnic|occasion|bridal|gown|anarkali", blob):
        tags.append("ethnic wear")
    if re.search(r"rug|carpet|durrie|home|decor|linen|bed|cushion", blob):
        tags.append("home textiles")
    if re.search(r"spice|tea|food|pickle|gourmet", blob):
        tags.append("food")
    if re.search(r"ayurved|herbal|wellness", blob):
        tags.append("ayurveda")
    if not tags:
        if "women" in blob:
            tags.append("women")
        elif "men" in blob:
            tags.append("men")
        else:
            tags.append("general")
    return " / ".join(tags)


def scrape_kalki(*, min_products: int) -> list[dict[str, Any]]:
    base = "https://www.kalkifashion.com"
    out: list[dict[str, Any]] = []
    page = 1
    while len(out) < min_products:
        url = f"{base}/collections/all/products.json?page={page}"
        r = SESSION.get(url, timeout=60)
        r.raise_for_status()
        data = r.json()
        products = data.get("products") or []
        if not products:
            break
        for p in products:
            title = (p.get("title") or "").strip()
            body = p.get("body_html") or ""
            soup = BeautifulSoup(body, "html.parser")
            desc_text = soup.get_text("\n", strip=True)
            v0 = (p.get("variants") or [{}])[0]
            price_raw = v0.get("price")
            try:
                price = float(price_raw) if price_raw is not None else 0.0
            except (TypeError, ValueError):
                price = 0.0
            handle = p.get("handle") or ""
            out.append(
                {
                    "brand": "Kalki Fashion",
                    "title": title,
                    "description": desc_text,
                    "fabric": extract_fabric(f"{title} {desc_text}"),
                    "category": (p.get("product_type") or "").strip()
                    or infer_category_from_text(title, desc_text),
                    "price": price,
                    "url": f"{base}/products/{handle}" if handle else "",
                }
            )
            if len(out) >= min_products:
                break
        page += 1
        _sleep_polite()
    return out


def jaypore_collect_urls(min_products: int) -> list[str]:
    urls: list[str] = []
    need = min_products + 80
    for i in range(1, 6):
        sm = f"https://www.jaypore.com/sitemap-products{i:02d}.xml"
        r = SESSION.get(sm, timeout=120)
        r.raise_for_status()
        root = ET.fromstring(r.content)
        for loc in root.findall("sm:url/sm:loc", NS):
            u = loc.text or ""
            if JAYPORE_URL_FILTER.search(u):
                urls.append(u)
        _sleep_polite()
        if len(urls) >= need:
            break
    # Stable de-dupe while preserving order
    seen: set[str] = set()
    deduped: list[str] = []
    for u in urls:
        if u in seen:
            continue
        seen.add(u)
        deduped.append(u)
    return deduped[:need]


def scrape_jaypore(*, min_products: int) -> list[dict[str, Any]]:
    urls = jaypore_collect_urls(min_products)
    out: list[dict[str, Any]] = []
    for u in urls:
        if len(out) >= min_products:
            break
        r = SESSION.get(u, timeout=60)
        if r.status_code != 200:
            continue
        soup = BeautifulSoup(r.text, "html.parser")
        og_title = ""
        og_desc = ""
        for m in soup.find_all("meta"):
            prop = m.get("property") or ""
            if prop == "og:title":
                og_title = (m.get("content") or "").strip()
            if prop == "og:description":
                og_desc = (m.get("content") or "").strip()
        meta_desc = ""
        m2 = soup.find("meta", attrs={"name": "description"})
        if m2 and m2.get("content"):
            meta_desc = m2["content"].strip()
        description = meta_desc or og_desc
        title = og_title
        if title.lower().startswith("shop jaypore "):
            title = title[len("shop jaypore ") :].strip()
        # Drop trailing SKU-ish numeric token from og title if present
        title = re.sub(r"\s+\d{6,}$", "", title).strip()
        out.append(
            {
                "brand": "Jaypore",
                "title": title,
                "description": description,
                "fabric": extract_fabric(f"{title} {description}"),
                "category": infer_category_from_text(title, description),
                "price": 0,
                "url": u,
            }
        )
        _sleep_polite()
    return out


def tribe_category_paths() -> list[str]:
    r = SESSION.get("https://www.tribeamrapali.com/collections", timeout=60)
    r.raise_for_status()
    soup = BeautifulSoup(r.text, "html.parser")
    paths: set[str] = set()
    for a in soup.find_all("a", href=True):
        h = a["href"].split("?")[0].strip("/")
        if re.match(r"^(tribal|traditional|contemporary)(-[a-z0-9\-]+)?$", h, re.I):
            paths.add(h)
    return sorted(paths)


def tribe_seoid_for_path(path: str) -> int | None:
    r = SESSION.get(f"https://www.tribeamrapali.com/{path}", timeout=60)
    if r.status_code != 200:
        return None
    m = re.search(r"SEOID:\s*(\d+)", r.text)
    return int(m.group(1)) if m else None


def scrape_tribe(*, min_products: int) -> list[dict[str, Any]]:
    by_id: dict[int, dict[str, Any]] = {}
    referer_base = "https://www.tribeamrapali.com/"
    post_url = "https://www.tribeamrapali.com/CatalogSEO/getItemsFromDB"

    for path in tribe_category_paths():
        if len(by_id) >= min_products:
            break
        seoid = tribe_seoid_for_path(path)
        _sleep_polite()
        if seoid is None:
            continue
        page = 1
        while True:
            if len(by_id) >= min_products:
                break
            data = {
                "SEOID": seoid,
                "SearchText": "",
                "Page": page,
                "Material": "",
                "Look": "",
                "Finish": "",
                "ByType": "",
                "CollectionName": "",
                "PriceFrom": "",
                "PriceTill": "",
                "Colors": "",
                "Genre": "",
                "NoOfPrduct": 28,
                "Sort": "",
                "PriceSearchRangeID": 0,
            }
            r = SESSION.post(
                post_url,
                data=data,
                timeout=60,
                headers={"Referer": f"{referer_base}{path}"},
            )
            if r.status_code != 200:
                break
            try:
                payload = r.json()
            except json.JSONDecodeError:
                break
            items = payload.get("ListOfItems") or []
            if not items:
                break
            for item in items:
                pid = int(item.get("IDProduct") or 0)
                if pid in by_id:
                    continue
                name = (item.get("ProductName") or "").strip()
                desc = (item.get("ProductDescription") or "").strip()
                short = (item.get("ProductDescriptionShort") or "").strip()
                full_desc = f"{desc}\n\n{short}".strip()
                metal = item.get("CatalogBaseMetal") or ""
                material = item.get("ProductMaterial") or ""
                fabric_bits = extract_fabric(f"{name} {full_desc} {metal} {material}")
                if not fabric_bits and metal:
                    fabric_bits = str(metal).strip()
                if material and material.lower() not in (fabric_bits or "").lower():
                    fabric_bits = ", ".join([x for x in (fabric_bits, str(material).strip()) if x])
                look = item.get("ProductLook") or ""
                ptype = item.get("ProductType") or ""
                category = " / ".join([x for x in (ptype, look, "jewellery") if x])
                price = float(item.get("PriceToShowDiscounted_INR") or item.get("PriceToShow") or 0)
                key = item.get("SEOURLKey") or ""
                url = f"https://www.tribeamrapali.com/{key}" if key else ""
                by_id[pid] = {
                    "brand": "Tribe Amrapali",
                    "title": name,
                    "description": full_desc,
                    "fabric": fabric_bits,
                    "category": category,
                    "price": price,
                    "url": url,
                }
            pages_total = int(payload.get("PagesTotal") or 1)
            if page >= pages_total:
                break
            page += 1
            _sleep_polite()

    return list(by_id.values())[:min_products]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "target",
        choices=["kalki", "jaypore", "tribe", "all", "brands15"],
        help="Which site(s) to scrape.",
    )
    parser.add_argument(
        "--min-products",
        type=int,
        default=300,
        help="Minimum rows to collect per site (default 300).",
    )
    args = parser.parse_args()
    OUT_DIR.mkdir(parents=True, exist_ok=True)

    if args.target == "brands15":
        print("# Part A — 15 brand batch (Shopify → myshopify → sitemap/meta)\n", flush=True)
        for domain, slug, label in BRANDS_15:
            mode, rows = scrape_brand_domain(
                domain=domain, brand_label=label, min_products=args.min_products
            )
            path = OUT_DIR / f"{slug}.json"
            path.write_text(
                json.dumps(rows, indent=2, ensure_ascii=False) + "\n",
                encoding="utf-8",
            )
            status = "scraped" if rows else "blocked"
            print(f"{slug}\t{domain}\t{status}\t{mode}\t{len(rows)}\t→ {path}", flush=True)
            if len(rows) < args.min_products and rows:
                print(f"  warning: only {len(rows)} of target {args.min_products}", flush=True)
        return 0

    jobs = []
    if args.target in ("kalki", "all"):
        jobs.append(("kalki", OUT_DIR / "kalki_fashion.json", lambda: scrape_kalki(min_products=args.min_products)))
    if args.target in ("jaypore", "all"):
        jobs.append(("jaypore", OUT_DIR / "jaypore.json", lambda: scrape_jaypore(min_products=args.min_products)))
    if args.target in ("tribe", "all"):
        jobs.append(("tribe", OUT_DIR / "tribe_amrapali.json", lambda: scrape_tribe(min_products=args.min_products)))

    for label, path, fn in jobs:
        rows = fn()
        path.write_text(json.dumps(rows, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        print(f"{label}: wrote {len(rows)} rows → {path}")
        if len(rows) < args.min_products:
            print(f"  warning: fewer than --min-products ({args.min_products})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
