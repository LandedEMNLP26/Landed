#!/usr/bin/env python3
"""Aggregate Acc-4 from frozen benchmark JSONs into atlas_transfer_matrix.json."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EVAL = ROOT / "data/eval"


def acc_from_results(path: Path) -> tuple[int, float]:
    doc = json.loads(path.read_text(encoding="utf-8"))
    rows = doc.get("results") or []
    n = len(rows)
    correct = sum(1 for r in rows if r.get("match4"))
    acc = round(100.0 * correct / n, 1) if n else 0.0
    return n, acc


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("-o", "--output", type=Path, default=EVAL / "atlas_transfer_matrix.json")
    args = ap.parse_args()

    labeled = [
        ("IN_D2C", ROOT / "docs/benchmark/benchmark_landed_retrieval.json", "in_distribution"),
        ("IN_CBP", EVAL / "results_atlas_india_landed.json", "cross_jurisdiction"),
        ("CN", EVAL / "results_atlas_china_landed.json", "cross_jurisdiction"),
    ]
    for code in ["CA", "DE", "FR", "GB", "IT", "JP", "KR", "MX", "MY", "TH", "TW"]:
        labeled.append((code, EVAL / f"results_{code}.json", "cross_jurisdiction"))

    out: dict[str, dict[str, object]] = {}
    for label, path, typ in labeled:
        if not path.exists():
            raise SystemExit(f"missing results file: {path}")
        n, acc = acc_from_results(path)
        out[label] = {"acc4": acc, "n": n, "type": typ}

    sorted_keys = sorted(out.keys(), key=lambda k: (-out[k]["acc4"], k))  # type: ignore[arg-type, index]
    ordered = {k: out[k] for k in sorted_keys}

    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(ordered, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    print(json.dumps({"written": str(args.output), "rows": len(ordered)}, indent=2))
    print("| Rank | Label | N | Acc-4 | Type |")
    print("|---:|---|---:|---:|---|")
    for i, k in enumerate(sorted_keys, 1):
        v = out[k]
        print(f"| {i} | {k} | {v['n']} | {v['acc4']} | {v['type']} |")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
