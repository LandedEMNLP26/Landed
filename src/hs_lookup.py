"""Resolve HS descriptions from local chapter JSON (data/hs_codes_full)."""

from __future__ import annotations

import json
import re
from functools import lru_cache
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HS_DIR = ROOT / "data" / "hs_codes_full"


def _digits(hs_code: str) -> str:
    return "".join(c for c in str(hs_code) if c.isdigit())


@lru_cache(maxsize=256)
def _load_chapter_json(path_str: str) -> dict | None:
    path = Path(path_str)
    if not path.is_file():
        return None
    try:
        with path.open(encoding="utf-8") as f:
            return json.load(f)
    except (OSError, json.JSONDecodeError):
        return None


def _chapter_path_for_digits(query: str) -> Path | None:
    if len(query) < 2:
        return None
    try:
        num = int(query[:2])
    except ValueError:
        return None
    p = HS_DIR / f"chapter_{num:02d}.json"
    return p if p.is_file() else None


def _items_from_chapter(data: dict) -> list[dict]:
    if isinstance(data, list):
        return [x for x in data if isinstance(x, dict)]
    raw = data.get("documents") or data.get("items") or data.get("codes") or []
    return [x for x in raw if isinstance(x, dict)]


def _description_from_item(item: dict) -> str:
    raw = (item.get("description") or item.get("desc") or "").strip()
    if raw.lower() == "unknown":
        raw = ""
    if raw:
        return raw
    h = (item.get("heading_description") or "").strip()
    s = (item.get("subheading_description") or "").strip()
    if h and s:
        return f"{h} — {s}"
    return h or s


def _candidate_codes(item: dict) -> list[str]:
    seen: set[str] = set()
    out: list[str] = []
    for key in ("hs_code_full", "hs_code", "code"):
        v = item.get(key)
        if v is None:
            continue
        d = _digits(str(v))
        if len(d) >= 4 and d not in seen:
            seen.add(d)
            out.append(d)
    return out


def lookup_hs_description(hs_code: str) -> str:
    """Best-effort description from chapter corpus; empty if not found."""
    query = _digits(hs_code)
    if len(query) < 4:
        return ""
    path = _chapter_path_for_digits(query)
    if not path:
        return ""
    data = _load_chapter_json(str(path.resolve()))
    if not data:
        return ""
    items = _items_from_chapter(data)
    best: dict | None = None
    best_len = 0
    for item in items:
        for c in _candidate_codes(item):
            if query.startswith(c) and len(c) > best_len:
                best_len = len(c)
                best = item
    if not best:
        return ""
    return _description_from_item(best)


def chapter_meaning_line(hs_code: str) -> str:
    """Chapter title from corpus search_text, e.g. Chapter 62 — …"""
    query = _digits(hs_code)
    if len(query) < 2:
        return ""
    path = _chapter_path_for_digits(query)
    if not path:
        return ""
    data = _load_chapter_json(str(path.resolve()))
    if not data:
        return ""
    ch = str(data.get("chapter", query[:2])).strip()
    items = _items_from_chapter(data)
    for item in items:
        st = item.get("search_text") or ""
        for line in st.split("\n"):
            line = line.strip()
            m = re.match(r"^Chapter\s+(\d+)\s+(.+)$", line)
            if m:
                return f"Chapter {m.group(1)} — {m.group(2).strip()}"
    if ch.isdigit():
        return f"Chapter {int(ch):02d}"
    return ""


def enrich_hs_description(hs_code: str, current: str | None) -> str:
    """Never return 'Unknown'; prefer corpus lines, then chapter title."""
    cur = (current or "").strip()
    t = cur.lower()
    if t and t not in ("unknown", "other"):
        return cur
    looked = lookup_hs_description(hs_code)
    if looked:
        return looked
    fb = chapter_meaning_line(hs_code)
    if fb:
        return fb
    return "HS classification — see tariff code above."
