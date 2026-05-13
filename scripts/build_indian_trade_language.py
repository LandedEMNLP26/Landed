#!/usr/bin/env python3
"""Build ``data/indian_trade_language.json`` from ``data/d2c_products/*.json``.

Run after D2C scrapes. Section 1 merges corpus term frequencies (≥3) with
curated HS-oriented metadata for Indian retail language.
"""

from __future__ import annotations

import json
import re
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
D2C_DIR = ROOT / "data" / "d2c_products"
OUT = ROOT / "data" / "indian_trade_language.json"

STOP = frozenset(
    """
    the and for are but not you all any can had her was one our out day get has him his how
    its may new now old see two way who boy did let put say she too use with this that from
    your more will just like into than then them made make over such only come also most here
    each what when which their there these those have been some them than then very shop buy
    online size color free cod easy returns women men kids piece set pack home hand made
    inch inches cm gms gram grams ml ltr""".split()
)

# Curated metadata for must-have and high-signal terms (formal wording is HS-facing, not legal advice).
TERM_SEED: dict[str, dict[str, object]] = {
    "kurti": {
        "formal_term": "Women's woven blouse / upper garment of textile (not knitted), ethnic tunic length",
        "category": "garment",
        "hs_chapters": ["62"],
        "common_hs_codes": ["6206", "6204"],
        "disambiguation": "If only fabric piece/unstitched length → Ch.52–55; finished women's woven top → 6206; knitted → 6106.",
    },
    "kurta": {
        "formal_term": "Men's or women's woven upper garment of textile (tunic / shirt style)",
        "category": "garment",
        "hs_chapters": ["62", "61"],
        "common_hs_codes": ["6205", "6206", "6105", "6106"],
        "disambiguation": "Men's woven kurta 6205; women's woven 6206; knitted variants 61xx.",
    },
    "saree": {
        "formal_term": "Unstitched woven textile length (sari), primarily silk or cotton",
        "category": "textile",
        "hs_chapters": ["52", "50", "58"],
        "common_hs_codes": ["5208", "5007", "5809"],
        "disambiguation": "Unstitched saree is FABRIC, not 62 clothing; silk value → 50/ silk chapter; cotton → 5208 etc.",
    },
    "dupatta": {
        "formal_term": "Unstitched lightweight textile length / stole form; may be finished scarf",
        "category": "textile / accessory",
        "hs_chapters": ["62", "52", "50"],
        "common_hs_codes": ["6214", "6304", "5208", "5007"],
        "disambiguation": "Finished scarf/stole of textiles 6214; mere fabric piece → fabric chapters.",
    },
    "salwar": {
        "formal_term": "Women's lower garment or coordinate piece (often with kameez set)",
        "category": "garment",
        "hs_chapters": ["62"],
        "common_hs_codes": ["6204", "6206"],
        "disambiguation": "Complete 'salwar suit' set leans 6204/6206 by construction and gender.",
    },
    "lehenga": {
        "formal_term": "Women's skirt / ensemble piece of woven textile; ethnic occasion wear",
        "category": "garment",
        "hs_chapters": ["62"],
        "common_hs_codes": ["6204", "6206"],
        "disambiguation": "Skirt vs lower textile length — finished garment → 62.",
    },
    "anarkali": {
        "formal_term": "Women's flared ethnic dress / long kurta style woven garment",
        "category": "garment",
        "hs_chapters": ["62"],
        "common_hs_codes": ["6204", "6206"],
        "disambiguation": "Treat as finished dress/suit component per cut (woven 62 vs knitted 61).",
    },
    "churidar": {
        "formal_term": "Close-fitting lower garment (leg wear) of textile, ethnic coordinate",
        "category": "garment",
        "hs_chapters": ["62"],
        "common_hs_codes": ["6204", "6206"],
        "disambiguation": "Part of coordinated suit; classify with ensemble if presented together.",
    },
    "sharara": {
        "formal_term": "Women's wide-leg ethnic lower garment / palazzo-style of textile",
        "category": "garment",
        "hs_chapters": ["62"],
        "common_hs_codes": ["6204", "6206"],
        "disambiguation": "Finished garment → Ch.62 unless knitted.",
    },
    "palazzo": {
        "formal_term": "Women's loose trousers of textile (woven or knitted)",
        "category": "garment",
        "hs_chapters": ["62", "61"],
        "common_hs_codes": ["6204", "6206", "6104"],
        "disambiguation": "Woven vs knit determines 61 vs 62.",
    },
    "sherwani": {
        "formal_term": "Men's formal ethnic long coat / upper garment tailored of textile",
        "category": "garment",
        "hs_chapters": ["62", "61"],
        "common_hs_codes": ["6203", "6201"],
        "disambiguation": "Outerwear vs shirt — often men's suit-type 6203 when tailored coat.",
    },
    "jhumka": {
        "formal_term": "Imitation or fine metal earrings (bell/dome style) — jewelry article",
        "category": "jewellery",
        "hs_chapters": ["71"],
        "common_hs_codes": ["7117", "7113"],
        "disambiguation": "Base metal / imitation → 7117; precious metal → 7113.",
    },
    "bangles": {
        "formal_term": "Bracelets / rigid wrist rings (precious, imitation, lac, glass)",
        "category": "jewellery",
        "hs_chapters": ["71"],
        "common_hs_codes": ["7117", "7113", "7018"],
        "disambiguation": "Lac/glass/base metal → often 7117; articles of glass may be 70 chapter.",
    },
    "maang": {
        "formal_term": "Forehead jewelry ornament (often part of bridal set)",
        "category": "jewellery",
        "hs_chapters": ["71"],
        "common_hs_codes": ["7117", "7113"],
        "disambiguation": "Match metal/value: imitation vs precious.",
    },
    "tikka": {
        "formal_term": "Forehead pendant / hairline jewelry",
        "category": "jewellery",
        "hs_chapters": ["71"],
        "common_hs_codes": ["7117", "7113"],
        "disambiguation": "With 'maang' phrase → same as maang tikka ornament.",
    },
    "necklace": {
        "formal_term": "Neck chain / string of jewelry (precious or imitation)",
        "category": "jewellery",
        "hs_chapters": ["71"],
        "common_hs_codes": ["7113", "7117"],
        "disambiguation": "Material drives chapter subheading within 71.",
    },
    "earring": {
        "formal_term": "Ear ornaments (pairs)",
        "category": "jewellery",
        "hs_chapters": ["71"],
        "common_hs_codes": ["7113", "7117"],
        "disambiguation": "Sterling/precious vs plated base metal.",
    },
    "diya": {
        "formal_term": "Small lamp / oil lamp article (often brass or clay) for decorative or ritual use",
        "category": "home / metal / ceramic",
        "hs_chapters": ["83", "69", "94"],
        "common_hs_codes": ["8306", "6913"],
        "disambiguation": "Ornamental metal household article 8306; ornamental ceramic 6913; lighting fixtures differ.",
    },
    "thali": {
        "formal_term": "Plate / tray (metal, steel, silver-plated decorative)",
        "category": "household metal",
        "hs_chapters": ["73", "74", "83"],
        "common_hs_codes": ["7323", "7418", "8306"],
        "disambiguation": "Functional tableware vs ornamental; material chapter matters.",
    },
    "idol": {
        "formal_term": "Religious / decorative statuette (metal, stone, wood, resin)",
        "category": "handicraft",
        "hs_chapters": ["83", "44", "69", "39"],
        "common_hs_codes": ["8306", "4420", "6913", "3926"],
        "disambiguation": "Original sculpture art vs mass craft article; material + function.",
    },
    "figurine": {
        "formal_term": "Small decorative statuette / collectible",
        "category": "handicraft",
        "hs_chapters": ["83", "39", "69", "44"],
        "common_hs_codes": ["8306", "3926", "6913", "4420"],
        "disambiguation": "Mass-produced ornamental art → material chapter, not Ch.97 unless original art rules met.",
    },
    "vase": {
        "formal_term": "Container for flowers — ceramic, glass, or metal ornamental",
        "category": "home",
        "hs_chapters": ["69", "70", "83"],
        "common_hs_codes": ["6913", "7013", "8306"],
        "disambiguation": "Ceramic vs glass vs base metal governs chapter.",
    },
    "bowl": {
        "formal_term": "Table / serving bowl (material drives chapter)",
        "category": "household",
        "hs_chapters": ["69", "39", "74"],
        "common_hs_codes": ["6912", "3924", "7418"],
        "disambiguation": "Ceramic tableware vs plastic vs copper/brass.",
    },
    "turmeric": {
        "formal_term": "Dried Curcuma spice (ground or whole)",
        "category": "food / spice",
        "hs_chapters": ["09"],
        "common_hs_codes": ["0910"],
        "disambiguation": "Spice as such → 0910 series; formulated mixes may differ.",
    },
    "saffron": {
        "formal_term": "Crocus sativus stigma spice threads (kesar)",
        "category": "food / spice",
        "hs_chapters": ["09"],
        "common_hs_codes": ["0910"],
        "disambiguation": "Pure spice vs extract in carrier may shift to other 09/ headings.",
    },
    "cardamom": {
        "formal_term": "Elettaria / Amomum cardamom pods / spice",
        "category": "food / spice",
        "hs_chapters": ["09"],
        "common_hs_codes": ["0908", "0910"],
        "disambiguation": "Green/black vanilla-like uses — still spice chapter.",
    },
    "masala": {
        "formal_term": "Ground mixed spices blend (garam masala, chai masala, etc.)",
        "category": "food / spice",
        "hs_chapters": ["09"],
        "common_hs_codes": ["0910"],
        "disambiguation": "Mixed spices 0910 vs single-spice lines; tea-flavour mixes still watch tea 0902 naming.",
    },
    "pickle": {
        "formal_term": "Preserved vegetable / fruit preparation (achar)",
        "category": "food",
        "hs_chapters": ["20"],
        "common_hs_codes": ["2001"],
        "disambiguation": "Preserved vs fresh produce; vinegar / oil based preparations.",
    },
    "attar": {
        "formal_term": "Natural perfume concentrate / essential oil blend (ittar)",
        "category": "fragrance",
        "hs_chapters": ["33"],
        "common_hs_codes": ["3301", "3303"],
        "disambiguation": "Essential oil vs prepared perfume spray — 3301 vs 3303 presentation.",
    },
    "ubtan": {
        "formal_term": "Traditional cosmetic / body paste (often flour, herbs, sandal, turmeric for skin)",
        "category": "cosmetic",
        "hs_chapters": ["33"],
        "common_hs_codes": ["3304", "3307"],
        "disambiguation": "Skin-care preparation 3304 vs other beauty/bath 33 headings.",
    },
}

PRODUCT_PATTERNS: dict[str, dict[str, str]] = {
    "salwar suit": {"hs_code": "6204", "confidence": "high"},
    "salwar kameez": {"hs_code": "6204", "confidence": "high"},
    "anarkali": {"hs_code": "6204", "confidence": "high"},
    "anarkali suit": {"hs_code": "6204", "confidence": "high"},
    "kurti": {"hs_code": "6206", "confidence": "high"},
    "saree silk": {"hs_code": "5007", "confidence": "high"},
    "silk saree": {"hs_code": "5007", "confidence": "high"},
    "saree cotton": {"hs_code": "5208", "confidence": "medium"},
    "cotton saree": {"hs_code": "5208", "confidence": "medium"},
    "diya brass": {"hs_code": "8306", "confidence": "high"},
    "brass diya": {"hs_code": "8306", "confidence": "high"},
    "jhumka": {"hs_code": "7117", "confidence": "high"},
    "jhumki": {"hs_code": "7117", "confidence": "high"},
    "oxidised silver": {"hs_code": "7117", "confidence": "medium"},
    "oxidized silver": {"hs_code": "7117", "confidence": "medium"},
}

DISAMB_RULES: list[dict[str, str]] = [
    {
        "id": "1",
        "title": "Finished garment vs fabric",
        "rule": "Cotton kurta = Ch.62 (e.g. 6206) woven women's shirt — NOT cotton fabric 5208 unless selling unstitched cloth only.",
    },
    {
        "id": "2",
        "title": "Worn jewellery vs decorative metal",
        "rule": "Brass jhumka worn as earring = 7117 imitation jewellery — NOT 8306 household ornament unless sold as decor only.",
    },
    {
        "id": "3",
        "title": "Decorative brass vs functional brass",
        "rule": "Brass diya / ornamental tray = 8306-type ornamental base metal; brass telescope / optical = 9005 functional optics.",
    },
    {
        "id": "4",
        "title": "Tea vs spices",
        "rule": "All straight tea (green/black/white/CTC) = 0902; mixed spice blends / seeds = 0910 unless product is tea leaves.",
    },
    {
        "id": "5",
        "title": "Edible oil vs essential oil",
        "rule": "Coconut oil for food / cooking = 1513; coconut essential oil / cosmetic concentrate presentation often 3301.",
    },
    {
        "id": "6",
        "title": "Preserved food vs fresh",
        "rule": "Mango pickle / achar = prepared preserved veg (2001 area); fresh mango fruit = 0807.",
    },
    {
        "id": "7",
        "title": "Original art vs printed reproduction",
        "rule": "One-of-a-kind hand-painted artwork may reach 9701; printed canvas / poster reproduction = 4911.",
    },
    {
        "id": "8",
        "title": "Woven vs knitted garment",
        "rule": "Woven kurta / kurti blouse = 6206; knitted pullover style = 6106 (check fabric construction).",
    },
    {
        "id": "9",
        "title": "Bed linen vs furnishing fabric",
        "rule": "Stitched bedsheet set = 6302 bed linen; uncut furnishing fabric length = 6304 / fabric chapters.",
    },
    {
        "id": "10",
        "title": "Scarf/stole vs fabric piece",
        "rule": "Finished dupatta / stole = 6214 shawls-scarves; mere running fabric length not made up → 5212/5208 etc. by fibre.",
    },
]


def _tokenize(blob: str) -> list[str]:
    return re.findall(r"[a-z][a-z\-]{2,}", blob.lower())


def _bigrams(tokens: list[str]) -> list[str]:
    return [f"{tokens[i]} {tokens[i + 1]}" for i in range(len(tokens) - 1)]


def _corpus_texts() -> str:
    parts: list[str] = []
    if not D2C_DIR.is_dir():
        return ""
    for path in sorted(D2C_DIR.glob("*.json")):
        try:
            rows = json.loads(path.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            continue
        if not isinstance(rows, list):
            continue
        for r in rows:
            if not isinstance(r, dict):
                continue
            parts.append(str(r.get("title", "")))
            parts.append(str(r.get("description", "")))
            parts.append(str(r.get("fabric", "")))
    return "\n".join(parts)


def _infer_dynamic_entry(term: str, freq: int) -> dict[str, object]:
    t = term.lower()
    cat = "general"
    chapters: list[str] = []
    codes: list[str] = []
    formal = t.replace("-", " ") + " (Indian retail / colloquial usage)"
    dis = "Corpus-derived; confirm against function (wear / consume / display) and material."
    if re.search(r"kurt|dupat|saree|sari|lehenga|salwar|chudi|sharara|palazzo|sherwani|anarkali|ghagra", t):
        cat = "garment / textile"
        chapters = ["61", "62", "52", "50"]
    elif re.search(r"jhumk|bangle|necklace|earring|jewel|maang|tikka|pendant|ring|bracelet|anklet|nose pin", t):
        cat = "jewellery"
        chapters = ["71"]
    elif re.search(r"brass|copper|silver|metal|idol|diya|thali|urli|bowl|vase|figurine", t):
        cat = "metal / home / handicraft"
        chapters = ["83", "74", "69", "44"]
    elif re.search(r"spice|masala|tea|pickle|turmeric|atta|rice|ghee|oil|honey|coffee", t):
        cat = "food / beverage"
        chapters = ["09", "10", "20", "15", "21"]
    elif re.search(r"cream|ubtan|serum|oil|soap|scrub|shampoo|ayur|kama|forest", t):
        cat = "cosmetic / wellness"
        chapters = ["33", "30"]
    elif re.search(r"bag|wallet|belt|leather|hidesign", t):
        cat = "leather goods"
        chapters = ["42", "39"]
    return {
        "term": t,
        "formal_term": formal,
        "category": cat,
        "hs_chapters": chapters,
        "common_hs_codes": codes,
        "disambiguation": dis,
        "frequency": freq,
    }


def main() -> int:
    corpus = _corpus_texts()
    tokens = _tokenize(corpus)
    uni = Counter(tokens)
    bi_tokens = _bigrams(tokens)
    bi = Counter(bi_tokens)

    term_map: dict[str, dict[str, object]] = {}

    # Seed must-include + curated terms
    for term, meta in TERM_SEED.items():
        c = int(uni.get(term, 0))
        row = {
            "term": term,
            **{k: v for k, v in meta.items()},
            "frequency": max(c, 1),  # glossary anchors: always present
        }
        term_map[term] = row

    # Frequency ≥3 unigrams
    for w, c in uni.items():
        if c < 3 or w in STOP or len(w) < 3:
            continue
        if w in term_map:
            term_map[w]["frequency"] = c
            continue
        term_map[w] = _infer_dynamic_entry(w, c)

    # Select bigrams only for a short retail phrase whitelist (avoids exploding vocabulary size).
    bigram_whitelist = frozenset(
        """
        salwar suit salwar kameez face cream essential oil chai masala garam masala
        hand block hand embroidered block print cotton silk pure silk mulberry silk
        gold plated silver plated oxidised jewelry oxidized jewelry
        """.split()
    )
    for phrase, c in bi.items():
        if c < 3 or phrase not in bigram_whitelist:
            continue
        if phrase in term_map:
            term_map[phrase]["frequency"] = max(int(term_map[phrase].get("frequency", 0)), c)
            continue
        row = _infer_dynamic_entry(phrase, c)
        row["term"] = phrase
        term_map[phrase] = row

    # Ensure seed frequencies updated from corpus
    for term, row in list(term_map.items()):
        if term in uni:
            row["frequency"] = max(int(row.get("frequency", 0)), uni[term])

    # Merge "essential oil" and "face cream" style pharmaceuticals if present as bigram
    for key_extra in ("essential oil", "face cream"):
        if key_extra in bi and key_extra not in term_map:
            term_map[key_extra] = _infer_dynamic_entry(key_extra, bi[key_extra])
            term_map[key_extra]["formal_term"] = (
                "volatile essential oil (3301) / beauty cream (3304) depending on formulation"
                if "oil" in key_extra
                else "beauty / skin cream preparation (3304)"
            )
            term_map[key_extra]["category"] = "cosmetic / fragrance"
            term_map[key_extra]["hs_chapters"] = ["33"]
            term_map[key_extra]["common_hs_codes"] = ["3301" if "oil" in key_extra else "3304"]

    # Cap dynamic noise: keep all glossary seeds + highest-frequency remaining terms.
    seed_keys = set(TERM_SEED.keys())
    max_terms = 1200
    if len(term_map) > max_terms:
        ranked = sorted(
            term_map.items(),
            key=lambda kv: (-int(kv[1].get("frequency") or 0), str(kv[0])),
        )
        trimmed: dict[str, dict[str, object]] = {}
        for k, v in ranked:
            if k in seed_keys or len(trimmed) < max_terms:
                trimmed[k] = v
        term_map = trimmed

    out = {
        "_meta": {
            "source_glob": str(D2C_DIR / "*.json"),
            "corpus_chars": len(corpus),
        },
        "term_mapping": sorted(
            term_map.values(),
            key=lambda x: (-int(x.get("frequency") or 0), str(x.get("term"))),
        ),
        "product_pattern_mapping": PRODUCT_PATTERNS,
        "disambiguation_rules": DISAMB_RULES,
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(out, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"Wrote {OUT} with {len(term_map)} terms.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
