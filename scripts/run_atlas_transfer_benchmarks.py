#!/usr/bin/env python3
"""Run Landed benchmark sequentially for each ATLAS-by-country fixture (except IN, CN)."""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EVAL = ROOT / "data" / "eval"
BY_COUNTRY = EVAL / "atlas_by_country"
MANIFEST = BY_COUNTRY / "ALL_COUNTRIES.json"
RUNNER = ROOT / "scripts" / "run_benchmark.py"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--manifest", type=Path, default=MANIFEST)
    ap.add_argument("--base-url", default="http://127.0.0.1:8000")
    ap.add_argument("--delay", type=float, default=0.75)
    ap.add_argument("--skip", default="IN,CN", help="Comma ISO2 codes to skip (defaults IN,CN).")
    args = ap.parse_args()

    doc = json.loads(args.manifest.read_text(encoding="utf-8"))
    skip = {s.strip().upper() for s in args.skip.split(",") if s.strip()}
    failures: list[dict[str, str]] = []

    todo = [
        c
        for c in (doc.get("countries") or [])
        if str(c.get("code") or "").upper() not in skip and str(c.get("code") or "").upper()
    ]
    total_todo = len(todo)
    done_ok = 0

    BY_COUNTRY.mkdir(parents=True, exist_ok=True)

    for idx, c in enumerate(todo, start=1):
        code = str(c.get("code") or "").upper()
        fixture = ROOT / str(c.get("fixture") or "")
        n_items = int(c.get("fixture_n") or c.get("total_pool") or 0)
        if not fixture.is_file():
            failures.append({"code": code, "error": f"missing fixture {fixture}"})
            continue
        out = BY_COUNTRY / f"results_{code}.json"
        print(f"Running {code} ({n_items} items)... [{idx}/{total_todo}]", flush=True)
        cmd = [
            sys.executable,
            str(RUNNER),
            "--system",
            "landed",
            "--base-url",
            args.base_url,
            "--fixture",
            str(fixture),
            "-o",
            str(out),
            "--delay",
            str(args.delay),
            "--log-retrieval",
            "--quiet",
            "--checkpoint-every",
            "25",
        ]
        r = subprocess.run(cmd, cwd=str(ROOT))
        if r.returncode != 0:
            failures.append({"code": code, "error": f"exit {r.returncode}"})
        else:
            done_ok += 1
        print(
            f"Tally: completed_ok={done_ok} failures={len(failures)} idx={idx}/{total_todo}",
            flush=True,
        )

    summary = {"ran": True, "completed_ok": done_ok, "failures": failures}
    print(json.dumps(summary, indent=2))
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
