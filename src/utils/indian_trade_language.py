"""Load Indian trade colloquial → HS-oriented hints from ``data/indian_trade_language.json``."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

_VOCAB_CACHE: dict[str, Any] | None = None
_VOCAB_PATH_mtime: float | None = None


def vocab_path(data_dir: Path) -> Path:
    return (data_dir / "indian_trade_language.json").resolve()


def load_vocab(data_dir: Path) -> dict[str, Any]:
    """Load vocabulary JSON; empty dict if missing."""
    global _VOCAB_CACHE, _VOCAB_PATH_mtime
    path = vocab_path(data_dir)
    if not path.is_file():
        return {}
    try:
        mtime = path.stat().st_mtime
    except OSError:
        mtime = None
    if _VOCAB_CACHE is not None and mtime is not None and mtime == _VOCAB_PATH_mtime:
        return _VOCAB_CACHE
    with path.open(encoding="utf-8") as f:
        _VOCAB_CACHE = json.load(f)
    _VOCAB_PATH_mtime = mtime
    return _VOCAB_CACHE


def invalidate_vocab_cache() -> None:
    global _VOCAB_CACHE, _VOCAB_PATH_mtime
    _VOCAB_CACHE = None
    _VOCAB_PATH_mtime = None


def _hs_chapters_from_code(hs: str) -> list[str]:
    d = "".join(c for c in str(hs) if c.isdigit())
    if len(d) < 2:
        return []
    ch = d[:2]
    return [ch]


def chapters_for_high_confidence_patterns(text: str, data_dir: Path) -> list[str]:
    """Return unique 2-digit chapter strings implied by high-confidence product patterns."""
    v = load_vocab(data_dir)
    pmap = v.get("product_pattern_mapping") or {}
    if not pmap:
        return []
    t = (text or "").lower()
    chapters: set[str] = set()
    for pat in sorted(pmap.keys(), key=len, reverse=True):
        if pat not in t:
            continue
        row = pmap[pat]
        if str(row.get("confidence", "")).lower() != "high":
            continue
        hs = row.get("hs_code") or ""
        for ch in _hs_chapters_from_code(str(hs)):
            chapters.add(ch)
    return sorted(chapters)


def format_for_material_prompt(text: str, data_dir: Path, *, max_chars: int = 3500) -> str:
    """Bullet list of term → formal mappings for terms that appear in ``text``."""
    v = load_vocab(data_dir)
    rows = v.get("term_mapping") or []
    if not rows:
        return "(No indian_trade_language.json on file.)"
    blob_lower = f" {str(text or '').lower()} "
    lines: list[str] = []
    n_chars = 0
    for entry in rows:
        term = str(entry.get("term", "")).strip().lower()
        if len(term) < 2:
            continue
        boundary = re.compile(rf"(?<!\w){re.escape(term)}(?!\w)", re.I)
        if not boundary.search(blob_lower):
            continue
        formal = str(entry.get("formal_term", "")).strip()
        cat = str(entry.get("category", "")).strip()
        line = f"- **{term}** → {formal} ({cat})"
        lines.append(line)
        n_chars += len(line) + 1
        if n_chars >= max_chars:
            break
    if not lines:
        return "(No vocabulary terms matched this product text.)"
    return "\n".join(lines)


def format_compact_for_classification(data_dir: Path, *, max_lines: int = 25) -> str:
    """Short pattern → HS hints for classification prompt (optional future use)."""
    v = load_vocab(data_dir)
    pmap = v.get("product_pattern_mapping") or {}
    if not pmap:
        return ""
    lines: list[str] = []
    for pat, row in list(pmap.items())[:max_lines]:
        if str(row.get("confidence", "")).lower() != "high":
            continue
        lines.append(f"- '{pat}' often maps near HS {row.get('hs_code', '')}")
    return "\n".join(lines)
