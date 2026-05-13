#!/usr/bin/env python3
"""Generate a comparison table from multiple benchmark result files.

Usage:
  python3 scripts/compare_benchmark.py \
    docs/benchmark/benchmark_landed.json \
    docs/benchmark/benchmark_raw_llm.json \
    docs/benchmark/benchmark_zonos.json

Produces a markdown comparison table + JSON summary.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def load(path: Path) -> dict:
    return json.loads(path.read_text())


def pct(c: int, t: int) -> str:
    if t == 0:
        return "—"
    return f"{round(100*c/t, 1)}%"


def fmt_cal(cal: dict, bucket_key: str) -> str:
    b = cal.get(bucket_key, {})
    if not b.get("total"):
        return "—"
    p = b.get("pct")
    return f"{p}% ({b['correct']}/{b['total']})" if p is not None else "—"


def generate_report(docs: list[dict]) -> str:
    lines: list[str] = []
    lines.append("# India HS Classification Benchmark — System Comparison")
    lines.append("")
    lines.append(
        "**Benchmark:** `benchmark_india_v1` — 75 Indian export products across three tiers:  "
    )
    lines.append(
        "Control (universal), India Craft (India-specific), Regional Language (Hindi/Telugu/regional names)"
    )
    lines.append("")
    lines.append("---")
    lines.append("")

    # Systems
    systems = [d["system"] for d in docs]
    labels = {
        "landed": "**Landed** (full pipeline)",
        "raw-llm": "Raw LLM (Groq, no corpus)",
        "zonos": "Zonos (web UI, manual)",
        "gpt4o": "GPT-4o (raw, no context)",
    }

    # Overall accuracy table
    lines.append("## Overall Accuracy (4-digit HS heading)")
    lines.append("")
    header = "| System | Overall | Control | India Craft | Regional Language | Hard Cases |"
    sep    = "|--------|---------|---------|-------------|-------------------|------------|"
    lines.append(header)
    lines.append(sep)

    for doc in docs:
        sys_name = doc["system"]
        label = labels.get(sys_name, sys_name)
        s = doc["summary"]
        overall = s["overall"]
        by_tier = s.get("by_tier", {})

        ctrl = by_tier.get("control", {})
        craft = by_tier.get("india_craft", {})
        regional = by_tier.get("regional_language", {})
        hard = by_tier.get("india_hard", {})

        row = (
            f"| {label} "
            f"| {pct(overall['correct'], overall['total'])} ({overall['correct']}/{overall['total']}) "
            f"| {pct(ctrl.get('correct',0), ctrl.get('total',0))} "
            f"| {pct(craft.get('correct',0), craft.get('total',0))} "
            f"| {pct(regional.get('correct',0), regional.get('total',0))} "
            f"| {pct(hard.get('correct',0), hard.get('total',0))} |"
        )
        lines.append(row)

    lines.append("")
    lines.append("---")
    lines.append("")

    # India specificity breakdown
    lines.append("## Accuracy by India-Specificity Level")
    lines.append("")
    lines.append("| System | Low | Medium | High | Very High |")
    lines.append("|--------|-----|--------|------|-----------|")
    for doc in docs:
        label = labels.get(doc["system"], doc["system"])
        by_spec = doc["summary"].get("by_india_specificity", {})
        row = (
            f"| {label} "
            f"| {pct(by_spec.get('low',{}).get('correct',0), by_spec.get('low',{}).get('total',0))} "
            f"| {pct(by_spec.get('medium',{}).get('correct',0), by_spec.get('medium',{}).get('total',0))} "
            f"| {pct(by_spec.get('high',{}).get('correct',0), by_spec.get('high',{}).get('total',0))} "
            f"| {pct(by_spec.get('very_high',{}).get('correct',0), by_spec.get('very_high',{}).get('total',0))} |"
        )
        lines.append(row)

    lines.append("")
    lines.append("> **India specificity**: *Very High* = Hindi/Telugu/regional language product names with no description.  ")
    lines.append("> *High* = India-specific craft/technique terms. *Medium/Low* = universally recognised categories.")
    lines.append("")
    lines.append("---")
    lines.append("")

    # Confidence calibration (Landed only)
    landed_docs = [d for d in docs if d["system"] == "landed"]
    if landed_docs:
        lines.append("## Confidence Calibration (Landed only)")
        lines.append("")
        lines.append(
            "When Landed says HIGH confidence, what percentage of those answers are actually correct?"
        )
        lines.append("This is the metric that matters for the insurance model.")
        lines.append("")
        lines.append("| Confidence bucket | Accuracy | Count |")
        lines.append("|-------------------|----------|-------|")
        cal = landed_docs[0]["summary"].get("confidence_calibration", {})
        for bucket, data in cal.items():
            if data.get("total", 0) > 0:
                p = data.get("pct")
                pct_str = f"{p}%" if p is not None else "—"
                lines.append(f"| {bucket} | {pct_str} | {data['correct']}/{data['total']} |")
        lines.append("")
        lines.append(
            "> **Key insight**: A well-calibrated system should have HIGH confidence accuracy ≥90%.  "
        )
        lines.append(
            "> Landed's confidence cap (fires when title-only retrieval distance > 0.42) prevents")
        lines.append(
            "> false HIGH confidence on unknown regional product names.")
        lines.append("")
        lines.append("---")
        lines.append("")

    # Critical failure cases
    lines.append("## Critical Failure Analysis — Regional Language Products")
    lines.append("")
    lines.append(
        "The hardest category: products named only in Hindi/Telugu/regional language with no English description.  "
    )
    lines.append(
        "US-centric systems have no corpus or training data for these terms.")
    lines.append("")

    for doc in docs:
        regional_results = [
            r for r in doc.get("results", [])
            if r.get("tier") == "regional_language"
        ]
        if not regional_results:
            continue
        label = labels.get(doc["system"], doc["system"])
        lines.append(f"### {label}")
        lines.append("")
        lines.append("| Product | Expected | Got | Confidence | Correct? |")
        lines.append("|---------|----------|-----|------------|----------|")
        for r in regional_results:
            conf = r.get("confidence")
            conf_str = f"{int(conf*100)}%" if conf is not None else "—"
            match = "✅" if r.get("match4") else "❌"
            lines.append(
                f"| {r['title'][:40]} | {r['expected_hs4']} | {r.get('got_hs4') or '—'} | {conf_str} | {match} |"
            )
        lines.append("")

    lines.append("---")
    lines.append("")

    # Methodology
    lines.append("## Methodology")
    lines.append("")
    lines.append("### Ground Truth Sources")
    lines.append("")
    lines.append("- **Control products**: Well-established HS codes verified against CBIC HSN schedule")
    lines.append("- **India craft products**: Verified against CBIC advance rulings (AAR/CAAR) and customs tariff schedule")
    lines.append("- **Regional language products**: HS codes verified against product descriptions from APEDA, Indian customs trade data, and CBIC rulings")
    lines.append("")
    lines.append("### Evaluation Metric")
    lines.append("")
    lines.append("**4-digit HS heading accuracy** (heading level, not subheading).  ")
    lines.append("This is the practical threshold: a 4-digit match means the product is in the correct tariff chapter and heading, which determines the applicable duty rate in most bilateral agreements.")
    lines.append("")
    lines.append("### Systems Tested")
    lines.append("")
    lines.append("| System | Type | Notes |")
    lines.append("|--------|------|-------|")
    lines.append("| **Landed** | Full RAG pipeline | BGE-small retrieval + cross-encoder reranker + identity resolver + confidence calibration |")
    lines.append("| **Raw LLM** | Baseline | Same Groq LLM, single-turn prompt, no corpus, no chapter notes, no precedents |")
    lines.append("| **Zonos** | Commercial SaaS | Tested via web UI, manual entry, US-centric training |")
    lines.append("")
    lines.append("---")
    lines.append("")
    lines.append("*Generated by Landed benchmark framework. Ground truth verified against CBIC customs data.*")

    return "\n".join(lines)


def main() -> None:
    if len(sys.argv) < 2:
        print("Usage: compare_benchmark.py result1.json result2.json ...")
        print("Example:")
        print("  python3 scripts/compare_benchmark.py docs/benchmark/benchmark_landed.json docs/benchmark/benchmark_raw_llm.json")
        sys.exit(1)

    docs = []
    for path_str in sys.argv[1:]:
        p = Path(path_str)
        if not p.exists():
            print(f"WARNING: {p} not found, skipping")
            continue
        docs.append(load(p))

    if not docs:
        print("No result files found.")
        sys.exit(1)

    report = generate_report(docs)

    out_md = ROOT / "docs" / "benchmark" / "comparison_report.md"
    out_md.parent.mkdir(parents=True, exist_ok=True)
    out_md.write_text(report)
    print(report)
    print(f"\n--- Report saved to: {out_md} ---")


if __name__ == "__main__":
    main()
