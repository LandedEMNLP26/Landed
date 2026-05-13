"""Agent graph structure and deterministic duty node path."""

from pathlib import Path
from unittest.mock import patch

from src.agent.graph import build_agent_graph, should_retry
from src.agent.state import AgentState


def test_should_retry_routing():
    s = AgentState(needs_retry=True, retry_count=0)
    assert should_retry(s) == "retry"
    s2 = AgentState(needs_retry=True, retry_count=1)
    assert should_retry(s2) == "continue"
    s3 = AgentState(needs_retry=False, retry_count=0)
    assert should_retry(s3) == "continue"


def test_graph_invokes_duty_without_llm_mocks_fail_gracefully():
    graph = build_agent_graph()
    init = AgentState(
        product_title="Organic Turmeric Powder",
        product_description="100% organic turmeric powder from Erode",
        material_input="Turmeric",
        weight_grams=500,
        price_inr=450.0,
        destination_country="AE",
        reasoning_chain=[],
        retry_count=0,
        needs_retry=False,
    )
    with patch("src.agent.nodes.build_llm") as m_build, patch(
        "src.agent.nodes.get_llm"
    ) as m_get:
        from src.utils.llm import LLMBackend

        class Stub(LLMBackend):
            def invoke_text(self, prompt: str) -> str:
                p = prompt.lower()
                if "determine the product type for customs classification" in p:
                    return (
                        '{"product_family":"food_spice","gender":"na","end_use":"edible",'
                        '"reasoning":"stub PI for turmeric powder"}'
                    )
                if "material composition" in p or (
                    "indian product" in p and "extract" in p and "json" in p
                ):
                    return (
                        '{"primary_material":"turmeric","secondary_materials":[],"percentages":{},"craft_technique":null}'
                    )
                if "primary function" in p or "function and category" in p:
                    return (
                        '{"primary_function":"consumable_food","category":"spice","construction":"ground","is_finished_product":true}'
                    )
                if "top 6 candidates" in p and "step 1" in p and "chapter exclusion" in p:
                    return (
                        '{"accepted":{"hs_code":"0910.30","signal_1":"spice","signal_2":"matches heading text",'
                        '"gri_rule":"GRI 1"},'
                        '"rejected":[{"hs_code":"0902","reason":"material mismatch: ground spice not tea leaves"},'
                        '{"hs_code":"0701","reason":"not potatoes"},{"hs_code":"0712","reason":"not dried veg"},'
                        '{"hs_code":"1211","reason":"not herbs"},{"hs_code":"2006","reason":"not prepared veg"}],'
                        '"step1_exclusions":"ok","step2_inclusions":"0910","precedent_alignment":"none","raw_confidence":0.92}'
                    )
                if "verifying a customs" in p or "known edge cases" in p:
                    return (
                        '{"verified":true,"edge_case_flags":[],"suggested_correction":null,'
                        '"final_confidence":0.92,"confidence_label":"High — suitable for pricing decisions",'
                        '"buyer_friendly_explanation":"It is basically turmeric spice powder, so it is taxed like other spices.",'
                        '"notes":""}'
                    )
                return (
                    '{"hs_code":"0910.30","confidence":0.5,'
                    '"function_determination":"","material_determination":"",'
                    '"chapter_notes_check":"","rejected_candidates":[],"reasoning":"stub default"}'
                )

        stub = Stub()
        m_build.return_value = stub
        m_get.return_value = stub

    out = graph.invoke(init)
    assert out.get("duty_result")
    assert out["duty_result"]["total_landed_cost"] > 0
    steps = [x["step"] for x in (out.get("reasoning_chain") or [])]
    assert "duty_computation" in steps
