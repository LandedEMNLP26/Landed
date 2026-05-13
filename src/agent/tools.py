"""Tool wrappers: vector search, duty/FTA, edge-case regex checks."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, Optional

from src.duty.calculator import DutyCalculator
from src.duty.fta import FTALookup


def load_edge_cases(data_dir: Path) -> list[dict[str, Any]]:
    path = data_dir / "edge_cases.json"
    if not path.exists():
        return []
    with path.open(encoding="utf-8") as f:
        return json.load(f)


def edge_case_regex_hits(
    text: str,
    data_dir: Path,
) -> list[dict[str, Any]]:
    """Return edge case entries whose pattern matches title+description+materials blob."""
    hay = (text or "").lower()
    hits = []
    for row in load_edge_cases(data_dir):
        pat = row.get("pattern", "")
        if not pat:
            continue
        try:
            if re.search(pat, hay, re.IGNORECASE):
                hits.append(row)
        except re.error:
            continue
    return hits


def tool_vector_search(
    query: str,
    vector_store_path: Path,
    k: int = 5,
    rerank_query: str | None = None,
) -> list[dict[str, Any]]:
    from src.rag.vector_store import (
        COLLECTION_FULL,
        collection_document_count,
        get_client,
        query_hs_codes,
        query_hs_codes_full,
    )

    client = get_client(vector_store_path)
    if collection_document_count(client, COLLECTION_FULL) > 0:
        return query_hs_codes_full(
            vector_store_path,
            query,
            n=20,
            rerank_query=rerank_query,
        )
    return query_hs_codes(
        vector_store_path,
        query,
        k=k,
        chroma_k=20,
        rerank_query=rerank_query,
    )


def tool_cbic_precedent_search(
    query: str,
    vector_store_path: Path,
    *,
    k: int = 3,
    rerank_query: str | None = None,
) -> list[dict[str, Any]]:
    from src.rag.vector_store import (
        COLLECTION_CBIC,
        collection_document_count,
        get_client,
        query_cbic_precedents,
    )

    client = get_client(vector_store_path)
    if collection_document_count(client, COLLECTION_CBIC) == 0:
        return []
    return query_cbic_precedents(
        vector_store_path,
        query,
        k=k,
        chroma_k=12,
        rerank_query=rerank_query,
    )


def tool_duty_compute(
    data_dir: Path,
    price_inr: float,
    destination_country: str,
    hs_code: str,
) -> dict[str, Any]:
    calc = DutyCalculator(data_dir)
    return calc.compute(price_inr, destination_country, hs_code)


def tool_fta_lookup(
    data_dir: Path,
    country_code: str,
    hs_code: str,
) -> Optional[dict[str, Any]]:
    fta = FTALookup(data_dir)
    return fta.lookup(country_code, hs_code)


def format_edge_cases_for_prompt(data_dir: Path) -> str:
    lines = []
    for row in load_edge_cases(data_dir):
        lines.append(
            f"- Pattern: {row.get('pattern')}\n"
            f"  Common error: {row.get('common_error')}\n"
            f"  Rule: {row.get('correct_rule')}"
        )
    return "\n".join(lines) if lines else "No edge cases loaded."
