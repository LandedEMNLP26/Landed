#!/usr/bin/env python3
"""
Post-experiment analysis: compare Landed vs ATLAS on India-origin slice.
Run after Experiment 1 and 3 are complete.

Usage:
    python scripts/analyze_experiment_results.py \
        --landed-india data/eval/results_atlas_india_landed.json \
        --atlas-india-d2c docs/benchmark/results_atlas_on_india_d2c.json \
        --landed-d2c docs/benchmark/benchmark_landed.json
"""

import argparse
import json
from pathlib import Path


def load_results(path: str) -> dict:
    with open(path) as f:
        return json.load(f)


def acc(correct, total):
    return round(correct / total * 100, 1) if total else 0


def summarize(results_list: list, label: str):
    total = len(results_list)
    correct4 = sum(1 for r in results_list if r.get("match4", False))
    print(f"\n{label}")
    print(f"  Acc-4: {correct4}/{total} = {acc(correct4, total)}%")

    # By tier if available
    tiers = {}
    for r in results_list:
        t = r.get("tier", "unknown")
        tiers.setdefault(t, {"correct": 0, "total": 0})
        tiers[t]["total"] += 1
        if r.get("match4"):
            tiers[t]["correct"] += 1

    if len(tiers) > 1:
        for t, v in sorted(tiers.items()):
            print(f"    {t}: {v['correct']}/{v['total']} = {acc(v['correct'], v['total'])}%")

    return correct4, total


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--landed-india", help="Landed results on ATLAS India-origin slice")
    parser.add_argument("--atlas-india-d2c", help="ATLAS model results on India D2C 61-item benchmark")
    parser.add_argument("--landed-d2c", default="docs/benchmark/benchmark_landed.json",
                        help="Landed results on India D2C 61-item benchmark (existing)")
    args = parser.parse_args()

    print("=" * 60)
    print("EXPERIMENT RESULTS SUMMARY")
    print("=" * 60)

    # Existing Landed on India D2C (baseline)
    if Path(args.landed_d2c).exists():
        data = load_results(args.landed_d2c)
        results = data.get("results", [])
        overall = data.get("summary", {}).get("overall", {})
        print(f"\n[BASELINE] Landed on India D2C 61 items:")
        print(f"  Acc-4: {overall.get('correct','?')}/{overall.get('total','?')} = {overall.get('pct','?')}%")

    # Experiment 1: Landed on ATLAS India-origin slice
    if args.landed_india and Path(args.landed_india).exists():
        data = load_results(args.landed_india)
        results = data.get("results", [])
        c, t = summarize(results, "[EXP 1] Landed on ATLAS India-origin slice")
        print(f"  vs ATLAS zero-shot LLaMA baseline: 20.7% Acc-6 on 200 items")
        print(f"  Delta vs ATLAS zero-shot: +{acc(c,t) - 20.7:.1f}pp (Acc-4 vs Acc-6, different metrics)")
    else:
        print("\n[EXP 1] Not yet run. See: scripts/fetch_atlas_india_items.py")

    # Experiment 3: ATLAS fine-tuned on India D2C benchmark
    if args.atlas_india_d2c and Path(args.atlas_india_d2c).exists():
        data = load_results(args.atlas_india_d2c)
        results = data.get("results", [])
        atlas_c, atlas_t = summarize(results, "[EXP 3] ATLAS fine-tuned on India D2C 61 items")
        print(f"  Landed on same benchmark: 75.4% Acc-4")
        atlas_acc = acc(atlas_c, atlas_t)
        delta = 75.4 - atlas_acc
        if delta > 0:
            print(f"  *** LANDED WINS by +{delta:.1f}pp — core paper finding ***")
        else:
            print(f"  ATLAS leads by {-delta:.1f}pp — revisit thesis framing")
    else:
        print("\n[EXP 3] Not yet run. See: scripts/run_atlas_model_on_india_benchmark.py")

    print("\n" + "=" * 60)
    print("KEY NUMBERS FOR PAPER (fill in after experiments):")
    print("  - Landed on India D2C (61 items): 75.4% Acc-4 [KNOWN]")
    print("  - Zonos on India D2C (61 items):  72.1% Acc-4 [KNOWN]")
    print("  - ATLAS zero-shot on their 200:   20.7% Acc-6 [KNOWN]")
    print("  - ATLAS fine-tuned on their 200:  57.5% Acc-6 [KNOWN]")
    print("  - Landed on ATLAS India slice:    ??.?% Acc-4 [EXP 1]")
    print("  - ATLAS fine-tuned on India D2C:  ??.?% Acc-4 [EXP 3]")
    print("=" * 60)


if __name__ == "__main__":
    main()
