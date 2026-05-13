#!/usr/bin/env python3
"""Compare Sonnet (HS-4 oracle) vs Zonos on uncertain / low-confidence benchmark rows.

Loads Landed benchmark output, filters to uncertain products, then runs:
  A) Claude Sonnet — minimal HS-4 prompt
  B) Zonos GraphQL classify (same credential and mutation as scripts/run_benchmark.py)

Landed pipeline results are taken from the benchmark JSON (no API call).

Usage:
  ANTHROPIC_API_KEY=... ZONOS_API_KEY=... python3 scripts/run_oracle_comparison.py

Output:
  docs/benchmark/oracle_comparison.json
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import httpx

ROOT = Path(__file__).resolve().parents[1]

try:
    from dotenv import load_dotenv

    load_dotenv(ROOT / ".env")
except ImportError:
    pass

try:
    import anthropic
except ImportError:
    anthropic = None  # type: ignore

DEFAULT_LANDED = ROOT / "docs" / "benchmark" / "benchmark_landed.json"
DEFAULT_FIXTURE = ROOT / "data" / "eval" / "benchmark_india_v1.json"
OUT_JSON = ROOT / "docs" / "benchmark" / "oracle_comparison.json"

ZONOS_GRAPHQL_URL = "https://api.zonos.com/graphql"
ZONOS_GQL_MUTATION = """
mutation ($input: [ClassificationCalculateInput!]!) {
  classificationsCalculate(input: $input) {
    id
    name
    hsCode {
      code
      description { full }
    }
  }
}
"""

SONNET_SYSTEM = (
    "You are an HS code classifier. Reply with only the 4-digit HS code, nothing else."
)


def hs4(code: str | None) -> str:
    if not code:
        return ""
    digits = "".join(c for c in str(code) if c.isdigit())
    return digits[:4] if len(digits) >= 4 else ""


def parse_hs4_from_sonnet_text(raw: str) -> str:
    """Extract first 4-digit HS chapter/heading from model output."""
    if not raw:
        return ""
    m = re.search(r"\b(\d{4})\b", raw.strip())
    return m.group(1) if m else ""


def uncertain_row(r: dict) -> bool:
    """Match: confidence < 0.75 OR tier is LOW or MEDIUM (case-insensitive)."""
    tier = str(r.get("tier") or "").strip().upper()
    if tier in ("LOW", "MEDIUM"):
        return True
    c = r.get("confidence")
    if c is None:
        return False
    try:
        return float(c) < 0.75
    except (TypeError, ValueError):
        return False


def load_fixture_by_id(path: Path) -> dict[str, dict]:
    data = json.loads(path.read_text())
    if isinstance(data, list):
        return {str(p["id"]): p for p in data if p.get("id")}
    return {}


def call_zonos(
    client: httpx.Client,
    credential_token: str,
    title: str,
    description: str,
) -> tuple[str, str | None]:
    """Returns (hs4, error_message)."""
    headers = {
        "credentialToken": credential_token,
        "Content-Type": "application/json",
    }
    item_input: dict[str, Any] = {"name": title}
    if description:
        item_input["description"] = description
    payload = {"query": ZONOS_GQL_MUTATION, "variables": {"input": [item_input]}}
    try:
        resp = client.post(ZONOS_GRAPHQL_URL, json=payload, headers=headers)
        if resp.status_code == 401:
            return "", "Zonos HTTP 401 (invalid credential)"
        resp.raise_for_status()
        data = resp.json()
        if data.get("errors"):
            msg = data["errors"][0].get("message", "unknown GraphQL error")
            return "", f"GraphQL: {msg}"
        classifications = (data.get("data") or {}).get("classificationsCalculate") or []
        got_raw = ""
        if classifications:
            hs_obj = classifications[0].get("hsCode") or {}
            got_raw = str(hs_obj.get("code") or "")
        return hs4(got_raw), None
    except Exception as exc:
        return "", str(exc)


def call_sonnet(
    api_key: str,
    model: str,
    product_title: str,
) -> tuple[str, str | None]:
    """Returns (hs4, error_message)."""
    if anthropic is None:
        return "", "anthropic package not installed (pip install anthropic)"

    user_msg = (
        f"Product: {product_title}. Destination: US. What is the HS-4 code?"
    )
    try:
        client = anthropic.Anthropic(api_key=api_key)  # type: ignore[union-attr]
        msg = client.messages.create(
            model=model,
            max_tokens=64,
            system=SONNET_SYSTEM,
            messages=[{"role": "user", "content": user_msg}],
        )
        text = ""
        for block in msg.content:
            if hasattr(block, "text"):
                text += block.text
        got = parse_hs4_from_sonnet_text(text)
        if not got:
            return "", "empty_or_unparseable_response"
        return got, None
    except Exception as exc:
        return "", str(exc)


def oracle_winner(
    exp: str,
    sonnet_ok: bool,
    sonnet_err: bool,
    zonos_ok: bool,
    zonos_err: bool,
    s_correct: bool,
    z_correct: bool,
) -> str:
    if sonnet_err and zonos_err:
        return "tie"
    if sonnet_err and not zonos_err:
        return "zonos" if z_correct else "tie"
    if zonos_err and not sonnet_err:
        return "sonnet" if s_correct else "tie"
    if s_correct and not z_correct:
        return "sonnet"
    if z_correct and not s_correct:
        return "zonos"
    return "tie"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--landed-json", type=Path, default=DEFAULT_LANDED)
    ap.add_argument("--fixture", type=Path, default=DEFAULT_FIXTURE)
    ap.add_argument("-o", "--output", type=Path, default=OUT_JSON)
    ap.add_argument(
        "--model",
        default=os.environ.get("ANTHROPIC_MODEL", "claude-sonnet-4-20250514"),
        help="Anthropic model id (default: claude-sonnet-4-20250514)",
    )
    ap.add_argument("--delay", type=float, default=0.5, help="Seconds between products")
    args = ap.parse_args()

    anthropic_key = os.environ.get("ANTHROPIC_API_KEY", "").strip()
    zonos_key = os.environ.get("ZONOS_API_KEY", "").strip()
    if not anthropic_key:
        print("ERROR: ANTHROPIC_API_KEY not set.", file=sys.stderr)
        sys.exit(1)
    if not zonos_key:
        print("ERROR: ZONOS_API_KEY not set.", file=sys.stderr)
        sys.exit(1)

    if not args.landed_json.exists():
        print(f"ERROR: {args.landed_json} not found.", file=sys.stderr)
        sys.exit(1)

    fixture_map = load_fixture_by_id(args.fixture) if args.fixture.exists() else {}

    doc = json.loads(args.landed_json.read_text())
    results = doc.get("results") or []
    filtered = [r for r in results if uncertain_row(r)]

    print(f"Loaded {len(results)} Landed results; {len(filtered)} uncertain (conf<0.75 or tier LOW/MEDIUM).")
    print(f"Sonnet model: {args.model}")
    if not filtered:
        print("Nothing to run. Exiting.")
        out_doc = {
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "landed_source": str(args.landed_json),
            "fixture": str(args.fixture),
            "anthropic_model": args.model,
            "filter": "confidence < 0.75 OR tier in (LOW, MEDIUM)",
            "summary": {
                "uncertain_subset_size": 0,
                "note": "no rows matched filter",
            },
            "results": [],
        }
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(out_doc, ensure_ascii=False, indent=2))
        print(f"Wrote empty results to {args.output}")
        return
    print(
        "Columns: title | landed vs exp | sonnet | zonos | winner\n",
        flush=True,
    )

    rows_out: list[dict[str, Any]] = []
    wins = {"sonnet": 0, "zonos": 0, "tie": 0}

    with httpx.Client(timeout=60) as http_client:
        for i, r in enumerate(filtered, 1):
            pid = r.get("id")
            title = (r.get("title") or "").strip()
            exp = hs4(r.get("expected_hs4"))
            landed_got = hs4(r.get("got_hs4"))
            landed_correct = bool(r.get("match4"))
            landed_conf = r.get("confidence")
            spec = r.get("india_specificity") or "unknown"

            fx = fixture_map.get(str(pid), {})
            desc = (fx.get("description") or "").strip()

            print(f"[{i:>3}/{len(filtered)}] {title[:60]}", flush=True)

            s_hs, s_err = call_sonnet(anthropic_key, args.model, title)
            time.sleep(max(0.0, args.delay / 2))
            z_hs, z_err = call_zonos(http_client, zonos_key, title, desc)
            time.sleep(max(0.0, args.delay / 2))

            s_ok = not s_err and bool(s_hs)
            z_ok = not z_err and bool(z_hs)
            s_correct = s_ok and s_hs == exp and bool(exp)
            z_correct = z_ok and z_hs == exp and bool(exp)

            winner = oracle_winner(
                exp,
                s_ok,
                bool(s_err),
                z_ok,
                bool(z_err),
                s_correct,
                z_correct,
            )
            wins[winner] = wins.get(winner, 0) + 1

            row = {
                "id": pid,
                "product_title": title,
                "expected_hs4": exp,
                "landed_hs4": landed_got,
                "landed_correct": landed_correct,
                "landed_confidence": landed_conf,
                "tier": r.get("tier"),
                "india_specificity": spec,
                "sonnet_hs4": s_hs if not s_err else None,
                "sonnet_correct": s_correct if not s_err else None,
                "sonnet_error": s_err,
                "zonos_hs4": z_hs if not z_err else None,
                "zonos_correct": z_correct if not z_err else None,
                "zonos_error": z_err,
                "oracle_winner": winner,
            }
            rows_out.append(row)

            se = "error" if s_err else s_hs
            ze = "error" if z_err else z_hs
            print(
                f"    landed={landed_got} exp={exp} | sonnet={se} | zonos={ze} | winner={winner}",
                flush=True,
            )

    # Accuracy: among calls that returned a parseable HS-4 (not API error)
    def acc(correct_key: str, err_key: str) -> tuple[int, int, float | None]:
        ok_n = sum(1 for row in rows_out if not row[err_key])
        corr = sum(
            1
            for row in rows_out
            if not row[err_key] and row.get(correct_key) is True
        )
        pct = round(100 * corr / ok_n, 1) if ok_n else None
        return corr, ok_n, pct

    s_corr, s_n, s_pct = acc("sonnet_correct", "sonnet_error")
    z_corr, z_n, z_pct = acc("zonos_correct", "zonos_error")

    by_spec: dict[str, dict[str, Any]] = {}
    for row in rows_out:
        sp = row.get("india_specificity") or "unknown"
        by_spec.setdefault(sp, {"sonnet": [0, 0], "zonos": [0, 0]})
        if not row["sonnet_error"]:
            by_spec[sp]["sonnet"][1] += 1
            if row["sonnet_correct"]:
                by_spec[sp]["sonnet"][0] += 1
        if not row["zonos_error"]:
            by_spec[sp]["zonos"][1] += 1
            if row["zonos_correct"]:
                by_spec[sp]["zonos"][0] += 1

    summary = {
        "uncertain_subset_size": len(rows_out),
        "sonnet": {"correct": s_corr, "attempted": s_n, "accuracy_pct": s_pct},
        "zonos": {"correct": z_corr, "attempted": z_n, "accuracy_pct": z_pct},
        "wins": wins,
        "by_india_specificity": {
            k: {
                "sonnet": (
                    f"{v['sonnet'][0]}/{v['sonnet'][1]}"
                    if v["sonnet"][1]
                    else "0/0"
                ),
                "zonos": (
                    f"{v['zonos'][0]}/{v['zonos'][1]}"
                    if v["zonos"][1]
                    else "0/0"
                ),
            }
            for k, v in sorted(by_spec.items())
        },
    }

    out_doc = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "landed_source": str(args.landed_json),
        "fixture": str(args.fixture),
        "anthropic_model": args.model,
        "filter": "confidence < 0.75 OR tier in (LOW, MEDIUM)",
        "summary": summary,
        "results": rows_out,
    }

    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(out_doc, ensure_ascii=False, indent=2))

    print("\n" + "=" * 60)
    print("SUMMARY (uncertain subset)")
    print("=" * 60)
    print(f"  Sonnet accuracy: {s_corr}/{s_n}" + (f" ({s_pct}%)" if s_pct is not None else ""))
    print(f"  Zonos accuracy:  {z_corr}/{z_n}" + (f" ({z_pct}%)" if z_pct is not None else ""))
    print(f"  Sonnet wins: {wins.get('sonnet', 0)}")
    print(f"  Zonos wins:  {wins.get('zonos', 0)}")
    print(f"  Tie:         {wins.get('tie', 0)}")
    print("\n  By india_specificity (correct/attempted):")
    for k, v in summary["by_india_specificity"].items():
        print(f"    {k}: Sonnet {v['sonnet']} | Zonos {v['zonos']}")
    print(f"\n  Wrote {args.output}")


if __name__ == "__main__":
    main()
