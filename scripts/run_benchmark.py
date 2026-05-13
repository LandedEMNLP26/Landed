#!/usr/bin/env python3
"""Benchmark runner — tests a system against benchmark_india_v1.json (or any fixture).

Systems:
  --system landed    → calls the Landed API at --base-url
  --system raw-llm   → Groq with minimal prompt (no corpus, no pipeline) — internal baseline
  --system gpt4o     → GPT-4o with minimal prompt — external AI baseline (needs OPENAI_API_KEY)
                       Each row sends product ``title``, optional ``description``, and evaluates
                       against ``expected_hs4`` (4-digit HS) from the fixture.
  --system zonos     → Zonos Classify REST API (needs ZONOS_CREDENTIAL_TOKEN)
                       Sign up free at zonos.com — 1,000 free classifications available.
                       Get token: Zonos Dashboard → Settings → Integrations → Create API key

Fixture / output (``--fixture`` aliases ``--input``; ``-o`` aliases ``--output``):

- **India D2C** — ``docs/benchmark/benchmark_landed.json``: embedded ``results`` list
  (same 61 SKUs as ``data/eval/benchmark_india_v1.json``; ``description`` may be empty).
  For GPT-4o paper numbers, write with ``-o data/eval/results_d2c_gpt4o.json`` (see
  ``scripts/run_gpt4o_baselines.py``).
- **India CBP (ATLAS India-origin)** — ``data/eval/benchmark_atlas_india_origin.json``:
  dict with ``items`` (53 rulings-as-queries; titles only unless you add descriptions).
- **China CBP (ATLAS China-origin)** — ``data/eval/benchmark_atlas_china_origin.json``:
  dict with ``items`` (~387 rows).

Supported top-level fixture shapes: a list of product dicts; or a dict with ``items`` OR ``results``.

Output: JSON results file usable by compare_competitors.py

Usage:
  python3 scripts/run_benchmark.py --system landed --base-url http://127.0.0.1:8080
  python3 scripts/run_benchmark.py --system raw-llm
  python3 scripts/run_benchmark.py --system gpt4o --input docs/benchmark/benchmark_landed.json \\
    -o data/eval/results_d2c_gpt4o.json --delay 1.5
  python3 scripts/run_benchmark.py --system zonos
  python3 scripts/run_benchmark.py --system landed --fixture data/eval/benchmark_us_cbp.json \\
    -o docs/benchmark/benchmark_landed_cbp.json
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import httpx

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_FIXTURE = ROOT / "data" / "eval" / "benchmark_india_v1.json"
RESULTS_DIR = ROOT / "docs" / "benchmark"


RAW_LLM_PROMPT = """You are a customs HS code classification expert.

Classify the following product into an HS (Harmonized System) tariff code.

Product title: {title}
Product description: {description}

Rules:
- Determine what the product IS and how it is USED before considering material
- A saree is fabric (5007), not clothing
- A bag is 4202 regardless of material
- All tea is 0902

Return ONLY valid JSON:
{{
  "hs_code": "XXXX.XX",
  "confidence": 0.00,
  "reasoning": "one sentence"
}}
"""


def hs4(code: str | None) -> str:
    if not code:
        return ""
    digits = "".join(c for c in str(code) if c.isdigit())
    return digits[:4] if len(digits) >= 4 else ""


def run_landed(
    fixture: list[dict],
    base_url: str,
    delay: float,
    *,
    store_retrieval: bool = False,
    quiet: bool = False,
    progress_every: int = 1,
    existing_by_id: dict[str, dict] | None = None,
    retry_errors_on_resume: bool = True,
    checkpoint_path: Path | None = None,
    checkpoint_every: int = 0,
    checkpoint_fixture: str = "",
    checkpoint_system: str = "landed",
) -> list[dict]:
    results = []
    total = len(fixture)
    client = httpx.Client(timeout=120)
    reuse = existing_by_id or {}
    if progress_every < 1:
        progress_every = 1

    def _checkpoint() -> None:
        if not checkpoint_path or checkpoint_every <= 0 or not results:
            return
        if len(results) % checkpoint_every != 0:
            return
        summary = compute_summary(results)
        doc = {
            "system": checkpoint_system,
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "fixture": checkpoint_fixture,
            "checkpoint": True,
            "summary": summary,
            "results": results,
        }
        tmp = checkpoint_path.with_suffix(checkpoint_path.suffix + ".tmp")
        tmp.write_text(json.dumps(doc, ensure_ascii=False, indent=2), encoding="utf-8")
        tmp.replace(checkpoint_path)

    def _log(msg: str, *, end: str = "\n") -> None:
        if quiet:
            return
        print(msg, end=end, flush=True)

    for i, product in enumerate(fixture, 1):
        title = product["title"]
        desc = product.get("description") or ""
        exp4 = hs4(product.get("expected_hs4"))
        pid = str(product.get("id") or "")
        if pid and pid in reuse:
            old = reuse[pid]
            reuse_ok = (not old.get("error")) if retry_errors_on_resume else True
            if reuse_ok:
                results.append(old)
                if quiet and (i % progress_every == 0 or i == total):
                    print(f"[benchmark] {i}/{total} (cached)", file=sys.stderr, flush=True)
                _checkpoint()
                continue

        if quiet and (i % progress_every == 0 or i == 1 or i == total):
            print(f"[benchmark] {i}/{total} … {title[:50]}", file=sys.stderr, flush=True)

        if not quiet and (i == 1 or progress_every == 1 or i % progress_every == 0 or i == total):
            _log(f"  [{i:>3}/{total}] {title[:55]:<55}", end=" ")
        t0 = time.time()

        try:
            resp = client.post(
                f"{base_url.rstrip('/')}/api/v1/landed-cost",
                json={
                    "product_title": title,
                    "product_description": desc or None,
                    "price_inr": 1000.0,
                    "destination_country": "US",
                    "include_retrieval_debug": store_retrieval,
                },
            )
            elapsed = time.time() - t0
            data = resp.json()
            got_raw = str(data.get("hs_code") or "")
            got4 = hs4(got_raw)
            conf = float(data.get("classification_confidence") or 0)
            label = str(data.get("confidence_label") or "")
            identity = None
            for step in data.get("reasoning_chain") or []:
                if step.get("step") == "identity_resolution":
                    identity = step.get("summary", "")
                    break
            match = got4 == exp4 and bool(exp4)
            status = "✅" if match else "❌"
            if not quiet and (i == 1 or progress_every == 1 or i % progress_every == 0 or i == total):
                _log(f"{status} exp={exp4} got={got4} conf={int(conf*100)}% ({elapsed:.1f}s)")
            row: dict[str, Any] = {
                "id": product.get("id"),
                "title": title,
                "tier": product.get("tier"),
                "category": product.get("category"),
                "india_specificity": product.get("india_specificity"),
                "expected_hs4": exp4,
                "got_hs4": got4,
                "got_hs_full": got_raw,
                "match4": match,
                "confidence": conf,
                "confidence_label": label,
                "identity_step": identity,
                "seconds": round(elapsed, 2),
                "error": None,
                "notes": product.get("notes"),
                "retrieved_hs_hits": data.get("retrieved_hs_hits") if store_retrieval else None,
                "precedent_hits": data.get("precedent_hits") if store_retrieval else None,
            }
            if product.get("china_specificity") is not None:
                row["china_specificity"] = product.get("china_specificity")
            results.append(row)
        except Exception as exc:
            elapsed = time.time() - t0
            if quiet:
                print(f"[benchmark] ERROR {i}/{total}: {exc}", file=sys.stderr, flush=True)
            else:
                print(f"💥 ERROR: {exc}")
            row_err: dict[str, Any] = {
                "id": product.get("id"),
                "title": title,
                "tier": product.get("tier"),
                "category": product.get("category"),
                "india_specificity": product.get("india_specificity"),
                "expected_hs4": exp4,
                "got_hs4": None,
                "got_hs_full": None,
                "match4": False,
                "confidence": None,
                "confidence_label": None,
                "identity_step": None,
                "seconds": round(elapsed, 2),
                "error": str(exc),
                "notes": product.get("notes"),
                "retrieved_hs_hits": None,
                "precedent_hits": None,
            }
            if product.get("china_specificity") is not None:
                row_err["china_specificity"] = product.get("china_specificity")
            results.append(row_err)

        _checkpoint()

        if delay > 0 and i < total:
            time.sleep(delay)

    client.close()
    return results


def run_raw_llm(fixture: list[dict], delay: float) -> list[dict]:
    """Call Groq directly with no corpus, no pipeline — just raw LLM classification."""
    try:
        from groq import Groq
    except ImportError:
        print("ERROR: groq package not installed. Run: pip install groq")
        sys.exit(1)

    api_key = os.environ.get("GROQ_API_KEY", "").strip()
    if not api_key:
        print("ERROR: GROQ_API_KEY not set in environment")
        sys.exit(1)

    model = os.environ.get("GROQ_MODEL", "llama-3.3-70b-versatile")
    client = Groq(api_key=api_key)
    results = []
    total = len(fixture)

    for i, product in enumerate(fixture, 1):
        title = product["title"]
        desc = product.get("description") or ""
        exp4 = hs4(product.get("expected_hs4"))

        print(f"  [{i:>3}/{total}] {title[:55]:<55}", end=" ", flush=True)
        t0 = time.time()

        try:
            prompt = RAW_LLM_PROMPT.format(title=title, description=desc or "(none)")
            chat = client.chat.completions.create(
                model=model,
                messages=[{"role": "user", "content": prompt}],
                temperature=0.1,
                max_tokens=256,
            )
            elapsed = time.time() - t0
            raw_text = chat.choices[0].message.content or ""

            # parse JSON
            parsed: dict[str, Any] = {}
            try:
                # strip markdown fences if present
                clean = raw_text.strip()
                if clean.startswith("```"):
                    clean = clean.split("```")[1]
                    if clean.startswith("json"):
                        clean = clean[4:]
                parsed = json.loads(clean.strip())
            except Exception:
                # try to find JSON in the response
                import re
                m = re.search(r'\{.*\}', raw_text, re.DOTALL)
                if m:
                    try:
                        parsed = json.loads(m.group())
                    except Exception:
                        pass

            got_raw = str(parsed.get("hs_code") or "")
            got4 = hs4(got_raw)
            conf = float(parsed.get("confidence") or 0)
            match = got4 == exp4 and bool(exp4)
            status = "✅" if match else "❌"
            print(f"{status} exp={exp4} got={got4} conf={int(conf*100)}% ({elapsed:.1f}s)")
            results.append({
                "id": product.get("id"),
                "title": title,
                "tier": product.get("tier"),
                "category": product.get("category"),
                "india_specificity": product.get("india_specificity"),
                "expected_hs4": exp4,
                "got_hs4": got4,
                "got_hs_full": got_raw,
                "match4": match,
                "confidence": conf,
                "confidence_label": None,
                "reasoning": parsed.get("reasoning"),
                "seconds": round(elapsed, 2),
                "error": None,
                "notes": product.get("notes"),
            })
        except Exception as exc:
            elapsed = time.time() - t0
            print(f"💥 ERROR: {exc}")
            results.append({
                "id": product.get("id"),
                "title": title,
                "tier": product.get("tier"),
                "category": product.get("category"),
                "india_specificity": product.get("india_specificity"),
                "expected_hs4": exp4,
                "got_hs4": None,
                "got_hs_full": None,
                "match4": False,
                "confidence": None,
                "confidence_label": None,
                "seconds": round(elapsed, 2),
                "error": str(exc),
                "notes": product.get("notes"),
            })

        if delay > 0 and i < total:
            time.sleep(delay)

    return results


GPT4O_PROMPT = """You are a customs HS code classification expert.

Classify the following product into an HS (Harmonized System) tariff code.

Product title: {title}
Product description: {description}

Rules:
- Determine what the product IS and how it is USED before considering material
- A saree is unstitched fabric (5007), not clothing
- A bag is 4202 regardless of textile material
- All tea (green, black, white, oolong) is 0902
- Edible cooking oils are 1513/1515, not cosmetics
- Imitation/costume jewellery is 7117; precious metal jewellery is 7113

Return ONLY valid JSON:
{{
  "hs_code": "XXXX.XX",
  "confidence": 0.00,
  "reasoning": "one sentence"
}}
"""

ZONOS_CLASSIFY_URL = "https://api.zonos.com/v1/classify"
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


def _parse_llm_json(raw_text: str) -> dict[str, Any]:
    """Extract JSON from LLM response, handling markdown fences."""
    import re
    clean = (raw_text or "").strip()
    if clean.startswith("```"):
        clean = clean.split("```")[1]
        if clean.startswith("json"):
            clean = clean[4:]
    try:
        return json.loads(clean.strip())
    except Exception:
        m = re.search(r'\{.*\}', raw_text, re.DOTALL)
        if m:
            try:
                return json.loads(m.group())
            except Exception:
                pass
    return {}


def run_gpt4o(fixture: list[dict], delay: float) -> list[dict]:
    """Call GPT-4o with minimal prompt — external AI baseline."""
    try:
        import openai
    except ImportError:
        print("ERROR: openai package not installed. Run: pip install openai")
        sys.exit(1)

    api_key = os.environ.get("OPENAI_API_KEY", "").strip()
    if not api_key:
        print("ERROR: OPENAI_API_KEY not set in environment")
        sys.exit(1)

    client = openai.OpenAI(api_key=api_key)
    results = []
    total = len(fixture)

    for i, product in enumerate(fixture, 1):
        title = product["title"]
        desc = product.get("description") or ""
        exp4 = hs4(product.get("expected_hs4"))

        print(f"  [{i:>3}/{total}] {title[:55]:<55}", end=" ", flush=True)
        t0 = time.time()

        try:
            resp = client.chat.completions.create(
                model="gpt-4o",
                messages=[{
                    "role": "user",
                    "content": GPT4O_PROMPT.format(
                        title=title,
                        description=desc or "(none)",
                    ),
                }],
                temperature=0.1,
                max_tokens=256,
                response_format={"type": "json_object"},
            )
            elapsed = time.time() - t0
            parsed = json.loads(resp.choices[0].message.content or "{}")
            got_raw = str(parsed.get("hs_code") or "")
            got4 = hs4(got_raw)
            conf = float(parsed.get("confidence") or 0)
            match = got4 == exp4 and bool(exp4)
            print(f"{'✅' if match else '❌'} exp={exp4} got={got4} conf={int(conf*100)}% ({elapsed:.1f}s)")
            results.append({
                "id": product.get("id"),
                "title": title,
                "tier": product.get("tier"),
                "category": product.get("category"),
                "india_specificity": product.get("india_specificity"),
                "expected_hs4": exp4,
                "got_hs4": got4,
                "got_hs_full": got_raw,
                "match4": match,
                "confidence": conf,
                "confidence_label": None,
                "reasoning": parsed.get("reasoning"),
                "seconds": round(elapsed, 2),
                "error": None,
                "notes": product.get("notes"),
            })
        except Exception as exc:
            elapsed = time.time() - t0
            print(f"💥 ERROR: {exc}")
            results.append({
                "id": product.get("id"),
                "title": title,
                "tier": product.get("tier"),
                "category": product.get("category"),
                "india_specificity": product.get("india_specificity"),
                "expected_hs4": exp4,
                "got_hs4": None,
                "got_hs_full": None,
                "match4": False,
                "confidence": None,
                "confidence_label": None,
                "seconds": round(elapsed, 2),
                "error": str(exc),
                "notes": product.get("notes"),
            })

        if delay > 0 and i < total:
            time.sleep(delay)

    return results


def run_zonos(fixture: list[dict], delay: float, ship_to: str = "US") -> list[dict]:
    """Call Zonos Classify via GraphQL API.

    Requires ZONOS_API_KEY in environment (GraphQL key, NOT credential_live_xxx).
    Get it: Zonos Dashboard → top-right "Create GraphQL API Key"

    Free tier: 1,000 classifications.
    """
    api_key = os.environ.get("ZONOS_API_KEY", "").strip()
    if not api_key:
        print("ERROR: ZONOS_API_KEY not set.")
        print("  Get it: Zonos Dashboard → create a credential, enable ALL ROLES (free trial)")
        print("  Then add to .env: ZONOS_API_KEY=credential_live_xxx")
        sys.exit(1)

    headers = {
        "credentialToken": api_key,
        "Content-Type": "application/json",
    }
    results = []
    total = len(fixture)

    with httpx.Client(timeout=30, headers=headers) as client:
        for i, product in enumerate(fixture, 1):
            title = product["title"]
            desc = product.get("description") or ""
            exp4 = hs4(product.get("expected_hs4"))

            print(f"  [{i:>3}/{total}] {title[:55]:<55}", end=" ", flush=True)
            t0 = time.time()

            try:
                item_input: dict[str, Any] = {"name": title}
                if desc:
                    item_input["description"] = desc

                payload = {
                    "query": ZONOS_GQL_MUTATION,
                    "variables": {"input": [item_input]},
                }

                resp = client.post(ZONOS_GRAPHQL_URL, json=payload)
                elapsed = time.time() - t0

                if resp.status_code == 401:
                    print("\nERROR: Zonos API key invalid. Check ZONOS_API_KEY.")
                    sys.exit(1)

                resp.raise_for_status()
                data = resp.json()

                if "errors" in data and data["errors"]:
                    err_msg = data["errors"][0].get("message", "unknown error")
                    raise ValueError(f"GraphQL error: {err_msg}")

                classifications = (data.get("data") or {}).get("classificationsCalculate") or []
                got_raw = ""
                conf = 0.0

                if classifications:
                    hs_obj = classifications[0].get("hsCode") or {}
                    got_raw = str(hs_obj.get("code") or "")

                got4 = hs4(got_raw)
                match = got4 == exp4 and bool(exp4)
                print(f"{'✅' if match else '❌'} exp={exp4} got={got4} conf={int(conf*100)}% ({elapsed:.1f}s)")
                results.append({
                    "id": product.get("id"),
                    "title": title,
                    "tier": product.get("tier"),
                    "category": product.get("category"),
                    "india_specificity": product.get("india_specificity"),
                    "expected_hs4": exp4,
                    "got_hs4": got4,
                    "got_hs_full": got_raw,
                    "match4": match,
                    "confidence": conf if conf > 0 else None,
                    "confidence_label": None,
                    "seconds": round(elapsed, 2),
                    "error": None,
                    "notes": product.get("notes"),
                })
            except Exception as exc:
                elapsed = time.time() - t0
                print(f"💥 ERROR: {exc}")
                results.append({
                    "id": product.get("id"),
                    "title": title,
                    "tier": product.get("tier"),
                    "category": product.get("category"),
                    "india_specificity": product.get("india_specificity"),
                    "expected_hs4": exp4,
                    "got_hs4": None,
                    "got_hs_full": None,
                    "match4": False,
                    "confidence": None,
                    "confidence_label": None,
                    "seconds": round(elapsed, 2),
                    "error": str(exc),
                    "notes": product.get("notes"),
                })

            if delay > 0 and i < total:
                time.sleep(delay)

    return results


def compute_summary(results: list[dict]) -> dict:
    total = len(results)
    correct = sum(1 for r in results if r.get("match4"))
    overall_pct = round(100 * correct / total, 1) if total else 0

    by_tier: dict[str, dict] = {}
    for r in results:
        tier = r.get("tier") or "unknown"
        if tier not in by_tier:
            by_tier[tier] = {"correct": 0, "total": 0}
        by_tier[tier]["total"] += 1
        if r.get("match4"):
            by_tier[tier]["correct"] += 1
    for tier in by_tier:
        t = by_tier[tier]
        t["pct"] = round(100 * t["correct"] / t["total"], 1) if t["total"] else 0

    by_india: dict[str, dict] = {}
    for r in results:
        spec = r.get("india_specificity") or "unknown"
        if spec not in by_india:
            by_india[spec] = {"correct": 0, "total": 0}
        by_india[spec]["total"] += 1
        if r.get("match4"):
            by_india[spec]["correct"] += 1
    for spec in by_india:
        t = by_india[spec]
        t["pct"] = round(100 * t["correct"] / t["total"], 1) if t["total"] else 0

    # Confidence calibration (only if confidence data available)
    cal: dict[str, dict] = {
        "high (≥0.85)": {"correct": 0, "total": 0},
        "medium (0.60-0.84)": {"correct": 0, "total": 0},
        "low (<0.60)": {"correct": 0, "total": 0},
    }
    for r in results:
        conf = r.get("confidence")
        if conf is None:
            continue
        if conf >= 0.85:
            bucket = "high (≥0.85)"
        elif conf >= 0.60:
            bucket = "medium (0.60-0.84)"
        else:
            bucket = "low (<0.60)"
        cal[bucket]["total"] += 1
        if r.get("match4"):
            cal[bucket]["correct"] += 1
    for bucket in cal:
        t = cal[bucket]
        t["pct"] = round(100 * t["correct"] / t["total"], 1) if t["total"] else None

    return {
        "overall": {"correct": correct, "total": total, "pct": overall_pct},
        "by_tier": by_tier,
        "by_india_specificity": by_india,
        "confidence_calibration": cal,
    }


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--system", choices=["landed", "raw-llm", "gpt4o", "zonos"], default="landed")
    ap.add_argument("--base-url", default="http://127.0.0.1:8080")
    ap.add_argument("--fixture", "--input", type=Path, default=DEFAULT_FIXTURE)
    ap.add_argument("--delay", type=float, default=1.5, help="Seconds between requests")
    ap.add_argument("--limit", type=int, default=0, help="Only run first N products (0=all)")
    ap.add_argument(
        "--store-retrieval",
        "--log-retrieval",
        action="store_true",
        dest="store_retrieval",
        help="Landed only: echo vector hits into each result (larger JSON)",
    )
    ap.add_argument("-o", "--output", type=Path, default=None)
    ap.add_argument("--quiet", action="store_true", help="Minimal stdout; progress on stderr")
    ap.add_argument(
        "--progress-every",
        type=int,
        default=0,
        help="Quiet: stderr progress every N rows (0→25). Verbose: row print stride (0→1).",
    )
    ap.add_argument(
        "--resume",
        action=argparse.BooleanOptionalAction,
        default=True,
        help="Reuse per-id rows from --output when fixture path matches (landed only).",
    )
    ap.add_argument(
        "--checkpoint-every",
        type=int,
        default=25,
        help="Write partial --output every N completed rows (0=off; landed only).",
    )
    args = ap.parse_args()

    raw = json.loads(args.fixture.read_text(encoding="utf-8"))
    if isinstance(raw, dict) and "items" in raw:
        fixture_data = raw["items"]
    elif isinstance(raw, dict) and "results" in raw and isinstance(raw["results"], list):
        fixture_data = raw["results"]
    elif isinstance(raw, list):
        fixture_data = raw
    else:
        print("ERROR: fixture must list products, or a dict with \"items\" or \"results\"", file=sys.stderr)
        sys.exit(1)
    if args.limit > 0:
        fixture_data = fixture_data[: args.limit]

    out = args.output or RESULTS_DIR / f"benchmark_{args.system.replace('-','_')}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    fixture_resolved = str(args.fixture.resolve())
    existing_by_id: dict[str, dict] = {}
    if args.system == "landed" and args.resume and out.exists():
        try:
            prev = json.loads(out.read_text(encoding="utf-8"))
            prev_fixture = prev.get("fixture") or ""
            if prev_fixture and Path(prev_fixture).resolve() == Path(fixture_resolved).resolve():
                existing_by_id = {str(r["id"]): r for r in (prev.get("results") or []) if r.get("id")}
        except (OSError, json.JSONDecodeError, ValueError):
            existing_by_id = {}

    pe = args.progress_every
    if pe <= 0:
        pe = 25 if args.quiet else 1

    system_label = args.system
    if not args.quiet:
        print(f"\n{'='*70}")
        print(f"  BENCHMARK: India HS Classification  |  System: {system_label.upper()}")
        print(f"  Fixture: {args.fixture.name}  |  Products: {len(fixture_data)}")
        print(f"{'='*70}\n")

    ck_every = args.checkpoint_every if args.system == "landed" else 0

    if args.system == "landed":
        results = run_landed(
            fixture_data,
            args.base_url,
            args.delay,
            store_retrieval=args.store_retrieval,
            quiet=args.quiet,
            progress_every=pe,
            existing_by_id=existing_by_id or None,
            checkpoint_path=out if ck_every > 0 else None,
            checkpoint_every=ck_every,
            checkpoint_fixture=fixture_resolved,
            checkpoint_system=system_label,
        )
    elif args.system == "gpt4o":
        results = run_gpt4o(fixture_data, args.delay)
    elif args.system == "zonos":
        results = run_zonos(fixture_data, args.delay)
    else:
        results = run_raw_llm(fixture_data, args.delay)

    summary = compute_summary(results)
    doc = {
        "system": system_label,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "fixture": fixture_resolved,
        "summary": summary,
        "results": results,
    }

    out.write_text(json.dumps(doc, ensure_ascii=False, indent=2), encoding="utf-8")

    # Print summary
    s = summary["overall"]
    if not args.quiet:
        print(f"\n{'='*70}")
        print(f"  OVERALL:  {s['correct']}/{s['total']}  ({s['pct']}%)")
        print(f"\n  By tier:")
        for tier, t in sorted(summary["by_tier"].items()):
            print(f"    {tier:<20} {t['correct']}/{t['total']}  ({t['pct']}%)")
        print(f"\n  By India specificity:")
        for spec, t in sorted(summary["by_india_specificity"].items()):
            print(f"    {spec:<15} {t['correct']}/{t['total']}  ({t['pct']}%)")
        cal = summary["confidence_calibration"]
        if any(t["total"] > 0 for t in cal.values()):
            print(f"\n  Confidence calibration (accuracy within each confidence bucket):")
            for bucket, t in cal.items():
                if t["total"] > 0:
                    pct = f"{t['pct']}%" if t["pct"] is not None else "n/a"
                    print(f"    {bucket:<25} {t['correct']}/{t['total']}  ({pct})")
        mis = [r for r in results if not r.get("match4") and not r.get("error")]
        if mis:
            print(f"\n  MISCLASSIFIED ({len(mis)}):")
            for r in mis:
                print(f"    {r['id']}: {r['title'][:50]}")
                print(f"      expected={r['expected_hs4']} got={r['got_hs4']} conf={int((r.get('confidence') or 0)*100)}%")
        print(f"\n  Results saved to: {out}")
        print(f"{'='*70}\n")
    else:
        print(
            json.dumps(
                {"overall": s, "saved": str(out), "fixture": args.fixture.name},
                indent=2,
            )
        )


if __name__ == "__main__":
    main()
