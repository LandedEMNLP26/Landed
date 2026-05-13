#!/usr/bin/env python3
"""Build data/hs_codes_full/ from data/hs_codes/, optional USITC HTS Excel, and chapter notes.

Does not replace legacy data/hs_codes/. Run scripts/build_vector_store.py to ingest into Chroma.
"""

from __future__ import annotations

import argparse
import csv
import json
import re
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any, Iterator

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

HS_LEGACY_DIR = ROOT / "data" / "hs_codes"
HS_FULL_DIR = ROOT / "data" / "hs_codes_full"
CHAPTER_NOTES_PATH = ROOT / "data" / "chapter_notes" / "chapter_notes.json"


def section_for_chapter(chapter: int) -> str:
    if 1 <= chapter <= 5:
        return "I"
    if 6 <= chapter <= 14:
        return "II"
    if chapter == 15:
        return "III"
    if 16 <= chapter <= 24:
        return "IV"
    if 25 <= chapter <= 27:
        return "V"
    if 28 <= chapter <= 38:
        return "VI"
    if 39 <= chapter <= 40:
        return "VII"
    if 41 <= chapter <= 43:
        return "VIII"
    if 44 <= chapter <= 46:
        return "IX"
    if 47 <= chapter <= 49:
        return "X"
    if 50 <= chapter <= 63:
        return "XI"
    if 64 <= chapter <= 67:
        return "XII"
    if 68 <= chapter <= 70:
        return "XIII"
    if chapter == 71:
        return "XIV"
    if 72 <= chapter <= 83:
        return "XV"
    if 84 <= chapter <= 85:
        return "XVI"
    if 86 <= chapter <= 89:
        return "XVII"
    if 90 <= chapter <= 92:
        return "XVIII"
    if chapter == 93:
        return "XIX"
    if 94 <= chapter <= 96:
        return "XX"
    if chapter == 97:
        return "XXI"
    return "XX"


def load_chapter_notes() -> dict[str, Any]:
    if not CHAPTER_NOTES_PATH.exists():
        return {}
    return json.loads(CHAPTER_NOTES_PATH.read_text(encoding="utf-8"))


def chapter_notes_blob_for_ch(ch: str, notes_root: dict[str, Any]) -> str:
    key = f"chapter_{int(ch):02d}"
    blob = notes_root.get(key)
    if not blob:
        return ""
    parts: list[str] = []
    for n in blob.get("notes", []):
        parts.append(str(n))
    for e in blob.get("exclusions", []):
        parts.append(f"Exclusion: {e}")
    for k in blob.get("key_distinctions", []):
        parts.append(f"Key: {k}")
    return "\n".join(parts)


def documents_from_legacy_chapter(
    path: Path,
    notes_root: dict[str, Any],
) -> list[dict[str, Any]]:
    chapter = json.loads(path.read_text(encoding="utf-8"))
    ch = str(chapter.get("chapter", "")).zfill(2)
    ch_int = int(ch) if ch.isdigit() else 0
    sec = section_for_chapter(ch_int)
    ch_title = str(chapter.get("chapter_title", ""))
    cn_block = chapter_notes_blob_for_ch(ch, notes_root)

    out: list[dict[str, Any]] = []
    for heading in chapter.get("headings", []) or []:
        h_code = str(heading.get("hs_code", "")).strip()
        h_desc = str(heading.get("description", "")).strip()
        for sub in heading.get("subheadings", []) or []:
            sc = str(sub.get("hs_code", "")).strip()
            sd = str(sub.get("description", "")).strip()
            expl = str(sub.get("explanatory_notes", "") or "")
            cls_notes = str(sub.get("classification_notes", "") or "")
            cip = sub.get("common_indian_products") or []
            indian = "; ".join(str(x) for x in cip) if cip else ""

            hs4 = "".join(c for c in h_code if c.isdigit())
            if len(hs4) >= 4:
                hs4 = hs4[:4]
            else:
                hs4 = "".join(c for c in sc if c.isdigit())[:4] if sc else ""

            hs_full = sc if sc else h_code
            if hs_full and "." not in hs_full and len(hs4) == 4:
                tail = hs_full.replace(hs4, "").lstrip(".") if hs_full.startswith(hs4) else hs_full
                hs_full = f"{hs4}.{tail}" if tail else hs4

            notes_for_text = " ".join(
                p for p in (cn_block, expl, cls_notes) if p
            )
            search_text = "\n".join(
                [
                    f"HS {hs_full} heading {hs4}",
                    f"Chapter {ch} {ch_title}",
                    h_desc,
                    sd,
                    notes_for_text,
                    f"Indian products: {indian}" if indian else "",
                ]
            )
            search_text = "\n".join(line for line in search_text.split("\n") if line.strip())

            out.append(
                {
                    "hs_code": hs4,
                    "hs_code_full": hs_full or hs4,
                    "chapter": ch,
                    "section": sec,
                    "heading_description": h_desc,
                    "subheading_description": sd,
                    "chapter_notes": cn_block,
                    "explanatory_notes": expl,
                    "search_text": search_text,
                    "indian_context": indian,
                }
            )
    return out


_HTN_RE = re.compile(r"^(\d{4})(\.\d{2}){1,3}")


def _emit_usitc_row(
    *,
    code: str,
    heading_description: str,
    subheading_description: str,
    notes_root: dict[str, Any],
    by_ch: dict[str, list[dict[str, Any]]],
) -> bool:
    hs_digits = "".join(c for c in code if c.isdigit())
    if len(hs_digits) < 8:
        return False
    ch = hs_digits[:2]
    hs4 = hs_digits[:4]
    sec = section_for_chapter(int(ch))
    parts = [p for p in code.replace(" ", "").split(".") if p]
    hs_full = ".".join(parts[:3]) if len(parts) >= 3 else code.replace(" ", "")
    cn_block = chapter_notes_blob_for_ch(ch, notes_root)
    h_desc = heading_description.strip()
    s_desc = subheading_description.strip()
    search_text = "\n".join(
        [
            f"HS {hs_full}",
            f"Chapter {ch}",
            h_desc,
            s_desc,
            cn_block,
        ]
    )
    by_ch[ch].append(
        {
            "hs_code": hs4,
            "hs_code_full": hs_full,
            "chapter": ch,
            "section": sec,
            "heading_description": h_desc,
            "subheading_description": s_desc,
            "chapter_notes": cn_block,
            "explanatory_notes": "",
            "search_text": search_text.strip(),
            "indian_context": "",
            "source": "usitc_hts",
        }
    )
    return True


def _parse_usitc_official_rows(
    row_dicts: Iterator[dict[str, Any]],
    notes_root: dict[str, Any],
) -> tuple[dict[str, list[dict[str, Any]]], int]:
    """USITC CSV / Excel-with-header layout: HTS Number, Indent, Description, ..."""
    by_ch: dict[str, list[dict[str, Any]]] = defaultdict(list)
    desc_stack: list[str] = []
    parsed_rows = 0
    for raw in row_dicts:
        indent_raw = (raw.get("Indent") or raw.get("indent") or "0").strip()
        try:
            ind = int(float(indent_raw))
        except ValueError:
            ind = 0
        hts = str(raw.get("HTS Number") or raw.get("HTSNumber") or "").strip().strip('"')
        desc = str(raw.get("Description") or "").strip()
        while len(desc_stack) <= ind:
            desc_stack.append("")
        desc_stack[ind] = desc
        desc_stack = desc_stack[: ind + 1]
        if not hts:
            continue
        heading = " | ".join(desc_stack[:ind]) if ind > 0 else ""
        if _emit_usitc_row(
            code=hts,
            heading_description=heading,
            subheading_description=desc,
            notes_root=notes_root,
            by_ch=by_ch,
        ):
            parsed_rows += 1
    return dict(by_ch), parsed_rows


def parse_usitc_hts_xlsx(path: Path) -> tuple[dict[str, list[dict[str, Any]]], int]:
    """Parse USITC HTS Excel. Recognises official CSV-style header; otherwise legacy layout.

    Returns (chapter -> documents, count of emitted 8+ digit HS lines from USITC table).
    """
    try:
        from openpyxl import load_workbook
    except ImportError:
        print(
            "openpyxl not installed; install with: python3 -m pip install openpyxl",
            file=sys.stderr,
        )
        return {}, 0

    notes_root = load_chapter_notes()
    wb = load_workbook(path, read_only=True, data_only=True)
    try:
        ws = wb.active
        row_iter = ws.iter_rows(values_only=True)
        header_row = next(row_iter, None)
        if not header_row:
            return {}, 0
        headers = [
            str(h).replace("\ufeff", "").strip() if h is not None else "" for h in header_row
        ]
        if headers and headers[0] == "HTS Number":
            keys = headers

            def gen() -> Iterator[dict[str, Any]]:
                for row in row_iter:
                    if not row:
                        continue
                    d = {}
                    for i, k in enumerate(keys):
                        if not k:
                            continue
                        v = row[i] if i < len(row) else None
                        d[k] = "" if v is None else v
                    yield d

            by_ch, n = _parse_usitc_official_rows(gen(), notes_root)
            return by_ch, n

        # --- legacy: description in last non-empty cell ---
        by_ch = defaultdict(list)
        current_heading_desc = ""
        parsed_rows = 0
        for row in ([header_row] if any(header_row) else []) + list(row_iter):
            if not row:
                continue
            cells = [str(c).strip() if c is not None else "" for c in row]
            cells = [c for c in cells if c]
            if not cells:
                continue
            first = cells[0]
            m = _HTN_RE.match(first.replace(" ", ""))
            desc = cells[-1] if len(cells) > 1 else ""
            if m:
                code = first.replace(" ", "").strip()
                if not desc and len(cells) > 2:
                    desc = cells[1]
                sub = desc
                head = current_heading_desc
                if _emit_usitc_row(
                    code=code,
                    heading_description=head,
                    subheading_description=sub,
                    notes_root=notes_root,
                    by_ch=by_ch,
                ):
                    parsed_rows += 1
            elif first and not first[0].isdigit() and desc:
                current_heading_desc = first + (" — " + desc if desc != first else "")
        return dict(by_ch), parsed_rows
    finally:
        wb.close()


def parse_usitc_hts_csv(path: Path) -> tuple[dict[str, list[dict[str, Any]]], int]:
    """Parse a USITC `hts_*_csv.csv` export (UTF-8 with BOM)."""
    notes_root = load_chapter_notes()
    text = path.read_text(encoding="utf-8-sig", errors="replace")
    lines = text.splitlines()
    reader = csv.DictReader(lines)
    return _parse_usitc_official_rows(reader, notes_root)


def _doc_key(d: dict[str, Any]) -> str:
    key = str(d.get("hs_code_full", "")).replace(" ", "")
    return key or str(d.get("hs_code", ""))


def merge_docs(
    existing: list[dict[str, Any]],
    usitc: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Prefer legacy rows when hs_code_full collides."""
    seen: set[str] = set()
    merged: list[dict[str, Any]] = []
    for d in existing:
        k = _doc_key(d)
        if not k or k in seen:
            continue
        seen.add(k)
        merged.append(d)
    for d in usitc:
        k = _doc_key(d)
        if not k or k in seen:
            continue
        seen.add(k)
        merged.append(d)
    return merged


def main() -> None:
    ap = argparse.ArgumentParser(description="Build data/hs_codes_full/ corpus JSON.")
    ap.add_argument(
        "--hts-xlsx",
        type=Path,
        default=None,
        help="Optional path to USITC HTS Excel from https://hts.usitc.gov/",
    )
    ap.add_argument(
        "--out",
        type=Path,
        default=HS_FULL_DIR,
        help="Output directory (default: data/hs_codes_full)",
    )
    args = ap.parse_args()

    notes_root = load_chapter_notes()
    by_ch: dict[str, list[dict[str, Any]]] = defaultdict(list)

    if HS_LEGACY_DIR.exists():
        for path in sorted(HS_LEGACY_DIR.glob("*.json")):
            docs = documents_from_legacy_chapter(path, notes_root)
            for d in docs:
                by_ch[d["chapter"]].append(d)

    if args.hts_xlsx and args.hts_xlsx.exists():
        print(f"Parsing USITC file: {args.hts_xlsx}", file=sys.stderr)
        if args.hts_xlsx.suffix.lower() == ".csv":
            usitc_by_ch, usitc_n = parse_usitc_hts_csv(args.hts_xlsx)
        else:
            usitc_by_ch, usitc_n = parse_usitc_hts_xlsx(args.hts_xlsx)
        print(
            f"USITC table: {usitc_n} tariff lines parsed (8+ digit HS codes).",
            file=sys.stderr,
        )
        for ch, lst in usitc_by_ch.items():
            by_ch[ch] = merge_docs(list(by_ch.get(ch, [])), lst)
    elif args.hts_xlsx:
        print(f"HTS file not found: {args.hts_xlsx} (skipping USITC)", file=sys.stderr)

    args.out.mkdir(parents=True, exist_ok=True)
    total = 0
    for n in range(1, 98):
        cc = f"{n:02d}"
        docs = list(by_ch.get(cc, []))
        doc = {
            "chapter": cc,
            "section": section_for_chapter(n),
            "documents": docs,
        }
        total += len(docs)
        out_path = args.out / f"chapter_{cc}.json"
        out_path.write_text(json.dumps(doc, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    print(
        f"Wrote 97 chapter files to {args.out} ({total} HS documents; add --hts-xlsx for 17k-scale US lines)",
        file=sys.stderr,
    )


if __name__ == "__main__":
    main()
