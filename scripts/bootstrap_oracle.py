#!/usr/bin/env python3
"""Paired bootstrap: Oracle vs RAG accuracy on overlapping India ATLAS/CBP IDs (53)."""

from __future__ import annotations

import argparse
import json
import random
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_SIGNIFICANCE = ROOT / "data/eval/exp_g_significance.json"


def _rel_repo(p: Path) -> str:
    try:
        return str(p.resolve().relative_to(ROOT.resolve()))
    except ValueError:
        return str(p.resolve())


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--rag", type=Path, default=ROOT / "data/eval/results_atlas_india_landed.json")
    ap.add_argument("--oracle", type=Path, default=ROOT / "data/eval/results_india_cbp_oracle.json")
    ap.add_argument("--significance-json", type=Path, default=DEFAULT_SIGNIFICANCE)
    ap.add_argument("--n-resamples", type=int, default=10_000)
    ap.add_argument("--seed", type=int, default=42)
    args = ap.parse_args()

    rag_doc = json.loads(args.rag.read_text(encoding="utf-8"))
    ora_doc = json.loads(args.oracle.read_text(encoding="utf-8"))
    rag_by_id = {r["id"]: r for r in rag_doc.get("results") or [] if r.get("id")}
    ora_by_id = {r["id"]: r for r in ora_doc.get("results") or [] if r.get("id")}
    ids = sorted(set(rag_by_id) & set(ora_by_id))

    rng = random.Random(args.seed)
    n = len(ids)
    if n != 53:
        print(f"warning: expected 53 paired ids, got {n}", file=sys.stderr)

    rag_y = [bool(rag_by_id[i].get("match4")) for i in ids]
    ora_y = [bool(ora_by_id[i].get("match4")) for i in ids]

    alpha = 0.05
    lo_i = int((alpha / 2) * args.n_resamples)
    hi_i = int((1 - alpha / 2) * args.n_resamples) - 1

    strict_gt = 0
    diffs_pp: list[float] = []
    for _ in range(args.n_resamples):
        idxs = rng.choices(range(n), k=n)
        r_acc = sum(rag_y[j] for j in idxs) / n
        o_acc = sum(ora_y[j] for j in idxs) / n
        diffs_pp.append(100.0 * (o_acc - r_acc))
        if o_acc > r_acc:
            strict_gt += 1

    prop = strict_gt / args.n_resamples
    diffs_pp.sort()
    lo = diffs_pp[lo_i]
    hi = diffs_pp[hi_i]

    block: dict[str, Any] = {
        "n_pairs": n,
        "n_resamples": args.n_resamples,
        "seed": args.seed,
        "prop_oracle_gt_rag": round(prop, 6),
        "bootstrap_oracle_minus_rag_acc_pct_CI95": [round(lo, 4), round(hi, 4)],
        "mean_bootstrap_oracle_minus_rag_acc_pct": round(sum(diffs_pp) / len(diffs_pp), 4),
        "files": {"rag": _rel_repo(args.rag), "oracle": _rel_repo(args.oracle)},
        "oracle_acc_match4_pct": round(100.0 * sum(ora_y) / n, 4) if n else 0.0,
        "rag_acc_match4_pct": round(100.0 * sum(rag_y) / n, 4) if n else 0.0,
    }

    print(json.dumps({"oracle_vs_rag_bootstrap": block}, indent=2))

    sig_path = args.significance_json
    if sig_path.exists():
        sig = json.loads(sig_path.read_text(encoding="utf-8"))
        if not isinstance(sig, dict):
            print("exp_g JSON must be an object", file=sys.stderr)
            return 1
    else:
        sig = {}

    merged = dict(sig)
    merged["oracle_vs_rag_bootstrap"] = block
    sig_path.parent.mkdir(parents=True, exist_ok=True)
    sig_path.write_text(json.dumps(merged, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"updated {sig_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
