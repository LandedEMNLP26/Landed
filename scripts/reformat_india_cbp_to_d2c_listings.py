#!/usr/bin/env python3
"""Paraphrase India CBP atlas benchmark rows into synthetic D2C-style listings via GPT-4o.

Reads:   data/eval/benchmark_atlas_india_origin.json (53 rows; same set as atlas India-origin).
Writes:  data/eval/benchmark_india_cbp_as_d2c_listings.json

Requires ``OPENAI_API_KEY``. Output rows use ``title`` / ``description`` keys so
``scripts/run_benchmark.py`` can consume the file as ``--input`` ("items" envelope).

Checkpoint / resume:
  Writes the JSON after **each** newly reformatted row (atomic replace). On restart, reloads
  ``items`` when ``source_fixture_resolved`` matches and continues at the first index that
  does not yet exist (length prefix must align with fixture order).

Smoke test::
  OPENAI_API_KEY=... python3 scripts/reformat_india_cbp_to_d2c_listings.py --dry-run 3
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import tempfile
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_FIXTURE = ROOT / "data" / "eval" / "benchmark_atlas_india_origin.json"
DEFAULT_OUT = ROOT / "data" / "eval" / "benchmark_india_cbp_as_d2c_listings.json"


def _load_fixture(path: Path) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    raw = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        print("ERROR: fixture must be a JSON object", file=sys.stderr)
        sys.exit(1)
    items = raw.get("items") or []
    if not isinstance(items, list) or not items:
        print("ERROR: fixture has no \"items\" list", file=sys.stderr)
        sys.exit(1)
    return raw, items


def _load_checkpoint(path: Path) -> tuple[dict[str, Any], dict[str, dict[str, Any]]]:
    raw = json.loads(path.read_text(encoding="utf-8"))
    rows = raw.get("items") or []
    by_id = {str(r["id"]): r for r in rows if r.get("id") is not None}
    return raw, by_id


def _write_atomic(doc: dict[str, Any], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(doc, ensure_ascii=False, indent=2)
    fd, tmp = tempfile.mkstemp(prefix="reformat_", suffix=".json", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(text)
        os.replace(tmp, path)
    except Exception:
        ptmp = Path(tmp)
        if ptmp.exists():
            ptmp.unlink()
        raise


REFORMAT_SYSTEM = """You rewrite customs ruling-style product prompts into plausible e-commerce
SKU text aimed at shoppers (not tariff experts).

Preserve every fact that matters for what the goods ARE (material, construction, gender/age if given,
purpose, purity, quantities if given). Omit legal boilerplate.

Do not mention tariffs, HS/HTS codes, CROSS, CBP, or that the text came from a ruling.

Return STRICT JSON matching the user's schema only."""


REFORMAT_USER = """Rewrite this product prompt as a storefront listing.

id: {rid}

title/question:
{title}

seller notes metadata (facts to keep; do NOT echo field names): {hints}

Respond with ONLY this JSON schema:
{{"product_title": "<short title, <=140 chars>","product_description": "<optional shopper-facing prose; \"\" if redundant>"}}
"""


def _reformat_one(client: Any, row: dict[str, Any]) -> tuple[str, str]:
    hints = []
    for k in ("notes", "source", "expected_hs_full", "category"):
        v = row.get(k)
        if v:
            hints.append(f"{k}: {v}")
    hints_text = "; ".join(hints) if hints else "(none)"
    title = row.get("title") or ""
    pid = row.get("id") or ""

    resp = client.chat.completions.create(
        model="gpt-4o",
        temperature=0.2,
        max_tokens=400,
        response_format={"type": "json_object"},
        messages=[
            {"role": "system", "content": REFORMAT_SYSTEM.strip()},
            {
                "role": "user",
                "content": REFORMAT_USER.format(rid=pid, title=title, hints=hints_text).strip(),
            },
        ],
    )
    raw_txt = resp.choices[0].message.content or "{}"
    data = json.loads(raw_txt)
    pt = str(data.get("product_title") or "").strip()
    pd = str(data.get("product_description") or "").strip()
    if not pt:
        raise ValueError("empty product_title")
    return pt, pd


def _build_out_row(source: dict[str, Any], product_title: str, product_description: str) -> dict[str, Any]:
    out = {k: v for k, v in source.items() if k not in ("title", "description")}
    out["title"] = product_title
    out["description"] = product_description
    return out


def main() -> None:
    parser = argparse.ArgumentParser(description="Reformat India CBP atlas rows → D2C-style JSON.")
    parser.add_argument("--fixture", type=Path, default=DEFAULT_FIXTURE)
    parser.add_argument("-o", "--output", type=Path, default=DEFAULT_OUT)
    parser.add_argument(
        "--dry-run",
        type=int,
        metavar="N",
        default=0,
        help=(
            "Only process first N fixture rows. Prefer a separate ``-o/--output`` path for "
            "smoke tests so resume on the full 53-row run is not confused."
        ),
    )
    args = parser.parse_args()

    if not os.environ.get("OPENAI_API_KEY", "").strip():
        print("ERROR: OPENAI_API_KEY not set", file=sys.stderr)
        sys.exit(1)

    try:
        import openai  # pylint: disable=import-outside-toplevel
    except ImportError:
        print("ERROR: pip install openai", file=sys.stderr)
        sys.exit(1)

    fixture_meta, fixture_items = _load_fixture(args.fixture)
    if args.dry_run > 0:
        fixture_items = fixture_items[: args.dry_run]

    meta_base = dict(fixture_meta)
    meta_base.pop("items", None)
    meta_base.pop("total", None)

    resolved_fixture = str(args.fixture.resolve())
    items_out: list[dict[str, Any]] = []
    if args.output.exists():
        try:
            chk, _by = _load_checkpoint(args.output)
            if chk.get("source_fixture_resolved") == resolved_fixture:
                items_out = list(chk.get("items") or [])
            else:
                print(
                    f"WARNING: existing output used fixture {chk.get('source_fixture_resolved')!r}; "
                    "starting fresh items list (delete output to avoid mixing).",
                    file=sys.stderr,
                )
        except (json.JSONDecodeError, OSError, KeyError) as exc:
            print(f"WARN: ignoring unreadable checkpoint: {exc}", file=sys.stderr)

    doc: dict[str, Any] = {
        **meta_base,
        "description": "Synthetic D2C-style listings derived from atlas India-origin CBP rows (GPT-4o).",
        "source_fixture_resolved": resolved_fixture,
        "generation_model": "gpt-4o",
        "items": [],
    }
    if args.dry_run:
        doc["dry_run_max"] = args.dry_run

    client = openai.OpenAI(api_key=os.environ["OPENAI_API_KEY"].strip())

    for i, row in enumerate(fixture_items):
        rid = str(row.get("id") or "")
        if not rid:
            print(f"ERROR: row {i} missing id", file=sys.stderr)
            sys.exit(1)
        if i < len(items_out):
            cached = items_out[i]
            if str(cached.get("id")) != rid:
                print(
                    f"ERROR: checkpoint row {i} id {cached.get('id')!r} != fixture id {rid!r}. "
                    "Delete output to rebuild.",
                    file=sys.stderr,
                )
                sys.exit(1)
            continue

        product_title, product_description = _reformat_one(client, row)
        new_row = _build_out_row(row, product_title, product_description)
        items_out.append(new_row)
        doc["items"] = list(items_out)
        doc["checkpoint_count"] = len(items_out)
        _write_atomic(doc, args.output)
        sys.stderr.write(f"[reformat] saved {rid} ({len(items_out)}/{len(fixture_items)})\n")

    doc["items"] = list(items_out)
    doc["total"] = len(items_out)
    doc["checkpoint_complete"] = True
    _write_atomic(doc, args.output)

    sys.stderr.write(f"Wrote {args.output.resolve()} ({len(doc['items'])} items).\n")


if __name__ == "__main__":
    main()
