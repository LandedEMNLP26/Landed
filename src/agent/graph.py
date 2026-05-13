"""LangGraph StateGraph — 6 nodes, conditional retry from verify → retrieve."""

from __future__ import annotations

from langgraph.graph import END, StateGraph

from src.agent.nodes import (
    analyze_function,
    classify_product,
    compute_duty,
    extract_materials,
    resolve_product_identity,
    retrieve_hs_codes,
    retrieve_precedents,
    verify_classification,
    web_search_enrichment,
)
from src.agent.state import AgentState


def should_retry(state: AgentState) -> str:
    """Retry HS retrieval once when verification requests it and budget remains."""
    if bool(state.get("needs_retry")) and int(state.get("retry_count") or 0) < 1:
        return "retry"
    return "continue"


def build_agent_graph():
    workflow = StateGraph(AgentState)

    workflow.add_node("extract_materials", extract_materials)
    workflow.add_node("analyze_function", analyze_function)
    workflow.add_node("web_search_enrichment", web_search_enrichment)
    workflow.add_node("resolve_product_identity", resolve_product_identity)
    workflow.add_node("retrieve_hs_codes", retrieve_hs_codes)
    workflow.add_node("retrieve_precedents", retrieve_precedents)
    workflow.add_node("classify", classify_product)
    workflow.add_node("verify", verify_classification)
    workflow.add_node("compute_duty", compute_duty)

    workflow.set_entry_point("extract_materials")
    workflow.add_edge("extract_materials", "analyze_function")
    workflow.add_edge("analyze_function", "web_search_enrichment")
    workflow.add_edge("web_search_enrichment", "resolve_product_identity")
    workflow.add_edge("resolve_product_identity", "retrieve_hs_codes")
    workflow.add_edge("retrieve_hs_codes", "retrieve_precedents")
    workflow.add_edge("retrieve_precedents", "classify")
    workflow.add_edge("classify", "verify")

    workflow.add_conditional_edges(
        "verify",
        should_retry,
        {
            "retry": "retrieve_hs_codes",
            "continue": "compute_duty",
        },
    )

    workflow.add_edge("compute_duty", END)

    return workflow.compile()
