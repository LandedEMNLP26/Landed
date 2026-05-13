#!/usr/bin/env python3
"""Aggregate ATLAS geographic transfer benchmark metrics into atlas_transfer_matrix.json."""

from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
EVAL = ROOT / "data" / "eval"
BY_COUNTRY = EVAL / "atlas_by_country"
_SCR = ROOT / "scripts"
if str(_SCR) not in sys.path:
    sys.path.insert(0, str(_SCR))
import compute_recall_at_k as _rec  # noqa: E402


def _pearson(xs: list[float], ys: list[float]) -> float | None:
    n = len(xs)
    if n < 2:
        return None
    mx = sum(xs) / n
    my = sum(ys) / n
    num = sum((x - mx) * (y - my) for x, y in zip(xs, ys))
    denx = math.sqrt(sum((x - mx) ** 2 for x in xs))
    deny = math.sqrt(sum((y - my) ** 2 for y in ys))
    if denx == 0 or deny == 0:
        return None
    return num / (denx * deny)


def overview_acc_frac(overall: dict[str, Any]) -> float | None:
    t = int(overall.get("total") or 0)
    if not t:
        return None
    if "pct" in overall:
        return round(float(overall["pct"]) / 100.0, 6)
    return round(int(overall.get("correct") or 0) / t, 6)


def _metrics_for_results(path: Path) -> dict[str, Any] | None:
    if not path.exists():
        return None
    doc = json.loads(path.read_text(encoding="utf-8"))
    summary = doc.get("summary") or {}
    overall = summary.get("overall") or {}
    n = int(overall.get("total") or 0)
    acc = overview_acc_frac(overall)
    if acc is None:
        acc = 0.0
    rec_eval = _rec.eval_benchmark(path)
    rf = rec_eval.get("recall_frac") or {}
    r6 = rf.get(6)
    return {
        "results_path": str(path.relative_to(ROOT)),
        "n": n,
        "acc4": round(acc, 6),
        "recall_at_6": round(float(r6), 6) if r6 is not None else None,
        "evaluated_rows_retrieval": rec_eval.get("evaluated_rows"),
    }


def _acc_frac_from_file(path: Path) -> float | None:
    if not path.exists():
        return None
    doc = json.loads(path.read_text(encoding="utf-8"))
    overall = (doc.get("summary") or {}).get("overall") or {}
    return overview_acc_frac(overall)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--manifest", type=Path, default=BY_COUNTRY / "ALL_COUNTRIES.json")
    ap.add_argument("--out", type=Path, default=EVAL / "atlas_transfer_matrix.json")
    ap.add_argument(
        "--india-d2c-results",
        type=Path,
        default=ROOT / "docs/benchmark/benchmark_landed_retrieval.json",
        help="India seller-listing benchmark (optional).",
    )
    ap.add_argument("--india-results", type=Path, default=EVAL / "results_atlas_india_landed.json")
    ap.add_argument("--china-results", type=Path, default=EVAL / "results_atlas_china_landed_retrieval.json")
    ap.add_argument("--china-results-fallback", type=Path, default=EVAL / "results_atlas_china_landed.json")
    ap.add_argument("--india-no-rag", type=Path, default=EVAL / "results_india_cbp_no_rag.json")
    ap.add_argument("--china-no-rag", type=Path, default=EVAL / "results_china_cbp_no_rag.json")
    ap.add_argument("--india-d2c-no-rag", type=Path, default=EVAL / "results_india_d2c_no_rag.json")
    ap.add_argument("--india-baseline-acc4", type=float, default=0.453, help="Paper reference Acc-4 for India CBP.")
    ap.add_argument("--print-table", action="store_true", help="Paste-ready markdown on stdout.")
    args = ap.parse_args()

    china_path = args.china_results if args.china_results.exists() else args.china_results_fallback

    matrix_flat: dict[str, Any] = {}
    rows_detail: list[dict[str, Any]] = []

    def ingest(code: str, path: Path, *, eval_type: str) -> None:
        m = _metrics_for_results(path)
        if not m:
            return
        matrix_flat[code] = {
            "acc4": m["acc4"],
            "recall_at_6": m["recall_at_6"],
            "n": m["n"],
            "type": eval_type,
        }
        rows_detail.append({"code": code, **m})

    if args.india_d2c_results.exists():
        ingest("IN_D2C", args.india_d2c_results, eval_type="in_distribution")

    ingest("IN_CBP", args.india_results, eval_type="cross_jurisdiction")
    ingest("CN", china_path, eval_type="cross_jurisdiction")

    if args.manifest.exists():
        man = json.loads(args.manifest.read_text(encoding="utf-8"))
        for c in man.get("countries") or []:
            code = str(c.get("code") or "").upper()
            if not code or code in ("IN", "CN"):
                continue
            primary = EVAL / f"results_{code}.json"
            legacy = BY_COUNTRY / f"results_{code}.json"
            ingest(code, primary if primary.exists() else legacy, eval_type="cross_jurisdiction")

    no_rag_paths = {"IN_CBP": args.india_no_rag, "CN": args.china_no_rag}
    if args.india_d2c_no_rag.exists():
        no_rag_paths["IN_D2C"] = args.india_d2c_no_rag

    baseline_ref = float(args.india_baseline_acc4)
    beating = sorted(
        code
        for code, cell in matrix_flat.items()
        if code != "IN_D2C"
        and isinstance(cell, dict)
        and float(cell.get("acc4") or 0) > baseline_ref
    )

    pearson_codes = sorted(c for c in matrix_flat if c != "IN_D2C")
    ns = [float(matrix_flat[c]["n"]) for c in pearson_codes]
    accs = [float(matrix_flat[c]["acc4"]) for c in pearson_codes]
    pr = _pearson(ns, accs) if len(ns) >= 2 else None

    rag_delta: dict[str, str | None] = {}
    for code in sorted(matrix_flat.keys()):
        rag_acc = matrix_flat[code]["acc4"] if isinstance(matrix_flat[code], dict) else None
        nr_path = no_rag_paths.get(code)
        if nr_path and rag_acc is not None:
            base = _acc_frac_from_file(nr_path)
            if base is not None:
                rag_delta[code] = f"{100 * (rag_acc - base):+.1f} pp"
                continue
        rag_delta[code] = None

    meta = {
        "generated_note": "acc4 / recall_at_6 are fractions in [0,1]; recall excludes rows without retrieved_hs_hits.",
        "reference_india_cbp_acc4": baseline_ref,
        "pearson_n_vs_acc4_excluding_IN_D2C": round(pr, 4) if pr is not None else None,
        "countries_beating_india_cbp_reference": beating,
        "rag_delta_vs_no_rag_pp": rag_delta,
        "countries_detail": sorted(rows_detail, key=lambda x: (-float(x.get("n") or 0), x.get("code") or "")),
    }

    out_doc: dict[str, Any] = {**matrix_flat, "_meta": meta}
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(out_doc, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({"wrote": str(args.out.relative_to(ROOT)), "n_countries": len(matrix_flat)}, indent=2))

    if args.print_table:
        lines = [
            "| Country | N | Acc-4 | Recall@6 | RAG benefit vs no-RAG |",
            "|---|---:|---:|---:|---|",
        ]
        sorted_codes = sorted(
            matrix_flat.keys(),
            key=lambda c: (-float(matrix_flat[c].get("acc4") or 0), c),
        )
        for code in sorted_codes:
            cell = matrix_flat[code]
            if not isinstance(cell, dict):
                continue
            n = int(cell.get("n") or 0)
            a = cell.get("acc4")
            r6 = cell.get("recall_at_6")
            benefit = rag_delta.get(code)
            benefit_s = benefit if benefit else "n/a"
            a_s = f"{100 * float(a):.1f}%" if a is not None else "n/a"
            r_s = f"{100 * float(r6):.1f}%" if r6 is not None else "n/a"
            lines.append(f"| {code} | {n} | {a_s} | {r_s} | {benefit_s} |")
        print("\n".join(lines))
        print("")
        print(f"Pearson r(N, Acc-4) [excluding IN_D2C] = {meta['pearson_n_vs_acc4_excluding_IN_D2C']}")
        print(
            f"Countries with Acc-4 > India CBP reference ({100 * baseline_ref:.1f}%): "
            f"{', '.join(beating) or '(none)'}"
        )

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
