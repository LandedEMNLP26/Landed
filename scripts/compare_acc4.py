#!/usr/bin/env python3
"""Compare Acc-4 (overall 4-digit HS match rate) across benchmark result JSON files."""

from __future__ import annotations

import argparse
import json
from pathlib import Path


def load_summary(path: Path) -> dict[str, dict]:
    raw = json.loads(path.read_text(encoding="utf-8"))
    ov = raw.get("summary") or {}
    ov = ov.get("overall") or {}
    rows = raw.get("results") or []
    checked = sum(1 for r in rows if not r.get("error"))
    match = sum(1 for r in rows if not r.get("error") and r.get("match4"))
    pct_file = ov.get("pct") if ov else None
    pct_calc = round(100.0 * match / checked, 1) if checked else None
    return {
        "path": str(path.resolve()),
        "overall_from_file": ov,
        "pct_file": pct_file,
        "n_rows": len(rows),
        "checked": checked,
        "correct_match4": match,
        "pct_calc": pct_calc,
    }


def main() -> None:
    repo = Path(__file__).resolve().parents[1]
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "candidate",
        type=Path,
        nargs="?",
        default=repo / "data" / "eval" / "results_india_cbp_reformatted_d2c_landed.json",
        help="Benchmark results JSON (e.g. reformatted-format run)",
    )
    parser.add_argument(
        "--baseline",
        type=Path,
        default=repo / "data" / "eval" / "results_atlas_india_landed.json",
        help="Frozen baseline results JSON for comparison",
    )
    args = parser.parse_args()

    a = load_summary(args.candidate)
    b = load_summary(args.baseline)

    def pick_pct(row: dict) -> float | None:
        x = row.get("pct_calc")
        if isinstance(x, (int, float)):
            return float(x)
        y = row.get("pct_file")
        if isinstance(y, (int, float)):
            return float(y)
        ov = row.get("overall_from_file") or {}
        z = ov.get("pct")
        return float(z) if isinstance(z, (int, float)) else None

    pa, pb = pick_pct(a), pick_pct(b)

    lines = [
        "--- Acc-4 (overall.match4 accuracy, excluding rows with errors) ---",
        f"a (candidate): {a['path']}",
        f"    correct={a['correct_match4']}/{a['checked']} pct≈{pa}%",
        f"b (baseline): {b['path']}",
        f"    correct={b['correct_match4']}/{b['checked']} pct≈{pb}%",
    ]
    if pa is not None and pb is not None:
        lines.append(f"Δ (a − b pct points): {pa - pb:+.1f}")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
