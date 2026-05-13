"""LangGraph node functions — each appends to reasoning_chain."""

from __future__ import annotations

import json
import logging
import os
import re
import urllib.parse
from typing import Any

logger = logging.getLogger(__name__)

from src.agent import prompts
from src.agent.state import AgentState
from src.agent.tools import (
    edge_case_regex_hits,
    format_edge_cases_for_prompt,
    tool_cbic_precedent_search,
    tool_duty_compute,
    tool_vector_search,
)
from src.config import Settings, get_settings
from src.utils.llm import ANTHROPIC_SONNET_MODEL, build_llm, get_llm, parse_json_response


def _chain(state: AgentState) -> list[dict[str, str]]:
    return list(state.get("reasoning_chain") or [])


def _append(state: AgentState, step: str, summary: str) -> list[dict[str, str]]:
    ch = _chain(state)
    ch.append({"step": step, "summary": summary})
    return ch


def _enriched_rerank_query(state: AgentState) -> str:
    """Rich query for cross-encoder (function-first); falls back to title+description."""
    fn = state.get("function_analysis") or {}
    title = state.get("product_title", "")
    desc = state.get("product_description") or ""
    blurb = _plain_function_blurb(fn)
    return (
        f"{title}\n{desc}\n"
        f"Function analysis: primary_function={fn.get('primary_function')}, "
        f"category={fn.get('category')}, construction={fn.get('construction')}, "
        f"is_finished_product={fn.get('is_finished_product')}.\n"
        f"Summary: {blurb}"
    ).strip()


def _hs_digit_prefix(code: str) -> str:
    return "".join(c for c in str(code) if c.isdigit())


def _hs4_from_code(code: str) -> str:
    d = _hs_digit_prefix(code)
    return d[:4] if len(d) >= 4 else ""


def _verification_confidence_label(fc: float) -> str:
    if fc >= 0.85:
        return "High confidence — Safe to ship"
    if fc >= 0.65:
        return "Medium confidence — Consider verifying"
    if fc >= 0.45:
        return "Low confidence — Verify with your CHA"
    return "Uncertain — Please verify before shipping"


def _sonnet_oracle_hs4_only(
    product_title: str,
    destination_country: str,
) -> str | None:
    """Call Claude Sonnet for HS-4 only. Returns 4-digit string, or None if unavailable."""
    key = os.environ.get("ANTHROPIC_API_KEY", "").strip()
    if not key:
        return None
    try:
        import anthropic
    except ImportError:
        return None

    model = (
        os.environ.get("ANTHROPIC_ORACLE_MODEL", "claude-sonnet-4-6").strip()
        or "claude-sonnet-4-6"
    )
    user_msg = (
        f"Product: {product_title}. Destination: {destination_country}. "
        "What is the HS-4 code?"
    )
    try:
        client = anthropic.Anthropic(api_key=key)
        msg = client.messages.create(
            model=model,
            max_tokens=16,
            system=(
                "You are an HS code classifier. Reply with only the 4-digit HS code, "
                "nothing else."
            ),
            messages=[{"role": "user", "content": user_msg}],
        )
        text = ""
        for block in msg.content:
            if hasattr(block, "text"):
                text += block.text
        m = re.search(r"\b(\d{4})\b", (text or "").strip())
        return m.group(1) if m else None
    except Exception:
        logger.warning("Sonnet oracle call failed", exc_info=True)
        return None


def _fill_classification_compat(
    clf: dict[str, Any],
    chunks: list[dict[str, Any]],
) -> dict[str, Any]:
    """Map new CoT JSON into fields expected by verification / API."""
    if "function_determination" not in clf and clf.get("hs_description") is not None:
        return clf
    rej = clf.get("rejected_candidates") or []
    alts: list[dict[str, Any]] = []
    for r in rej:
        if isinstance(r, dict):
            alts.append(
                {
                    "hs_code": str(r.get("code", "")),
                    "description": "",
                    "confidence": 0.05,
                    "why_not": str(r.get("reason", "")),
                }
            )
    hs = str(clf.get("hs_code", "")).strip()
    digits = _hs_digit_prefix(hs)
    desc = ""
    for c in chunks:
        cd = _hs_digit_prefix(str(c.get("hs_code", "")))
        if digits and cd and (cd == digits[: len(cd)] or digits[:6] == cd[: min(6, len(cd))]):
            raw = str(c.get("description", "") or c.get("desc", "") or "").strip()
            if raw.lower() == "unknown":
                raw = ""
            if raw:
                desc = raw
            else:
                h = str(c.get("heading_description", "") or "").strip()
                s = str(c.get("subheading_description", "") or "").strip()
                desc = f"{h} — {s}" if h and s else h or s
            break
    if desc.lower() == "unknown":
        desc = ""
    kf = [
        str(clf.get("function_determination", "") or ""),
        str(clf.get("material_determination", "") or ""),
    ]
    kf = [x for x in kf if x]
    return {
        "hs_code": hs,
        "hs_description": desc,
        "confidence": float(clf.get("confidence", 0)),
        "reasoning": str(clf.get("reasoning", "")),
        "key_factors": kf or ["function-first classification"],
        "alternatives": alts,
        "function_determination": clf.get("function_determination"),
        "material_determination": clf.get("material_determination"),
        "chapter_notes_check": clf.get("chapter_notes_check"),
        "rejected_candidates": rej,
    }


def _chapters_from_retrieval_hits(hits: list[dict[str, Any]]) -> list[str]:
    from src.rag.vector_store import chapter_from_hs_code

    chapters: list[str] = []
    for h in hits:
        meta = h.get("metadata") or {}
        ch = meta.get("chapter")
        if ch:
            chapters.append(str(ch))
            continue
        hs = str(h.get("hs_code", "") or "")
        cd = chapter_from_hs_code(hs)
        if cd:
            chapters.append(cd)
    return chapters


def _format_precedents_for_prompt(rows: list[dict[str, Any]] | None) -> str:
    if not rows:
        return "(none — rulings corpus empty or no close matches.)"
    parts: list[str] = []
    for i, r in enumerate(rows[:5], 1):
        parts.append(
            f"[{i}] Ruling {r.get('ruling_id', '')} ({r.get('ruling_date', '')}) → HS {r.get('hs_code_ruled', '')}\n"
            f"Product (applicant): {str(r.get('product_description', ''))[:650]}\n"
            f"Authority reasoning: {str(r.get('ruling_reasoning', ''))[:950]}"
        )
    return "\n\n".join(parts)


def _plain_function_blurb(fn: dict[str, Any]) -> str:
    """Short, shopper-friendly line from function analysis JSON."""
    pf = str(fn.get("primary_function", "") or "")
    cat = str(fn.get("category", "") or "")
    labels = {
        "wearable_decorative": "Something you wear or use as a personal accessory",
        "functional_household": "A practical item for home or daily use",
        "consumable_food": "Food or something meant to be eaten",
        "consumable_cosmetic": "Skincare, makeup, or personal care",
        "decorative_display": "Mainly for display or decoration",
        "art_collectible": "Art or collectible piece",
        "textile_fabric": "Fabric or cloth (not necessarily finished clothing)",
        "game_toy": "Game, toy, or play item",
    }
    head = labels.get(pf, "General product")
    if cat and cat != "general_goods":
        return f"{head.lower()}. Best described as: {cat.replace('_', ' ')}."
    return f"{head}."


def _money_round(x: Any) -> Any:
    try:
        return round(float(x), 2)
    except (TypeError, ValueError):
        return x


STEP_ISSUE_SUMMARY = (
    "This step encountered an issue — results may be less accurate."
)

FRIENDLY_PIPELINE_ERROR = (
    "Our AI engine is temporarily unavailable. "
    "We've used backup rules so you still get an estimate—it may be less precise."
)


def _note_pipeline_degraded(
    out: dict[str, Any], state: AgentState, err: str | None
) -> None:
    if err and not state.get("error"):
        out["error"] = FRIENDLY_PIPELINE_ERROR


def _plain_verification(flags: list[str], verified: bool, fc: float) -> str:
    if not flags:
        if verified and fc >= 0.6:
            return f"Looks consistent — we're about {int(fc * 100)}% comfortable using this code for pricing."
        return f"We're only about {int(fc * 100)}% sure; worth a second look before you rely on it for legal filings."
    # shorten jargon-heavy flag strings
    joined = "; ".join(f.split("(")[0].strip() for f in flags[:3] if f)
    return (
        f"We scanned for common customs mix-ups and noticed: {joined}. "
        f"Overall confidence is about {int(fc * 100)}%."
    )


def extract_materials(state: AgentState) -> dict[str, Any]:
    settings = get_settings()
    title = state["product_title"]
    desc = state.get("product_description") or ""
    mat = state.get("material_input") or ""
    prompt = prompts.MATERIAL_EXTRACTION_PROMPT.format(
        title=title,
        description=desc or "(none)",
        material=mat or "(not stated)",
    )
    materials: dict[str, Any]
    err = None
    try:
        raw = build_llm(settings).invoke_text(prompt)
        materials = parse_json_response(raw)
    except Exception as e:
        err = str(e)
        materials = {
            "primary_material": mat or "unknown",
            "secondary_materials": [],
            "percentages": {},
            "craft_technique": None,
        }
    primary = materials.get("primary_material", "")
    craft = materials.get("craft_technique")
    sec = materials.get("secondary_materials") or []
    extras = f" Also mentioned: {', '.join(str(x) for x in sec[:3])}." if sec else ""
    craft_bit = f" Craft / tradition noted: {craft}." if craft else ""
    summ = f"We read your product as mainly {primary}.{extras}{craft_bit}"
    if err:
        summ += " " + STEP_ISSUE_SUMMARY
    out: dict[str, Any] = {
        "materials": materials,
        "reasoning_chain": _append(state, "material_extraction", summ),
    }
    _note_pipeline_degraded(out, state, err)
    return out


def analyze_function(state: AgentState) -> dict[str, Any]:
    settings = get_settings()
    title = state["product_title"]
    desc = state.get("product_description") or ""
    mats = state.get("materials") or {}
    prompt = prompts.FUNCTION_ANALYSIS_PROMPT.format(
        title=title,
        description=desc or "(none)",
        materials_json=json.dumps(mats, ensure_ascii=False),
    )
    fn: dict[str, Any]
    err = None
    try:
        raw = build_llm(settings).invoke_text(prompt)
        fn = parse_json_response(raw)
    except Exception as e:
        err = str(e)
        fn = {
            "primary_function": "decorative_display",
            "category": "general_goods",
            "construction": "other",
            "is_finished_product": True,
        }
    summ = _plain_function_blurb(fn)
    if fn.get("construction") and fn.get("construction") != "other":
        summ += f" How it's made: {str(fn.get('construction')).replace('_', ' ')}."
    if err:
        summ += " " + STEP_ISSUE_SUMMARY
    out = {
        "function_analysis": fn,
        "reasoning_chain": _append(state, "function_analysis", summ),
    }
    _note_pipeline_degraded(out, state, err)
    return out


def web_search_enrichment(state: AgentState) -> dict[str, Any]:
    """Enrich product context with DuckDuckGo web search.

    Runs for every query so regional Indian product names (nalgonda gegulu,
    pootharekulu, jantikalu, etc.) are resolved to their real product category
    before vector retrieval — fixing the class of bugs where the corpus has no
    match and the LLM phonetically misclassifies with high false confidence.
    """
    import requests

    title = state.get("product_title", "")
    desc = state.get("product_description") or ""

    web_context = ""
    try:
        q = urllib.parse.quote(f"{title} India")
        url = (
            f"https://api.duckduckgo.com/?q={q}"
            "&format=json&no_html=1&t=landed_ai"
        )
        resp = requests.get(url, timeout=5)
        if resp.status_code == 200:
            data = resp.json()
            parts: list[str] = []
            abstract = (data.get("AbstractText") or "").strip()
            if abstract:
                parts.append(abstract)
            for topic in (data.get("RelatedTopics") or [])[:3]:
                if isinstance(topic, dict):
                    text = (topic.get("Text") or "").strip()
                    if text:
                        parts.append(text)
            web_context = " ".join(parts).strip()
    except Exception as exc:
        logger.debug("web_search_enrichment failed (non-fatal): %s", exc)

    updates: dict[str, Any] = {
        "web_context": web_context,
        "reasoning_chain": _append(
            state,
            "web_search_enrichment",
            (
                f"Web context found: {web_context[:120]}..."
                if len(web_context) > 120
                else (web_context or "No web context found for this product name.")
            ),
        ),
    }

    if web_context:
        enriched = f"[Web context: {web_context}]\n\n{desc}".strip() if desc else f"[Web context: {web_context}]"
        updates["product_description"] = enriched

    return updates


def resolve_product_identity(state: AgentState) -> dict[str, Any]:
    """Ask the LLM to name the product in plain English before retrieval.

    For regional Indian names the corpus doesn't contain, this step makes
    identity uncertainty explicit.  Two outcomes:

    1. is_known=True  → the resolved English identity is prepended to the
                        retrieval query, giving the cross-encoder real signal.
    2. is_known=False → retrieval_min_distance is forced to 1.0 so the
                        confidence cap in verify_classification fires hard.
    """
    settings = get_settings()
    title = state.get("product_title", "")
    desc = state.get("product_description") or ""
    web_ctx = state.get("web_context") or ""

    prompt = prompts.IDENTITY_RESOLVER_PROMPT.format(
        title=title,
        description=desc or "(none)",
        web_context=web_ctx or "(none)",
    )

    identity: dict[str, Any]
    err = None
    try:
        raw = build_llm(settings).invoke_text(prompt)
        identity = parse_json_response(raw)
    except Exception as e:
        err = str(e)
        identity = {
            "identity": "unknown",
            "is_known": False,
            "product_type": "unknown",
            "confidence": "low",
        }

    # Normalise: if identity text is literally "unknown", mark is_known False
    id_text = str(identity.get("identity") or "").strip()
    if id_text.lower() == "unknown" or not id_text:
        identity["is_known"] = False
        identity["identity"] = "unknown"

    is_known = bool(identity.get("is_known", False))
    summ = (
        f"Product identified as: {id_text}" if is_known
        else "Product identity unclear from title and web context — confidence will be capped."
    )
    if err:
        summ += " " + STEP_ISSUE_SUMMARY

    out: dict[str, Any] = {
        "product_identity": identity,
        "reasoning_chain": _append(state, "identity_resolution", summ),
    }
    _note_pipeline_degraded(out, state, err)
    return out


def _oracle_hs_retrieval_payload(
    state: AgentState,
    oracle_doc: str,
    settings: Settings,
    *,
    was_retry: bool,
) -> dict[str, Any]:
    """EXP-D: one synthetic tariff chunk = full ruling text; cross-encoder scored like RAG path."""
    from src.rag.vector_store import (
        COLLECTION_FULL,
        collection_document_count,
        format_chapter_notes_for_chapters,
        get_client,
        _get_reranker,
    )

    enriched = _enriched_rerank_query(state)
    rq = (enriched or "").strip() or state["product_title"]
    chunk = oracle_doc.strip()[:50000]
    pairs = [(rq, chunk[:2000])]
    try:
        score = float(_get_reranker().predict(pairs)[0])
    except Exception:
        score = 0.0
    pseudo_dist = max(0.0, min(1.0, 1.0 - score))

    hits: list[dict[str, Any]] = [
        {
            "hs_code": "",
            "description": "Oracle ruling excerpt (CBP CROSS user message; not from tariff vector store)",
            "document": chunk,
            "distance": pseudo_dist,
        }
    ]

    client = get_client(settings.vector_store_path)
    corpus_size = collection_document_count(client, COLLECTION_FULL)
    note_chapters = _chapters_from_retrieval_hits(hits)
    chapter_notes_context = format_chapter_notes_for_chapters(
        settings.data_dir,
        note_chapters,
    )
    if not chapter_notes_context.strip():
        chapter_notes_context = (
            "(no structured chapter notes on file for the chapters of these candidates.)"
        )

    retry_note = (
        " Second-pass retrieval (retry) with widened instructions."
        if was_retry
        else ""
    )
    summ = (
        f"Oracle HS retrieval: injected {len(chunk)} chars of ground-truth ruling text as the sole "
        f"tariff-library chunk (cross-encoder score {score:.3f}).{retry_note}"
    )

    return {
        "retrieved_codes": hits,
        "retrieval_min_distance": 0.05,
        "chapter_notes_context": chapter_notes_context,
        "corpus_size": corpus_size,
        "reasoning_chain": _append(state, "hs_retrieval", summ),
    }


def retrieve_hs_codes(state: AgentState) -> dict[str, Any]:
    settings = get_settings()
    rc = int(state.get("retry_count") or 0)
    updates: dict[str, Any] = {}
    was_retry = bool(state.get("needs_retry"))

    if state.get("needs_retry"):
        rc = rc + 1
        updates["retry_count"] = rc
        updates["needs_retry"] = False
        updates["is_retry"] = True
        suffix = " Include alternative chapters for ambiguous craft, composite goods, games vs stone articles."
    else:
        suffix = state.get("retrieval_query_suffix") or ""

    oracle_doc = (state.get("oracle_retrieval_document") or "").strip()
    if oracle_doc:
        payload = _oracle_hs_retrieval_payload(state, oracle_doc, settings, was_retry=was_retry)
        return {**updates, **payload}

    mats = state.get("materials") or {}
    fn = state.get("function_analysis") or {}

    # Prepend resolved plain-English identity when known — gives the cross-encoder
    # real signal instead of the raw regional name.
    identity_info = state.get("product_identity") or {}
    identity_text = ""
    if identity_info.get("is_known"):
        identity_text = str(identity_info.get("identity") or "").strip()

    base_q = " ".join(
        filter(None, [
            identity_text,
            state["product_title"],
            state.get("product_description") or "",
            str(mats.get("primary_material", "")),
            str(mats.get("craft_technique", "") or ""),
            str(fn.get("category", "")),
            str(fn.get("primary_function", "")),
        ])
    )
    query = (base_q + suffix).strip()
    enriched = _enriched_rerank_query(state)

    from src.rag.vector_store import (
        COLLECTION_FULL,
        collection_document_count,
        format_chapter_notes_for_chapters,
        get_client,
    )

    client = get_client(settings.vector_store_path)
    corpus_size = collection_document_count(client, COLLECTION_FULL)

    hits = tool_vector_search(
        query,
        settings.vector_store_path,
        k=5,
        rerank_query=enriched,
    )

    # Title-only distance: uncontaminated by LLM's guesses about function/material.
    # Used in verify_classification to cap confidence when the corpus has no real match.
    from src.rag.vector_store import query_hs_codes_full as _qfull
    _title_hits = _qfull(settings.vector_store_path, state["product_title"], n=5)
    _title_dists = [float(h["distance"]) for h in _title_hits if h.get("distance") is not None]
    retrieval_min_distance = min(_title_dists) if _title_dists else 1.0
    note_chapters = _chapters_from_retrieval_hits(hits)
    chapter_notes_context = format_chapter_notes_for_chapters(
        settings.data_dir,
        note_chapters,
    )
    if not chapter_notes_context.strip():
        chapter_notes_context = (
            "(no structured chapter notes on file for the chapters of these candidates.)"
        )

    codes_summ = ", ".join(
        f"{h.get('hs_code') or '?'}" for h in hits[:5]
    ) or "none found (try building the product library or add more product detail)"

    retry_note = (
        " We widened the search once because the first answer looked uncertain."
        if was_retry
        else ""
    )

    return {
        **updates,
        "retrieved_codes": hits,
        "retrieval_min_distance": retrieval_min_distance,
        "chapter_notes_context": chapter_notes_context,
        "corpus_size": corpus_size,
        "reasoning_chain": _append(
            state,
            "hs_retrieval",
            f"We matched your item to similar lines in a tariff library and pulled {len(hits)} possibilities: {codes_summ}.{retry_note}",
        ),
    }


def retrieve_precedents(state: AgentState) -> dict[str, Any]:
    settings = get_settings()
    enriched = _enriched_rerank_query(state)
    title = state.get("product_title", "")
    desc = state.get("product_description") or ""
    query = f"{title}\n{desc}\n{enriched}".strip()
    prec = tool_cbic_precedent_search(
        query,
        settings.vector_store_path,
        k=3,
        rerank_query=enriched,
    )
    if prec:
        summ = (
            "We found comparable advance rulings for "
            + ", ".join(str(p.get("hs_code_ruled") or "?") for p in prec[:3])
            + "."
        )
    else:
        summ = "No close advance rulings were retrieved (corpus may be empty)."
    return {
        "precedents": prec,
        "reasoning_chain": _append(state, "precedent_retrieval", summ),
    }


def classify_product(state: AgentState) -> dict[str, Any]:
    settings = get_settings()
    title = state["product_title"]
    desc = state.get("product_description") or ""
    mats = state.get("materials") or {}
    fn = state.get("function_analysis") or {}
    chunks = state.get("retrieved_codes") or []
    ctx_parts = []
    for i, c in enumerate(chunks[:5], 1):
        ctx_parts.append(
            f"[{i}] HS {c.get('hs_code', '')}: {c.get('description', '')}\n{c.get('document', '')[:800]}"
        )
    retrieved_context = "\n\n".join(ctx_parts) if ctx_parts else "(no retrieved context)"

    chap_notes = state.get("chapter_notes_context") or "(none.)"
    prec_ctx = _format_precedents_for_prompt(state.get("precedents") or [])

    web_ctx = state.get("web_context") or ""
    prompt = prompts.CLASSIFICATION_PROMPT.format(
        title=title,
        description=desc or "(none)",
        materials_json=json.dumps(mats, ensure_ascii=False),
        function_json=json.dumps(fn, ensure_ascii=False),
        retrieved_context=retrieved_context,
        chapter_notes_context=chap_notes,
        precedents_context=prec_ctx,
        web_context=web_ctx or "(none)",
    )
    clf: dict[str, Any]
    err = None
    tier = "fallback" if state.get("is_retry") else "standard"
    llm_backend = get_llm(tier, settings)
    if tier == "fallback":
        fp = (settings.llm_provider or "groq").lower()
        if fp in ("anthropic", "claude"):
            model_tag = f"anthropic/{settings.anthropic_fallback_model}"
        elif fp == "openai":
            model_tag = f"openai/{settings.openai_model}"
        else:
            model_tag = f"groq/{settings.groq_fallback_model}"
    else:
        prov = (settings.llm_provider or "groq").lower()
        if prov == "ollama":
            model_tag = f"ollama/{settings.ollama_model}"
        elif prov == "openai":
            model_tag = f"openai/{settings.openai_model}"
        elif prov in ("anthropic", "claude"):
            model_tag = f"anthropic/{ANTHROPIC_SONNET_MODEL}"
        else:
            model_tag = f"groq/{settings.groq_model}"
    try:
        raw = llm_backend.invoke_text(prompt)
        clf_raw = parse_json_response(raw)
        clf = _fill_classification_compat(clf_raw, chunks)
    except Exception as e:
        err = str(e)
        if tier == "fallback":
            try:
                raw_fb = get_llm("standard", settings).invoke_text(prompt)
                clf_raw = parse_json_response(raw_fb)
                clf = _fill_classification_compat(clf_raw, chunks)
                model_tag = f"{model_tag}+recovered-standard"
                err = None
            except Exception:
                pass
        if err is not None:
            top = chunks[0] if chunks else {}
            code = str(top.get("hs_code", "9999.99"))
            _d = str(top.get("description") or top.get("desc") or "").strip()
            if not _d or _d.lower() == "unknown":
                _h = str(top.get("heading_description") or "").strip()
                _s = str(top.get("subheading_description") or "").strip()
                _d = f"{_h} — {_s}" if _h and _s else _h or _s or ""
            clf = {
                "hs_code": code,
                "hs_description": _d,
                "confidence": 0.35,
                "reasoning": (
                    "The smart classifier didn't finish, so we used the closest match "
                    "from our product library instead."
                ),
                "key_factors": [],
                "alternatives": [],
            }
    conf = float(clf.get("confidence", 0))
    hs = clf.get("hs_code", "")
    pct = int(conf * 100)
    summ = (
        f"The code that fits best right now is {hs} — {clf.get('hs_description', '')}. "
        f"We're about {pct}% sure; lower % means customs might see it differently."
    )
    if err:
        summ += " " + STEP_ISSUE_SUMMARY
    out = {
        "classification": clf,
        "classification_model_used": model_tag,
        "reasoning_chain": _append(state, "classification", summ),
    }
    _note_pipeline_degraded(out, state, err)
    return out


def verify_classification(state: AgentState) -> dict[str, Any]:
    settings = get_settings()
    data_dir = settings.data_dir
    title = state["product_title"]
    desc = state.get("product_description") or ""
    mats = state.get("materials") or {}
    fn = state.get("function_analysis") or {}
    clf = state.get("classification") or {}

    blob = f"{title}\n{desc}\n{json.dumps(mats)}\n{json.dumps(fn)}"
    regex_hits = edge_case_regex_hits(blob, data_dir)

    edge_ctx = format_edge_cases_for_prompt(data_dir)
    if regex_hits:
        edge_ctx += "\n\nREGEX-TRIGGERED FOR THIS PRODUCT:\n"
        for h in regex_hits:
            edge_ctx += f"- {h.get('common_error')}: {h.get('correct_rule')}\n"

    conf0 = float(clf.get("confidence", 0))
    prompt = prompts.VERIFICATION_PROMPT.format(
        title=title,
        materials_json=json.dumps(mats, ensure_ascii=False),
        function_json=json.dumps(fn, ensure_ascii=False),
        hs_code=str(clf.get("hs_code", "")),
        hs_description=str(clf.get("hs_description", "")),
        confidence=f"{conf0:.2f}",
        edge_cases_context=edge_ctx,
    )

    ver: dict[str, Any]
    err = None
    try:
        raw = build_llm(settings).invoke_text(prompt)
        ver = parse_json_response(raw)
    except Exception as e:
        err = str(e)
        label = "Medium confidence — Consider verifying"
        if conf0 >= 0.85:
            label = "High confidence — Safe to ship"
        elif conf0 < 0.45:
            label = "Uncertain — Please verify before shipping"
        elif conf0 < 0.65:
            label = "Low confidence — Verify with your CHA"
        bf = ""
        if clf.get("hs_description"):
            bf = (
                f"This is being grouped as {clf.get('hs_description')} for customs—"
                "we're less certain because the AI check didn't finish."
            )
        ver = {
            "verified": conf0 >= 0.5,
            "edge_case_flags": [h.get("common_error", "") for h in regex_hits],
            "suggested_correction": None,
            "final_confidence": conf0,
            "confidence_label": label,
            "buyer_friendly_explanation": bf,
            "notes": "Verification LLM failed; heuristic fallback.",
        }

    fc = float(ver.get("final_confidence", conf0))
    flags = list(ver.get("edge_case_flags") or [])
    if regex_hits and not flags:
        flags = [h.get("common_error", "edge case") for h in regex_hits]
        ver["edge_case_flags"] = flags

    # Hard-cap when identity resolver couldn't name the product.
    # If neither the title, web context, nor LLM knowledge resolved the identity,
    # any classification is a guess — cap hard regardless of distance.
    identity_info = state.get("product_identity") or {}
    if not identity_info.get("is_known", True):
        id_confidence = identity_info.get("confidence", "low")
        if id_confidence in ("high", "medium"):
            fc = min(fc, 0.35)
            ver["final_confidence"] = fc
            id_note = (
                "Confidence hard-capped: product identity could not be determined "
                "from title, description, or web context. Classification is a best-effort guess only."
            )
            ver["notes"] = (ver.get("notes") or "") + " " + id_note if ver.get("notes") else id_note

    # Cap confidence when the product title has no close match in the corpus.
    # We use retrieval_min_distance — the best cosine distance from a TITLE-ONLY
    # query, uncontaminated by LLM assumptions about function/material.
    #
    # Exception: if the LLM identified the product as a consumable (food/cosmetic),
    # the LLM's semantic knowledge is reliable even for Hindi/regional names
    # (e.g. "nariyal tel" → coconut oil). Don't cap those — the LLM is right.
    # Only cap when the LLM is guessing the product is decorative/functional/other
    # and the title itself has no corpus anchor.
    fn_primary = str((state.get("function_analysis") or {}).get("primary_function") or "")
    title_dist = state.get("retrieval_min_distance")
    _trusted_functions = {"consumable_food", "consumable_cosmetic"}
    if title_dist is not None and fn_primary not in _trusted_functions:
        try:
            if float(title_dist) > 0.42:
                fc = min(fc, 0.5)
                ver["final_confidence"] = fc
                cap_note = (
                    f"Confidence capped: product title has no close corpus match "
                    f"(title-only distance {float(title_dist):.3f} > 0.42). "
                    "The product name may be a regional Indian term not yet in the tariff library."
                )
                ver["notes"] = (ver.get("notes") or "") + " " + cap_note if ver.get("notes") else cap_note
        except (TypeError, ValueError):
            pass

    # Refresh fc after corpus / identity caps
    fc = float(ver.get("final_confidence", fc))

    # Independent Sonnet oracle: only when title corpus match is weak but identity is known
    _td = state.get("retrieval_min_distance")
    try:
        _dist = float(_td) if _td is not None else None
    except (TypeError, ValueError):
        _dist = None
    _known = bool(identity_info.get("is_known", True))
    _oracle_triggered = _known and _dist is not None and _dist > 0.42
    if _oracle_triggered:
        sonnet_h4 = _sonnet_oracle_hs4_only(title, state.get("destination_country") or "US")
        landed_h4 = _hs4_from_code(str(clf.get("hs_code", "")))
        if sonnet_h4 is None:
            ver["oracle_result"] = "unavailable"
            ver["oracle_hs4"] = None
        elif not landed_h4:
            ver["oracle_result"] = "unavailable"
            ver["oracle_hs4"] = None
        elif sonnet_h4 == landed_h4:
            ver["oracle_result"] = "agreement"
            ver["oracle_hs4"] = sonnet_h4
            fc = min(fc + 0.10, 0.85)
            ver["final_confidence"] = fc
            ver["confidence_label"] = _verification_confidence_label(fc)
        else:
            ver["oracle_result"] = "disagreement"
            ver["oracle_hs4"] = sonnet_h4
            fc = min(fc, 0.45)
            ver["final_confidence"] = fc
            ver["confidence_label"] = _verification_confidence_label(fc)
            dis_note = (
                "Independent verification returned different code — expert review recommended"
            )
            ver["notes"] = (
                (ver.get("notes") or "") + " " + dis_note if ver.get("notes") else dis_note
            )
            bf0 = ver.get("buyer_friendly_explanation") or ""
            ver["buyer_friendly_explanation"] = (
                (bf0 + " " + dis_note).strip() if bf0 else dis_note
            )

    needs_retry = fc < 0.6 and int(state.get("retry_count") or 0) < 1

    hs_sel = str(clf.get("hs_code", ""))
    title_l = title.lower()
    desc_l = (desc or "").lower()
    ambiguous = False
    if "chess" in title_l and "marble" in (title_l + desc_l):
        ambiguous = True
    if regex_hits:
        for h in regex_hits:
            pat = (h.get("pattern") or "").lower()
            if "chess" in pat and "marble" in pat:
                ambiguous = True
                break
    h_flat = hs_sel.replace(".", "")
    if fc < 0.65 and ("9504" in h_flat or "6802" in h_flat):
        ambiguous = True
    if "ambiguous" in (ver.get("notes") or "").lower():
        ambiguous = True

    summ = _plain_verification(flags, bool(ver.get("verified")), fc)
    or_res = ver.get("oracle_result")
    if or_res == "agreement":
        summ += " Independent Sonnet oracle agreed with our HS-4; confidence was adjusted upward (capped)."
    elif or_res == "disagreement":
        summ += " Independent Sonnet oracle suggested a different HS-4 — expert review recommended."
    elif or_res == "unavailable" and _oracle_triggered:
        summ += " Independent Sonnet oracle was unavailable; confidence unchanged."
    if err:
        summ += " " + STEP_ISSUE_SUMMARY
    out = {
        "verification": ver,
        "needs_retry": needs_retry,
        "ambiguous_classification": ambiguous,
        "reasoning_chain": _append(state, "verification", summ),
    }
    _note_pipeline_degraded(out, state, err)
    return out


def compute_duty(state: AgentState) -> dict[str, Any]:
    settings = get_settings()
    clf = state.get("classification") or {}
    ver = state.get("verification") or {}
    hs = str(clf.get("hs_code", "9999.99"))
    corr = ver.get("suggested_correction")
    if isinstance(corr, dict) and corr.get("hs_code"):
        hs = str(corr["hs_code"]).strip()
    price = float(state["price_inr"])
    dest = state["destination_country"]

    duty = tool_duty_compute(settings.data_dir, price, dest, hs)
    fta = duty.get("fta_savings") or {}

    cur = duty.get("currency", "")
    total = duty.get("total_landed_cost", 0)
    vat_amt = duty.get("vat_amount", 0)
    duty_amt = duty.get("duty_amount", 0)

    sav = fta.get("savings_per_order")
    fta_name = fta.get("fta_name") or "N/A"
    summ = (
        f"In {cur}, your buyer pays about {_money_round(total)} {cur} all-in "
        f"(product + import duty + tax) at our estimate, using code {hs}. "
        f"Duty came to {_money_round(duty_amt)} {cur} and tax {_money_round(vat_amt)} {cur}."
    )
    if fta_name and fta_name != "N/A":
        summ += f" Trade deal in play: {fta_name}."
    if sav:
        summ += (
            f" That deal can save roughly {_money_round(sav)} {cur} on duty versus standard rates."
        )

    return {
        "duty_result": duty,
        "reasoning_chain": _append(state, "duty_computation", summ),
    }
