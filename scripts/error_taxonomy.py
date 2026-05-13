#!/usr/bin/env python3
"""Classify Landed benchmark failures: retrieval vs reasoning vs (optional) corpus gap.

Reads `data/eval/results_atlas_india_landed.json` (or --input) and writes
`data/eval/error_taxonomy_india_cbp.json`.

Requires each failure row to include `retrieved_hs_hits` / `precedent_hits` unless
you re-ran `run_benchmark.py --store-retrieval` and replaced the results file.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def hs4_from_string(code: str | None) -> str:
    if not code:
        return ""
    digits = "".join(c for c in str(code) if c.isdigit())
    return digits[:4] if len(digits) >= 4 else ""


def _norm_hs(s: str) -> str:
    return re.sub(r"\D", "", s or "")


def expected_heading_in_text(exp4: str, text: str) -> bool:
    if not exp4 or len(exp4) != 4:
        return False
    blob = text or ""
    if re.search(rf"\b{re.escape(exp4)}\b", blob):
        return True
    # dotted forms 6110.xx
    if re.search(rf"\b{re.escape(exp4)}\.", blob):
        return True
    return False


def hit_contains_expected(hit: dict[str, Any], exp4: str) -> bool:
    hc = str(hit.get("hs_code") or "")
    if hs4_from_string(hc) == exp4:
        return True
    parts = [
        hit.get("document"),
        hit.get("description"),
        str(hit.get("metadata") or ""),
    ]
    return any(expected_heading_in_text(exp4, str(p)) for p in parts if p)


def precedent_contains_expected(hit: dict[str, Any], exp4: str) -> bool:
    ruled = hs4_from_string(str(hit.get("hs_code_ruled") or ""))
    if ruled == exp4:
        return True
    blob = " ".join(
        str(hit.get(k) or "")
        for k in ("document", "product_description", "ruling_reasoning", "text")
    )
    return expected_heading_in_text(exp4, blob)


def _chapter_num_fragment(ch2: str) -> str | None:
    if len(ch2) != 2 or not ch2.isdigit():
        return None
    return str(int(ch2))


def hit_contains_expected_chapter(hit: dict[str, Any], exp_chapter2: str) -> bool:
    chn = _chapter_num_fragment(exp_chapter2)
    if not chn:
        return False
    hc = str(hit.get("hs_code") or "")
    h4 = hs4_from_string(hc)
    if len(h4) >= 4 and h4[:2] == exp_chapter2:
        return True
    parts = [
        hit.get("document"),
        hit.get("description"),
        str(hit.get("metadata") or ""),
    ]
    for p in parts:
        if not p:
            continue
        blob = str(p)
        if re.search(rf"\bChapter\s+{re.escape(chn)}\b", blob):
            return True
        if re.search(rf"\bCh\.?\s*{re.escape(chn)}\b", blob, re.I):
            return True
    return False


def precedent_contains_expected_chapter(hit: dict[str, Any], exp_chapter2: str) -> bool:
    ruled = hs4_from_string(str(hit.get("hs_code_ruled") or ""))
    if len(ruled) >= 4 and ruled[:2] == exp_chapter2:
        return True
    chn = _chapter_num_fragment(exp_chapter2)
    if not chn:
        return False
    blob = " ".join(
        str(hit.get(k) or "")
        for k in ("document", "product_description", "ruling_reasoning", "text")
    )
    if re.search(rf"\bChapter\s+{re.escape(chn)}\b", blob):
        return True
    if re.search(rf"\bCh\.?\s*{re.escape(chn)}\b", blob, re.I):
        return True
    return False


def bundle_has_expected_chapter(
    exp_chapter2: str,
    rh: list[dict[str, Any]] | None,
    ph: list[dict[str, Any]] | None,
) -> bool:
    for h in rh or []:
        if isinstance(h, dict) and hit_contains_expected_chapter(h, exp_chapter2):
            return True
    for p in ph or []:
        if isinstance(p, dict) and precedent_contains_expected_chapter(p, exp_chapter2):
            return True
    return False


def bundle_has_expected(
    exp4: str,
    rh: list[dict[str, Any]] | None,
    ph: list[dict[str, Any]] | None,
) -> bool:
    for h in rh or []:
        if isinstance(h, dict) and hit_contains_expected(h, exp4):
            return True
    for p in ph or []:
        if isinstance(p, dict) and precedent_contains_expected(p, exp4):
            return True
    return False


def corpus_has_heading_metadata(vector_store: Path, exp4: str) -> bool | None:
    """Return True if hs_codes_full has any doc whose heading or hs_code starts with exp4."""
    if not vector_store.exists():
        return None
    try:
        from src.rag.vector_store import get_client, get_collection_full
    except ImportError:
        return None

    try:
        client = get_client(vector_store)
        col = get_collection_full(client)
        data = col.get(include=["metadatas"])
        metas = data.get("metadatas") or []
        for m in metas:
            if not isinstance(m, dict):
                continue
            hdg = _norm_hs(str(m.get("heading", "")))[:4]
            sc = _norm_hs(str(m.get("hs_code", "")))[:4]
            if hdg == exp4 or sc == exp4:
                return True
        return False
    except Exception:
        return None


def label_failure(
    row: dict[str, Any],
    *,
    vector_store: Path | None,
    by_chapter: bool = False,
) -> tuple[str, dict[str, Any]]:
    exp4 = str(row.get("expected_hs4") or "")
    rh_raw = row.get("retrieved_hs_hits")
    ph_raw = row.get("precedent_hits")
    rh = rh_raw if isinstance(rh_raw, list) else []
    ph = ph_raw if isinstance(ph_raw, list) else []
    note_rerun_global = (
        "Re-run: python3 scripts/run_benchmark.py --system landed "
        "--store-retrieval (or --log-retrieval)"
    )

    if "retrieved_hs_hits" not in row and "precedent_hits" not in row:
        return "unknown_no_retrieval_log", {"note": note_rerun_global}

    exp_chapter2 = exp4[:2] if len(exp4) == 4 else ""
    if by_chapter and exp_chapter2:
        rh_empty = rh_raw is None or rh_raw == []
        ph_empty = ph_raw is None or ph_raw == []
        if rh_empty and ph_empty:
            return "unknown_no_retrieval_log", {
                "note": "Empty retrieved_hs_hits/precedent_hits in response — often accompanies API "
                "fallback (9999.xx) if the classifier did not return debug vectors.",
            }

        ch_in = bundle_has_expected_chapter(exp_chapter2, rh, ph)
        if ch_in:
            return "reasoning_failure", {
                "rationale": "Ground-truth chapter (2-digit) appears in retrieved tariff or precedent signals"
            }
        return "retrieval_failure", {
            "rationale": "Ground-truth chapter (2-digit) not found among retrieved tariff/precedent signals",
            "taxonomy": "chapter2",
        }

    in_bundle = bundle_has_expected(exp4, rh, ph)
    if in_bundle:
        return "reasoning_failure", {"rationale": "Expected 4-digit heading present in retrieved tariff or precedent text"}

    corp: bool | None = None
    if vector_store:
        corp = corpus_has_heading_metadata(vector_store, exp4)
    if corp is False:
        return "corpus_gap", {
            "rationale": "Expected heading not found in retrieved top-k AND no hs_codes_full row for this heading in Chroma",
        }
    if corp is True:
        return "retrieval_failure", {
            "rationale": "Heading exists in embedded tariff library but was not in the pipeline's retrieved set for this query",
        }
    return "retrieval_failure", {
        "rationale": "Expected heading not found in retrieved docs (corpus membership not checked — pass --vector-store)",
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument(
        "--input",
        type=Path,
        default=ROOT / "data/eval/results_atlas_india_landed.json",
    )
    ap.add_argument(
        "--output",
        type=Path,
        default=ROOT / "data/eval/error_taxonomy_india_cbp.json",
    )
    ap.add_argument(
        "--vector-store",
        type=Path,
        default=ROOT / "data/chroma_db",
        help="Enables corpus_gap vs retrieval_failure split via Chroma metadata scan",
    )
    ap.add_argument(
        "--label-by-chapter",
        action="store_true",
        help=(
            "Use 2-digit chapter signal (TASK 3 India D2C): retrieval if chapter missing from hits, "
            "reasoning if chapter present but HS4 prediction wrong."
        ),
    )
    ap.add_argument(
        "--allow-unknown-retrieval",
        action="store_true",
        help="Exit 0 even when some rows lack retrieved_hs_hits (still writes taxonomy JSON)",
    )
    args = ap.parse_args()

    doc = json.loads(args.input.read_text(encoding="utf-8"))
    rows = doc.get("results") or []
    failures = [r for r in rows if not r.get("match4") and not r.get("error")]

    out_items: list[dict[str, Any]] = []
    counts: dict[str, int] = {}

    vs = args.vector_store if args.vector_store.exists() else None

    for r in failures:
        label, meta = label_failure(r, vector_store=vs, by_chapter=args.label_by_chapter)
        counts[label] = counts.get(label, 0) + 1
        out_items.append(
            {
                "id": r.get("id"),
                "title": (r.get("title") or "")[:200],
                "expected_hs4": r.get("expected_hs4"),
                "got_hs4": r.get("got_hs4"),
                "label": label,
                **meta,
            }
        )

    n = len(failures)
    summary_pct = {k: round(100 * v / n, 1) if n else 0.0 for k, v in counts.items()}

    out: dict[str, Any] = {
        "source_results": str(args.input.resolve()),
        "failure_count": n,
        "summary_counts": counts,
        "summary_pct": summary_pct,
        "items": out_items,
    }
    if args.label_by_chapter:
        out["taxonomy_mode"] = "chapter2_signal"
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({"written": str(args.output), "summary_counts": counts, "summary_pct": summary_pct}, indent=2))

    if any(x["label"] == "unknown_no_retrieval_log" for x in out_items):
        print(
            "\nSome rows lack retrieval payloads. Re-run benchmark with --store-retrieval "
            "(or --log-retrieval).",
            file=sys.stderr,
        )
        return 0 if args.allow_unknown_retrieval else 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
