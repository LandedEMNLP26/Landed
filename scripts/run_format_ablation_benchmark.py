#!/usr/bin/env python3
"""Run Landed API on synthetic D2C-paraphrase India CBP fixture (format ablation).

Depends on::

  python3 scripts/reformat_india_cbp_to_d2c_listings.py  # OPENAI_API_KEY → synthetic fixture

Prerequisite — Landed backend reachable (adjust host/port if needed)::

  curl -sSf http://127.0.0.1:8000/health >/dev/null \\
    || { echo "start API: uvicorn src.main:app --host 127.0.0.1 --port 8000" >&2; exit 1; }

Benchmark::

  python3 scripts/run_benchmark.py \\
    --system landed \\
    --base-url http://127.0.0.1:8000 \\
    --input data/eval/benchmark_india_cbp_as_d2c_listings.json \\
    -o data/eval/results_india_cbp_reformatted_d2c_landed.json \\
    --log-retrieval

This helper runs the benchmark command via subprocess unless ``--print-only``.
"""

from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument(
        "--fixture",
        type=Path,
        default=ROOT / "data" / "eval" / "benchmark_india_cbp_as_d2c_listings.json",
        help="Synthetic D2C-format India CBP JSON",
    )
    parser.add_argument(
        "-o",
        "--output",
        type=Path,
        default=ROOT / "data" / "eval" / "results_india_cbp_reformatted_d2c_landed.json",
        help="Benchmark results JSON output",
    )
    parser.add_argument("--base-url", default="http://127.0.0.1:8000")
    parser.add_argument("--delay", type=float, default=1.5)
    parser.add_argument(
        "--print-only",
        action="store_true",
        help="Print canonical command instead of executing",
    )
    args = parser.parse_args()

    cmd = [
        sys.executable,
        str(ROOT / "scripts" / "run_benchmark.py"),
        "--system",
        "landed",
        "--base-url",
        args.base_url,
        "--input",
        str(args.fixture),
        "-o",
        str(args.output),
        "--delay",
        str(args.delay),
        "--log-retrieval",
    ]

    printable = "$ " + " ".join(cmd)
    if args.print_only:
        print(printable)
        return

    print(printable)
    subprocess.run(cmd, cwd=ROOT, check=True)


if __name__ == "__main__":
    main()
