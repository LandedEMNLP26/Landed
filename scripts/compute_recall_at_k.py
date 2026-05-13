#!/usr/bin/env python3
"""Recall@k on stored vector retrieval (retrieved_hs_hits) across benchmark outputs."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
_SCR = ROOT / "scripts"
if str(_SCR) not in sys.path:
    sys.path.insert(0, str(_SCR))
import error_taxonomy  # noqa: E402

_hs4 = error_taxonomy.hs4_from_string
EVAL_DIR = ROOT / "data/eval"


def _pick_eval_path(*candidates: Path) -> Path:
    for p in candidates:
        if p.exists():
            return p
    return candidates[-1]


DEFAULT_RESULTS: list[tuple[str, Path]] = [
    (
        "India D2C",
        _pick_eval_path(
            ROOT / "docs/benchmark/benchmark_landed_retrieval.json",
            ROOT / "docs/benchmark/benchmark_landed.json",
        ),
    ),
    ("India CBP", ROOT / "data/eval/results_atlas_india_landed.json"),
    (
        "China CBP",
        _pick_eval_path(
            EVAL_DIR / "results_atlas_china_landed_retrieval.json",
            EVAL_DIR / "results_atlas_china_landed.json",
        ),
    ),
]


KS = (1, 3, 6, 10)


def ordered_retrieved_hs4(hits: list[Any] | None) -> list[str]:
    if not hits:
        return []
    seq: list[str] = []
    for h in hits:
        if isinstance(h, dict):
            seq.append(_hs4(str(h.get("hs_code") or "")))
        else:
            seq.append("")
    return seq


def load_rows(path: Path) -> list[dict[str, Any]]:
    doc = json.loads(path.read_text(encoding="utf-8"))
    rows = doc.get("results") or []
    return [r for r in rows if isinstance(r, dict)]


def recall_for_row(gt: str, ordered: list[str], k: int) -> bool:
    if len(gt) != 4:
        return False
    return gt in ordered[:k]


def eval_benchmark(path: Path) -> dict[str, Any]:
    rows = load_rows(path)
    evaluated: list[dict[str, Any]] = []
    n_total = len(rows)
    hits_missing: list[Any] = []
    recalls = {k: {"hit": 0, "miss": 0} for k in KS}

    valid_gt_rows = sum(1 for r in rows if len(_hs4(str(r.get("expected_hs4") or "").strip())) == 4)

    for r in rows:
        gt = _hs4(str(r.get("expected_hs4") or "").strip())
        if len(gt) != 4:
            continue
        raw_hits = r.get("retrieved_hs_hits")
        rh = raw_hits if isinstance(raw_hits, list) else None
        if rh is None or len(rh) == 0:
            hits_missing.append(r.get("id"))
            evaluated.append({"id": r.get("id"), "expected_hs4": gt, "status": "no_retrieval_hits"})
            continue

        ordered = ordered_retrieved_hs4(rh)
        top10 = ordered[:10]
        row_detail: dict[str, Any] = {
            "id": r.get("id"),
            "expected_hs4": gt,
            "retrieved_hs4_top10": top10,
            "status": "ok",
        }
        for k in KS:
            hit = recall_for_row(gt, ordered, k)
            row_detail[f"recall_at_{k}"] = hit
            if hit:
                recalls[k]["hit"] += 1
            else:
                recalls[k]["miss"] += 1
        evaluated.append(row_detail)

    n_eval = recalls[1]["hit"] + recalls[1]["miss"]
    recall_pct = {k: round(100 * recalls[k]["hit"] / n_eval, 2) if n_eval else None for k in KS}
    recall_frac = {k: (recalls[k]["hit"] / n_eval if n_eval else None) for k in KS}

    return {
        "path": str(path),
        "total_rows": n_total,
        "rows_with_expected_hs4": valid_gt_rows,
        "evaluated_rows": n_eval,
        "rows_without_retrieval_hits": len(hits_missing),
        "without_retrieval_ids_sample": hits_missing[:16],
        "recall_frac": recall_frac,
        "recall_pct": recall_pct,
        "recall_hit_counts": {f"@{k}": recalls[k]["hit"] for k in KS},
        "per_row": evaluated,
    }


def load_taxonomy(path: Path) -> tuple[dict[str, int], dict[str, float], int] | None:
    if not path.exists():
        return None
    doc = json.loads(path.read_text(encoding="utf-8"))
    sc = doc.get("summary_counts")
    pct = doc.get("summary_pct")
    fc = int(doc.get("failure_count") or 0)
    if not isinstance(sc, dict):
        return None
    counts = {str(k): int(v) for k, v in sc.items()}
    pct_d = dict(pct) if isinstance(pct, dict) else {}
    return counts, pct_d, fc


def print_paper_summary(rec_summaries: list[tuple[str, dict[str, Any]]]) -> None:
    print("\n--- Paste-ready summary: Recall@k ---\n")
    print("| Benchmark | Items (retrieval) | R@1 | R@3 | R@6 | R@10 |")
    print("|---|--:|--:|--:|--:|--:|")

    def fmt_pct(v: float | None) -> str:
        if v is None:
            return "n/a"
        return f"{v:.1f}%"

    for name, stats in rec_summaries:
        n_ev = stats.get("evaluated_rows") or 0
        wi = "-" if not n_ev else str(int(n_ev))
        rp = stats.get("recall_pct") or {}
        print(
            f"| {name} | {wi} | {fmt_pct(rp.get(1))} | {fmt_pct(rp.get(3))} | "
            f"{fmt_pct(rp.get(6))} | {fmt_pct(rp.get(10))} |"
        )

    print("\n--- Error taxonomy (India benchmarks) ---\n")
    specs = [
        ("India D2C (failures)", ROOT / "data/eval/error_taxonomy_india_d2c.json"),
        ("India CBP (failures)", ROOT / "data/eval/error_taxonomy_india_cbp.json"),
    ]
    print("| Benchmark | Failures | retrieval | reasoning | unknown | corpus_gap |")
    print("|---|---:|---:|---:|---:|---:|")

    def tax_row(title: str, tax: tuple[dict[str, int], dict[str, float], int] | None) -> None:
        if tax is None:
            print(f"| {title} | – | – | – | – | – |")
            return
        c, _pct, fc = tax
        def g(k: str) -> int:
            return c.get(k, 0)
        print(
            f"| {title} | {fc} | {g('retrieval_failure')} | {g('reasoning_failure')} | "
            f"{g('unknown_no_retrieval_log')} | {g('corpus_gap')} |"
        )

    for title, pth in specs:
        tax = load_taxonomy(pth)
        tax_row(title, tax)

    print("| China (ATLAS) | – | – | – | – | – |")
    print("\n*China: error taxonomy JSON not generated for this benchmark.*")

    pct_lines: list[str] = []
    for title, pth in specs:
        tax = load_taxonomy(pth)
        if tax is None or not tax[0]:
            continue
        c, pctd, fc = tax
        if not fc:
            continue
        sub = []
        share_keys = (
            ("retrieval_failure", "retrieval"),
            ("reasoning_failure", "reasoning"),
            ("unknown_no_retrieval_log", "unknown (no retrieval log)"),
            ("corpus_gap", "corpus_gap"),
        )
        for key, lbl in share_keys:
            if c.get(key):
                pctv = pctd.get(key)
                suf = f" ({pctv:.1f}%)" if pctv is not None else ""
                sub.append(f"{lbl}{suf}: {c[key]}")
        if sub:
            pct_lines.append(f"- {title}: " + "; ".join(sub))
    if pct_lines:
        print("\nShares among failures:")
        for line in pct_lines:
            print(line)

    orb_path = ROOT / "data/eval/exp_g_significance.json"
    try:
        exp_g = json.loads(orb_path.read_text(encoding="utf-8"))
        orb = exp_g.get("oracle_vs_rag_bootstrap")
        if isinstance(orb, dict):
            print("\n--- Paired bootstrap: Oracle minus RAG (India CBP, n=53) ---\n")
            prop = orb.get("prop_oracle_gt_rag")
            ci = orb.get("bootstrap_oracle_minus_rag_acc_pct_CI95")
            mn = orb.get("mean_bootstrap_oracle_minus_rag_acc_pct")
            print(f"P(bootstrap oracle acc > rag acc) ≈ {prop}")
            print(f"95% bootstrap CI on oracle_acc − rag_acc (percentage pts): {ci}")
            if mn is not None:
                print(f"Mean oracle − rag across resamples (% pts): {mn}")
    except OSError:
        pass


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument(
        "--write-out",
        action="store_true",
        help="Write data/eval/retrieval_recall_<stem>.json per benchmark file stem",
    )
    args = ap.parse_args()

    rec_summaries: list[tuple[str, dict[str, Any]]] = []

    for name, path in DEFAULT_RESULTS:
        if not path.exists():
            print(json.dumps({"warning": "missing file", "path": str(path)}, indent=2))
            continue
        stats = eval_benchmark(path)
        stripped = dict(stats)
        stripped.pop("per_row", None)
        print(json.dumps({"benchmark": name, **stripped}, indent=2))

        stem = path.stem
        if args.write_out:
            out_path = EVAL_DIR / f"retrieval_recall_{stem}.json"
            payload = {"benchmark_label": name, **stats}
            out_path.parent.mkdir(parents=True, exist_ok=True)
            out_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
            print(f"wrote {out_path}")

        rec_summaries.append((name, stats))

    print_paper_summary(rec_summaries)

    warn_any = False
    for name, stats in rec_summaries:
        if stats.get("rows_without_retrieval_hits") and stats.get("evaluated_rows", 0) < stats.get(
            "rows_with_expected_hs4", 0
        ):
            warn_any = True

    if warn_any:
        print(
            "\nNote: some benchmarks lacked stored retrieval payloads. "
            "Re-run: python3 scripts/run_benchmark.py ... --store-retrieval (alias: --log-retrieval)."
        )

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
