#!/usr/bin/env python3
"""
EXP-G: Paired significance tests on existing benchmark result JSONs (no LLM).

Uses McNemar's exact binomial test on discordant pairs for binary match4.
Optional bootstrap 95% CI for the difference in accuracy (paired resampling).
"""
from __future__ import annotations

import argparse
import json
import random
from pathlib import Path
from typing import Any

import numpy as np
from scipy.stats import binomtest

REPO = Path(__file__).resolve().parents[1]


def load_match4(path: Path) -> dict[str, bool]:
    data = json.loads(path.read_text(encoding="utf-8"))
    out: dict[str, bool] = {}
    for row in data.get("results", []):
        rid = row.get("id")
        if rid is None:
            continue
        v = row.get("match4")
        if v is None and "correct" in row:
            v = bool(row["correct"])
        out[str(rid)] = bool(v)
    return out


def mcnemar_p_value(b: int, c: int) -> float:
    """Two-sided exact McNemar via Binomial(b+c, 0.5) on min(b,c)."""
    n = b + c
    if n == 0:
        return float("nan")
    k = min(b, c)
    return float(binomtest(k=k, n=n, p=0.5, alternative="two-sided").pvalue)


def paired_metrics(
    a: dict[str, bool], b: dict[str, bool], label_a: str, label_b: str
) -> dict[str, Any]:
    ids = sorted(set(a) & set(b))
    ia = np.array([a[i] for i in ids], dtype=bool)
    ib = np.array([b[i] for i in ids], dtype=bool)
    n = len(ids)
    acc_a = float(ia.mean()) if n else 0.0
    acc_b = float(ib.mean()) if n else 0.0
    wins_a_only = int(np.sum(ia & ~ib))
    wins_b_only = int(np.sum(~ia & ib))
    tie_ok = int(np.sum(ia & ib))
    tie_miss = int(np.sum(~ia & ~ib))
    p_mcn = mcnemar_p_value(wins_a_only, wins_b_only)
    return {
        "n_pairs": n,
        "ids_intersection_only": True,
        label_a: {"acc_match4_pct": round(100.0 * acc_a, 4), "correct": int(ia.sum())},
        label_b: {"acc_match4_pct": round(100.0 * acc_b, 4), "correct": int(ib.sum())},
        "difference_b_minus_a_pct": round(100.0 * (acc_b - acc_a), 4),
        "contingency": {
            f"{label_a}_only_correct": wins_a_only,
            f"{label_b}_only_correct": wins_b_only,
            "both_correct": tie_ok,
            "both_wrong": tie_miss,
        },
        "mcnemar_exact_two_sided_p": None if np.isnan(p_mcn) else round(p_mcn, 6),
        "discordant_total": wins_a_only + wins_b_only,
    }


def bootstrap_diff_ci(
    a: dict[str, bool],
    b: dict[str, bool],
    rng: random.Random,
    n_boot: int = 10000,
    alpha: float = 0.05,
) -> tuple[float, float]:
    ids = sorted(set(a) & set(b))
    if not ids:
        return float("nan"), float("nan")
    da = np.array([a[i] for i in ids], dtype=float)
    db = np.array([b[i] for i in ids], dtype=float)
    diffs: list[float] = []
    lo = int((alpha / 2) * n_boot)
    hi = int((1 - alpha / 2) * n_boot) - 1
    for _ in range(n_boot):
        idx = rng.choices(range(len(ids)), k=len(ids))
        diffs.append(100.0 * (db[idx].mean() - da[idx].mean()))
    diffs.sort()
    return diffs[lo], diffs[hi]


PRESETS: dict[str, tuple[str, str, str, str]] = {
    "india-atlas-rag-vs-no-rag": (
        "data/eval/results_atlas_india_landed.json",
        "data/eval/results_india_cbp_no_rag.json",
        "india_atlas_landed_rag",
        "india_atlas_no_rag",
    ),
    "india-d2c-rag-vs-no-rag": (
        "docs/benchmark/benchmark_landed.json",
        "data/eval/results_india_d2c_no_rag.json",
        "india_d2c_landed_rag",
        "india_d2c_no_rag",
    ),
    "india-atlas-oracle-vs-rag": (
        "data/eval/results_atlas_india_landed.json",
        "data/eval/results_india_cbp_oracle.json",
        "india_atlas_landed_rag",
        "india_atlas_oracle",
    ),
    "china-atlas-rag-vs-no-rag": (
        "data/eval/results_atlas_china_landed.json",
        "data/eval/results_china_cbp_no_rag.json",
        "china_atlas_landed_rag",
        "china_atlas_no_rag",
    ),
}


def _resolve_repo_path(s: str) -> Path:
    p = Path(s)
    return p.resolve() if p.is_absolute() else (REPO / p).resolve()


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument(
        "--preset",
        choices=list(PRESETS) + ["all"],
        default="all",
        help="Compare two saved result files (paired on id); ignored if -a and -b are set",
    )
    ap.add_argument("-a", type=str, default=None, help="Result JSON A path")
    ap.add_argument("-b", type=str, default=None, help="Result JSON B path")
    ap.add_argument("--label-a", type=str, default="A")
    ap.add_argument("--label-b", type=str, default="B")
    ap.add_argument("--bootstrap", type=int, default=10000)
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("-o", type=str, default=None, help="Write combined report JSON path")
    args = ap.parse_args()
    rng = random.Random(args.seed)

    batches: list[tuple[str, str, str, str]]
    if args.a and args.b:
        batches = [(args.a, args.b, args.label_a, args.label_b)]
    elif args.preset == "all":
        batches = [(PRESETS[k][0], PRESETS[k][1], PRESETS[k][2], PRESETS[k][3]) for k in PRESETS]
    else:
        p = PRESETS[args.preset]
        batches = [(p[0], p[1], p[2], p[3])]

    reports: dict[str, Any] = {"presets_run": [], "skipped": []}
    print("EXP-G paired significance (match4 McNemar exact two-sided)")
    print("=" * 60)

    for path_a_ref, path_b_ref, lab_a, lab_b in batches:
        key = f"{lab_a}_vs_{lab_b}"
        path_a = _resolve_repo_path(path_a_ref)
        path_b = _resolve_repo_path(path_b_ref)
        if not path_a.exists() or not path_b.exists():
            reports["skipped"].append({"pair": key, "path_a": str(path_a), "path_b": str(path_b)})
            print(f"\nSKIP {key}: missing file(s)")
            if not path_a.exists():
                print(f"  missing A: {path_a}")
            if not path_b.exists():
                print(f"  missing B: {path_b}")
            continue
        ma = load_match4(path_a)
        mb = load_match4(path_b)
        m = paired_metrics(ma, mb, lab_a, lab_b)
        lo, hi = bootstrap_diff_ci(ma, mb, rng, n_boot=args.bootstrap)
        m["bootstrap_b_minus_acc_pct_CI95"] = [round(lo, 4), round(hi, 4)]
        m["files"] = {"a": path_a_ref, "b": path_b_ref}
        reports["presets_run"].append({key: m})
        print(f"\n{key}")
        print(f"  n_pairs={m['n_pairs']}  Δ({lab_b}-{lab_a}) acc % = {m['difference_b_minus_a_pct']}")
        print(f"  McNemar p (exact two-sided) = {m['mcnemar_exact_two_sided_p']}")
        print(f"  Discordant only: {lab_a}-only wins {m['contingency'][f'{lab_a}_only_correct']}, "
              f"{lab_b}-only wins {m['contingency'][f'{lab_b}_only_correct']}")
        print(f"  Bootstrap 95% CI for Δ acc % [{m['bootstrap_b_minus_acc_pct_CI95'][0]}, "
              f"{m['bootstrap_b_minus_acc_pct_CI95'][1]}]")

    if args.o:
        out = Path(args.o)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(reports, indent=2), encoding="utf-8")
        print(f"\nWrote {out}")


if __name__ == "__main__":
    main()
