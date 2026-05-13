#!/usr/bin/env python3
"""Print RAG vs no-RAG Acc-4 comparison (paper table)."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _acc(path: Path) -> tuple[int, int, float]:
    if not path.exists():
        return 0, 0, 0.0
    doc = json.loads(path.read_text(encoding="utf-8"))
    s = doc.get("summary", {}).get("overall", {})
    c, t = int(s.get("correct", 0)), int(s.get("total", 0))
    pct = float(s.get("pct", 0.0))
    return c, t, pct


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument(
        "--d2c",
        type=Path,
        default=ROOT / "data/eval/results_india_d2c_no_rag.json",
        help="No-RAG results on India D2C benchmark (default: benchmark_india_v1-sized run)",
    )
    ap.add_argument(
        "--atlas-india",
        type=Path,
        default=ROOT / "data/eval/results_india_cbp_no_rag.json",
        help="No-RAG results on benchmark_atlas_india_origin.json",
    )
    ap.add_argument(
        "--rag-d2c-pct",
        type=float,
        default=75.4,
        help="Reported Landed Acc-4 on India D2C (61 items)",
    )
    ap.add_argument(
        "--rag-atlas-pct",
        type=float,
        default=41.5,
        help="Reported Landed Acc-4 on India-origin ATLAS / CBP-style subset",
    )
    args = ap.parse_args()

    d2c_c, d2c_t, d2c_nb = _acc(args.d2c)
    atlas_c, atlas_t, atlas_nb = _acc(args.atlas_india)

    print()
    print("| Benchmark (fixture) | RAG (Landed, reported) | No-RAG (Ollama, this run) | Lift (RAG − no-RAG) |")
    print("|----------------------|--------------------------|----------------------------|---------------------|")
    if d2c_t:
        lift_d2c = args.rag_d2c_pct - d2c_nb
        print(
            f"| India D2C ({d2c_t} items) | {args.rag_d2c_pct:.1f}% | "
            f"{d2c_nb:.1f}% ({d2c_c}/{d2c_t}) | **+{lift_d2c:.1f} pp** |"
        )
    else:
        print("| India D2C | (missing `--d2c` file) | — | — |")

    if atlas_t:
        lift_a = args.rag_atlas_pct - atlas_nb
        print(
            f"| India-origin CBP / ATLAS ({atlas_t} items) | {args.rag_atlas_pct:.1f}% | "
            f"{atlas_nb:.1f}% ({atlas_c}/{atlas_t}) | **+{lift_a:.1f} pp** |"
        )
    else:
        print("| India-origin ATLAS | (missing `--atlas-india` file) | — | — |")
    print()
    print(
        "Fixture notes: 75.4% RAG is from `docs/benchmark/benchmark_landed.json` on "
        "`data/eval/benchmark_india_v1.json` (61 products). "
        "41.5% RAG is from `results_atlas_india_landed.json` on "
        "`benchmark_atlas_india_origin.json` (53).",
        file=sys.stderr,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
