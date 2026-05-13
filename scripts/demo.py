#!/usr/bin/env python3
"""Run sample products through the agent graph and print reasoning chains."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.agent.graph import build_agent_graph
from src.agent.state import AgentState


def main() -> None:
    fixture = ROOT / "tests" / "fixtures" / "sample_products.json"
    products = json.loads(fixture.read_text(encoding="utf-8"))
    graph = build_agent_graph()

    for p in products:
        print("\n" + "=" * 72)
        print(f"#{p['id']} {p['title']} → {p.get('expected_hs_4digit', '?')}")
        init = AgentState(
            product_title=p["title"],
            product_description=p.get("description", ""),
            material_input=p.get("material"),
            weight_grams=p.get("weight_grams"),
            price_inr=float(p["price_inr"]),
            destination_country="AE",
            reasoning_chain=[],
            retry_count=0,
            needs_retry=False,
        )
        try:
            out = graph.invoke(init)
        except Exception as e:
            print("GRAPH ERROR:", e)
            continue
        clf = out.get("classification") or {}
        print("HS:", clf.get("hs_code"), "-", clf.get("hs_description"))
        print("Confidence:", (out.get("verification") or {}).get("final_confidence"))
        for step in out.get("reasoning_chain") or []:
            print(f"  • [{step.get('step')}] {step.get('summary')}")
        dr = out.get("duty_result") or {}
        print(
            "Landed:",
            dr.get("currency"),
            dr.get("total_landed_cost"),
            "| duty",
            dr.get("duty_amount"),
        )


if __name__ == "__main__":
    main()
