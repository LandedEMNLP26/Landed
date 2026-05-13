"""Agent state TypedDict — matches landed-spec.md."""

from __future__ import annotations

from typing import Any, Optional, TypedDict

from typing_extensions import NotRequired


class AgentState(TypedDict, total=False):
    # --- Input ---
    product_title: str
    product_description: Optional[str]
    material_input: Optional[str]
    weight_grams: Optional[int]
    price_inr: float
    destination_country: str

    # --- Step 1 ---
    materials: Optional[dict[str, Any]]

    # --- Step 2 ---
    function_analysis: Optional[dict[str, Any]]

    # --- Step 3 ---
    retrieved_codes: Optional[list[dict[str, Any]]]
    chapter_notes_context: NotRequired[str]
    corpus_size: NotRequired[int]
    precedents: NotRequired[list[dict[str, Any]]]

    # --- Step 4 ---
    classification: Optional[dict[str, Any]]

    # --- Step 5 ---
    verification: Optional[dict[str, Any]]
    needs_retry: bool
    retry_count: int
    is_retry: NotRequired[bool]
    classification_model_used: NotRequired[str]

    # --- Step 6 ---
    duty_result: Optional[dict[str, Any]]

    # Oracle experiment (EXP-D): skip tariff vector retrieval; use this excerpt as sole HS chunk.
    oracle_retrieval_document: NotRequired[str]

    # --- Meta ---
    reasoning_chain: list[dict[str, str]]
    retrieval_query_suffix: NotRequired[str]
    web_context: NotRequired[str]
    retrieval_min_distance: NotRequired[float]
    product_identity: NotRequired[dict[str, Any]]
    error: NotRequired[str]
    ambiguous_classification: NotRequired[bool]
