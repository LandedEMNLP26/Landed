#!/usr/bin/env python3
"""Build a compact Markdown brief from docs/eval_results.json for pasting into Claude (or any LLM) for review."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_IN = ROOT / "docs" / "eval_results.json"
DEFAULT_OUT = ROOT / "docs" / "eval_claude_brief.md"


def main() -> None:
    ap = argparse.ArgumentParser(
        description="Export eval JSON → Markdown brief for LLM review (Claude, ChatGPT, etc.)",
        epilog="Example: python3 scripts/export_eval_for_claude.py\n"
        "Optional paths: -i docs/eval_results.json -o docs/eval_claude_brief.md",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    ap.add_argument("-i", "--input", type=Path, default=DEFAULT_IN)
    ap.add_argument("-o", "--output", type=Path, default=DEFAULT_OUT)
    ap.add_argument(
        "--friendly",
        action="store_true",
        help="Optional no-op (so copy-paste with this flag still works)",
    )
    ap.add_argument(
        "--claude",
        action="store_true",
        help="Optional no-op",
    )
    args, unknown = ap.parse_known_args()
    if unknown:
        import sys

        print(
            "Note: ignoring unrecognized arguments:",
            " ".join(unknown),
            file=sys.stderr,
        )

    if not args.input.exists():
        raise SystemExit(f"Missing {args.input} — run: python3 scripts/eval_accuracy.py")

    doc = json.loads(args.input.read_text(encoding="utf-8"))
    meta = doc.get("meta") or {}
    summary = doc.get("summary") or {}
    results = doc.get("results") or []

    lines: list[str] = []
    lines.append("# Landed — eval results for reviewer (Claude / human)\n")
    lines.append("Paste this whole file into chat and ask for: error patterns, prompt/RAG changes, ")
    lines.append("and whether a second verification node would help.\n")
    lines.append("---\n")

    lines.append("## Run metadata\n")
    lines.append(f"- Generated: `{meta.get('generated_at', '?')}`\n")
    lines.append(f"- API base: `{meta.get('api_base', '?')}`\n")
    lines.append(f"- Products: {meta.get('product_count', len(results))}\n\n")

    o = summary.get("overall") or {}
    lines.append("## Summary\n")
    lines.append(f"- **Overall:** {o.get('correct')}/{o.get('total')} = **{o.get('pct')}%**\n")
    lines.append(f"- **North Star (≥80%):** {'met' if summary.get('north_star_met') else 'not met'}\n\n")
    for tier in ("easy", "medium", "hard"):
        b = (summary.get("by_difficulty") or {}).get(tier)
        if b:
            lines.append(f"- **{tier.capitalize()}:** {b.get('correct')}/{b.get('total')} ({b.get('pct')}%)\n")
    lines.append("\n")

    wrong = [r for r in results if not r.get("match")]
    lines.append(f"## Misclassified ({len(wrong)})\n")
    for r in wrong:
        lines.append(f"### #{r.get('id')} — {r.get('title')}\n")
        lines.append(f"- **Expected HS4:** `{r.get('expected_hs4')}`\n")
        lines.append(f"- **Got HS4:** `{r.get('got_hs4')}` (full code: `{r.get('got_hs_code')}`)\n")
        lines.append(f"- **Confidence:** {round(float(r.get('confidence') or 0) * 100)}%\n")
        lines.append(f"- **Difficulty:** {r.get('difficulty')}\n")
        if r.get("notes"):
            lines.append(f"- **Fixture note:** {r.get('notes')}\n")
        resp = r.get("api_response") or {}
        if isinstance(resp, dict):
            if resp.get("classification_reasoning"):
                lines.append(f"- **Model reasoning (trim):** {str(resp['classification_reasoning'])[:600]}\n")
            if resp.get("error"):
                lines.append(f"- **Pipeline flag:** {resp.get('error')}\n")
        if r.get("http_error"):
            lines.append(f"- **HTTP:** {r.get('http_error')}\n")
        lines.append("\n")

    lines.append("## All 50 — one line each\n")
    lines.append("| # | Match | Exp | Got | Conf% | Diff | Title |\n")
    lines.append("|---|------|-----|-----|-------|------|-------|\n")
    for r in sorted(results, key=lambda x: int(x.get("id") or 0)):
        m = "✓" if r.get("match") else "✗"
        conf = round(float(r.get("confidence") or 0) * 100)
        title = str(r.get("title", "")).replace("|", "\\|")[:55]
        lines.append(
            f"| {r.get('id')} | {m} | {r.get('expected_hs4')} | {r.get('got_hs4')} | {conf} | {r.get('difficulty')} | {title} |\n"
        )

    lines.append("\n## Suggested questions for the reviewer\n")
    lines.append("1. Which failure modes repeat (e.g. 7113 vs 7117, fabric vs Ch.62, game vs stone)?\n")
    lines.append("2. Should classification be **constrained** to retrieved candidates only?\n")
    lines.append("3. What **few-shot** examples should we add to the classifier prompt?\n")
    lines.append("4. Would a **second LLM pass** (adjudicator) comparing top-2 headings help vs cost?\n")
    lines.append("5. Is **RAG** missing chapters — what should we ingest or re-chunk?\n")

    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text("".join(lines), encoding="utf-8")
    print(f"Wrote {args.output}")


if __name__ == "__main__":
    main()
