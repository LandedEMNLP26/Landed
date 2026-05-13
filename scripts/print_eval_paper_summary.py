#!/usr/bin/env python3
"""Print Recall@k + error taxonomy table (wrapper around compute_recall_at_k)."""
from __future__ import annotations

import sys
from pathlib import Path

_SCR = Path(__file__).resolve().parent
if str(_SCR) not in sys.path:
    sys.path.insert(0, str(_SCR))

from compute_recall_at_k import DEFAULT_RESULTS, eval_benchmark, print_paper_summary  # noqa: E402


def main() -> int:
    rows: list[tuple[str, dict]] = []
    for name, path in DEFAULT_RESULTS:
        if not path.exists():
            rows.append(
                (
                    name,
                    {
                        "evaluated_rows": 0,
                        "recall_pct": {1: None, 3: None, 6: None, 10: None},
                    },
                )
            )
            continue
        rows.append((name, eval_benchmark(path)))
    print_paper_summary(rows)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
