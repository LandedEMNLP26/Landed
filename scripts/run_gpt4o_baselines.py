#!/usr/bin/env python3
"""Run GPT-4o minimal-prompt benchmarks for EMNLP / paper-facing numbers.

Writes:
  data/eval/results_d2c_gpt4o.json
  data/eval/results_india_cbp_gpt4o.json
  data/eval/results_china_cbp_gpt4o.json

Each run shells out to::
  python3 scripts/run_benchmark.py --system gpt4o --input <fixture> -o <path> [--delay SEC]

Extra ``run_benchmark.py`` CLI flags may be forwarded after ``--``.

Requirements:
  - ``OPENAI_API_KEY`` set in the environment (never commit keys).
  - ``pip install openai`` if missing.

Rough cost (sanity-check on https://platform.openai.com/pricing):

D2C 61 rows + India CBP (ATLAS India-origin) 53 + China CBP (ATLAS China-origin) 387
= **501** ``gpt-4o`` chat classifications.

Per row, ``scripts/run_benchmark.py`` sends a ~300–550 token-system-style user message
(long ruling titles on CBP benchmarks) plus model output capped at ``max_tokens=256``
(often ~80–120 completion tokens).

Order-of-magnitude: **~0.4–0.8M input tokens + ~0.05–0.08M output tokens**
for the whole suite → roughly **\$2–\$10 USD** at common List rates (often near an
estimated **~\$5** for gpt-4o; verify current pricing).
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RUN_BENCHMARK = ROOT / "scripts" / "run_benchmark.py"

RUNS: list[tuple[str, Path, Path]] = [
    (
        "D2C India SKUs",
        ROOT / "docs" / "benchmark" / "benchmark_landed.json",
        ROOT / "data" / "eval" / "results_d2c_gpt4o.json",
    ),
    (
        "India CBP (ATLAS India-origin)",
        ROOT / "data" / "eval" / "benchmark_atlas_india_origin.json",
        ROOT / "data" / "eval" / "results_india_cbp_gpt4o.json",
    ),
    (
        "China CBP (ATLAS China-origin)",
        ROOT / "data" / "eval" / "benchmark_atlas_china_origin.json",
        ROOT / "data" / "eval" / "results_china_cbp_gpt4o.json",
    ),
]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--delay", type=float, default=1.5, help="Seconds between OpenAI rows (default 1.5)")
    parser.add_argument(
        "forwarded",
        nargs=argparse.REMAINDER,
        help="Extra args for run_benchmark.py (use after --)",
    )
    args = parser.parse_args()
    forwarded = list(args.forwarded)
    if forwarded and forwarded[0] == "--":
        forwarded = forwarded[1:]

    if not os.environ.get("OPENAI_API_KEY", "").strip():
        print("ERROR: OPENAI_API_KEY is not set.", file=sys.stderr)
        sys.exit(1)

    for label, fixture, out_path in RUNS:
        print(f"\n## {label}")
        cmd = [
            sys.executable,
            str(RUN_BENCHMARK),
            "--system",
            "gpt4o",
            "--input",
            str(fixture),
            "-o",
            str(out_path),
            "--delay",
            str(args.delay),
            *forwarded,
        ]
        print("\n$ " + " ".join(cmd))
        subprocess.run(cmd, cwd=ROOT, check=True)

    counts = []
    for _, fp, _ in RUNS:
        raw = json.loads(fp.read_text(encoding="utf-8"))
        if isinstance(raw, dict):
            vals = raw.get("items") or raw.get("results") or []
        elif isinstance(raw, list):
            vals = raw
        else:
            vals = []
        counts.append(len(vals))
    print(
        "\n✓ GPT-4o baselines saved; items per fixture: "
        f"D2C={counts[0]}, India CBP={counts[1]}, China CBP={counts[2]}, total={sum(counts)}"
    )


if __name__ == "__main__":
    main()
