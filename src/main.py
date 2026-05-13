"""FastAPI application — landed cost API + static demo."""

from __future__ import annotations

import logging
import os

# Limit BLAS/torch thread explosion on small Railway instances (reduces RAM spikes).
os.environ.setdefault("OMP_NUM_THREADS", "1")
os.environ.setdefault("MKL_NUM_THREADS", "1")
os.environ.setdefault("TOKENIZERS_PARALLELISM", "false")

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)
logger.info("Starting Landed API...")

import json
import time
import uuid
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any, Optional, cast

from fastapi import FastAPI, Header, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from starlette.responses import Response

from src.agent.graph import build_agent_graph
from src.agent.state import AgentState
from src.config import get_settings
from src.duty.calculator import DutyCalculator
from src.http_middleware import (
    RequestTimingMiddleware,
    client_identity_for_limit,
    enforce_optional_api_key,
    extract_api_key,
)
from src.db.query_log import fetch_recent, init_db, log_query, submit_correction
from src.duty.currency import normalize_country_code
from src.hs_lookup import enrich_hs_description
from src.rate_limit import LandedCostRateLimiter
from src.models import (
    AlternativeHS,
    Breakdown,
    ClassifyUrlRequest,
    FTASavings,
    HSCodeCorrectionRequest,
    LandedCostRequest,
    LandedCostResponse,
    ReasoningStep,
)
from src.url_scrape import extract_product_from_url, url_is_public_http

FRIENDLY_FALLBACK_ERROR = (
    "Our AI engine is temporarily unavailable. "
    "This estimate uses basic fallback rules—not a full product review."
)


def _corpus_warmup_sync() -> None:
    """Ensure hs_codes_full Chroma collection exists (Railway ephemeral disk).

    Runs best-effort: failures are logged and the API stays up (retrieval may be empty).
    Uses file-streaming ingest + smaller batches to reduce peak RAM during embed.
    """
    if os.environ.get("LANDED_SKIP_CORPUS_WARMUP", "").strip().lower() in (
        "1",
        "true",
        "yes",
    ):
        logger.info("Skipping corpus warmup (LANDED_SKIP_CORPUS_WARMUP is set).")
        return

    try:
        from src.rag.vector_store import (
            COLLECTION_FULL,
            collection_document_count,
            get_client,
            ingest_hs_full_jsons,
        )

        settings = get_settings()
        hs_full_dir = settings.data_dir / "hs_codes_full"
        try:
            client = get_client(settings.vector_store_path)
            count = collection_document_count(client, COLLECTION_FULL)
        except Exception as e:
            logger.exception("ChromaDB client open failed: %s", e)
            return

        logger.info("ChromaDB has %s documents (collection %s)", count, COLLECTION_FULL)
        if count >= 1000:
            return
        if not hs_full_dir.is_dir():
            logger.error(
                "Corpus build skipped — missing directory %s",
                hs_full_dir,
            )
            return

        batch_raw = os.environ.get("LANDED_CHROMA_INGEST_BATCH", "32").strip()
        try:
            batch_size = max(8, int(batch_raw))
        except ValueError:
            batch_size = 32

        logger.info(
            "Corpus empty — building from JSON (stream_by_file=True, batch_size=%s)...",
            batch_size,
        )
        try:
            added = ingest_hs_full_jsons(
                hs_full_dir,
                settings.vector_store_path,
                reset=True,
                batch_size=batch_size,
                stream_by_file=True,
            )
            logger.info("Corpus ingest added %s rows", added)
        except Exception as e:
            logger.exception("Corpus ingest failed (API still running): %s", e)
            return

        try:
            client = get_client(settings.vector_store_path)
            count = collection_document_count(client, COLLECTION_FULL)
            logger.info("Corpus built: %s documents", count)
        except Exception as e:
            logger.exception("Could not re-open Chroma after ingest: %s", e)
    except Exception as e:
        logger.exception("Corpus warmup outer failure: %s", e)


def _buyer_confidence_label(confidence: float) -> str:
    c = float(confidence)
    if c >= 0.85:
        return "High confidence — Safe to ship"
    if c >= 0.65:
        return "Medium confidence — Consider verifying"
    if c >= 0.45:
        return "Low confidence — Verify with your CHA"
    return "Uncertain — Please verify before shipping"


@asynccontextmanager
async def lifespan(app: FastAPI):
    import asyncio

    settings = get_settings()
    prov = (settings.llm_provider or "").strip().lower()
    if prov == "groq" and not (settings.groq_api_key or "").strip():
        logger.warning(
            "GROQ_API_KEY is unset — classify/verify will fail until it is configured."
        )
    if prov in ("anthropic", "claude") and not (settings.anthropic_api_key or "").strip():
        logger.warning(
            "ANTHROPIC_API_KEY is unset — LLM steps will fail until it is configured."
        )
    if prov == "openai" and not (
        (settings.openai_api_key or "").strip() or os.environ.get("OPENAI_API_KEY", "").strip()
    ):
        logger.warning(
            "OPENAI_API_KEY is unset — classify/verify will fail until it is configured."
        )

    init_db(settings.query_log_db)
    app.state.graph = build_agent_graph()
    app.state.landed_cost_limiter = LandedCostRateLimiter(
        settings.landed_rate_limit_land_cost_per_minute
    )

    async def _corpus_background() -> None:
        try:
            await asyncio.to_thread(_corpus_warmup_sync)
        except Exception:
            logger.exception("Background corpus warmup crashed")

    asyncio.create_task(_corpus_background())
    logger.info(
        "Landed API startup complete (DB + agent graph; Chroma warmup in background)."
    )
    yield


app = FastAPI(title="Landed", version="0.1.1", lifespan=lifespan)


@app.api_route("/health", methods=["GET", "HEAD"], include_in_schema=False)
@app.api_route("/api/v1/health", methods=["GET", "HEAD"], tags=["meta"])
async def railway_health_check(request: Request):
    """Railway/load-balancer liveness: no DB, no Chroma, must stay fast (<1s)."""
    if request.method == "HEAD":
        return Response(status_code=200)
    return {"status": "ok"}


@app.get("/ping")
async def ping():
    return "pong"


# Request timing first (inner); CORS last so it wraps the app (handles OPTIONS / preflight first).
app.add_middleware(RequestTimingMiddleware)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

ROOT = Path(__file__).resolve().parents[1]
DEMO_DIR = ROOT / "demo"
EVAL_HTML = DEMO_DIR / "eval.html"
EVAL_RESULTS_JSON = ROOT / "docs" / "eval_results.json"
EVAL_RESULTS_LARGE_JSON = ROOT / "docs" / "eval_results_large.json"


def _simple_explanation(ver: dict, clf: dict) -> str:
    """Prefer LLM buyer line from verification; else a short heuristic blurb."""
    raw = ver.get("buyer_friendly_explanation")
    if raw and str(raw).strip():
        return str(raw).strip()
    hs = str(clf.get("hs_code", "") or "")
    desc = str(clf.get("hs_description", "") or "").strip()
    factors = clf.get("key_factors") or []
    first = str(factors[0]) if factors else ""
    if hs and desc:
        base = (
            f'For import rules, this is treated like "{desc}" (code {hs}) — '
            "that's the bucket customs uses to decide duty."
        )
        if first:
            return base + f" Main reason: {first}."
        return base
    return ""


def _initial_state(req: LandedCostRequest) -> AgentState:
    base: dict[str, Any] = {
        "product_title": req.product_title,
        "product_description": req.product_description,
        "material_input": req.material,
        "weight_grams": req.weight_grams,
        "price_inr": req.price_inr,
        "destination_country": req.destination_country,
        "reasoning_chain": [],
        "retry_count": 0,
        "needs_retry": False,
        "is_retry": False,
    }
    orc = getattr(req, "oracle_ruling_context", None)
    if orc is not None and str(orc).strip():
        base["oracle_retrieval_document"] = str(orc).strip()
    return cast(AgentState, base)


def _build_response(
    final: AgentState,
    *,
    session_id: Optional[str] = None,
    include_retrieval_debug: bool = False,
) -> LandedCostResponse:
    clf = final.get("classification") or {}
    ver = final.get("verification") or {}
    duty = final.get("duty_result") or {}
    fta = duty.get("fta_savings") or {}

    alts_raw = clf.get("alternatives") or []
    alternatives: list[AlternativeHS] = []
    for a in alts_raw:
        if isinstance(a, dict):
            try:
                alternatives.append(
                    AlternativeHS(
                        hs_code=str(a.get("hs_code", "")),
                        description=str(a.get("description", "")),
                        confidence=float(a.get("confidence", 0)),
                        why_not=str(a.get("why_not", "")),
                    )
                )
            except Exception:
                continue

    chain_raw = final.get("reasoning_chain") or []
    reasoning_chain = [
        ReasoningStep(step=str(x.get("step", "")), summary=str(x.get("summary", "")))
        for x in chain_raw
        if isinstance(x, dict)
    ]

    breakdown = Breakdown(
        product_value_inr=float(duty.get("product_value_inr", 0)),
        product_value_dest=float(duty.get("product_value_dest", 0)),
        currency=str(duty.get("currency", "USD")),
        exchange_rate=float(duty.get("exchange_rate", 0)),
        mfn_duty_rate_pct=float(duty.get("mfn_duty_rate_pct", 0)),
        effective_duty_rate_pct=float(duty.get("effective_duty_rate_pct", 0)),
        duty_type=str(duty.get("duty_type", "MFN")),
        duty_amount=float(duty.get("duty_amount", 0)),
        vat_name=str(duty.get("vat_name", "VAT")),
        vat_rate_pct=float(duty.get("vat_rate_pct", 0)),
        vat_amount=float(duty.get("vat_amount", 0)),
        total_landed_cost=float(duty.get("total_landed_cost", 0)),
        de_minimis_applied=bool(duty.get("de_minimis_applied", False)),
    )

    fta_savings = FTASavings(
        fta_applicable=bool(fta.get("fta_applicable")),
        fta_name=fta.get("fta_name"),
        fta_rate=fta.get("fta_rate"),
        standard_duty_rate_pct=fta.get("standard_duty_rate_pct"),
        preferential_rate=fta.get("preferential_rate"),
        standard_duty_inr=fta.get("standard_duty_inr"),
        preferential_duty_inr=fta.get("preferential_duty_inr"),
        duty_with_fta=fta.get("duty_with_fta"),
        duty_without_fta=fta.get("duty_without_fta"),
        savings_per_order=fta.get("savings_per_order"),
        requires_coo=fta.get("requires_coo"),
        rules_of_origin=fta.get("rules_of_origin"),
    )

    factors = clf.get("key_factors") or []
    if not isinstance(factors, list):
        factors = []

    conf = float(ver.get("final_confidence", clf.get("confidence", 0)))
    hs_code = str(clf.get("hs_code", ""))
    hs_description = enrich_hs_description(hs_code, str(clf.get("hs_description", "")))
    clf_blurb = {**clf, "hs_description": hs_description}

    retrieved_hs_hits: Optional[list[dict[str, Any]]] = None
    precedent_hits: Optional[list[dict[str, Any]]] = None
    if include_retrieval_debug:
        raw_hits = final.get("retrieved_codes") or []
        retrieved_hs_hits = []
        for h in raw_hits[:12]:
            if not isinstance(h, dict):
                continue
            doc = str(h.get("document") or "")
            retrieved_hs_hits.append(
                {
                    "hs_code": h.get("hs_code"),
                    "description": h.get("description") or h.get("heading_description"),
                    "distance": h.get("distance"),
                    "document": doc[:8000],
                }
            )
        raw_prec = final.get("precedents") or []
        precedent_hits = []
        for p in raw_prec[:12]:
            if not isinstance(p, dict):
                continue
            precedent_hits.append(
                {
                    "hs_code_ruled": p.get("hs_code_ruled"),
                    "ruling_id": p.get("ruling_id") or p.get("id"),
                    "product_description": str(p.get("product_description") or "")[:4000],
                    "document": str(p.get("document") or "")[:8000],
                }
            )

    return LandedCostResponse(
        hs_code=hs_code,
        hs_description=hs_description,
        classification_confidence=conf,
        confidence_label=_buyer_confidence_label(conf),
        classification_reasoning=str(clf.get("reasoning", "")),
        simple_explanation=_simple_explanation(ver, clf_blurb) or None,
        key_factors=[str(x) for x in factors],
        alternatives=alternatives,
        reasoning_chain=reasoning_chain,
        session_id=session_id,
        breakdown=breakdown,
        fta_savings=fta_savings,
        ambiguous_classification=bool(final.get("ambiguous_classification", False)),
        error=final.get("error"),
        oracle_result=ver.get("oracle_result"),
        oracle_hs4=ver.get("oracle_hs4"),
        retrieved_hs_hits=retrieved_hs_hits,
        precedent_hits=precedent_hits,
    )


def _finalize_response(
    resp: LandedCostResponse,
    *,
    extracted_title: str | None = None,
    extracted_description: str | None = None,
    url_fetch_fallback: bool | None = None,
) -> LandedCostResponse:
    updates: dict = {}
    if extracted_title is not None:
        updates["extracted_title"] = extracted_title
    if extracted_description is not None:
        updates["extracted_description"] = extracted_description
    if url_fetch_fallback is not None:
        updates["url_fetch_fallback"] = url_fetch_fallback
    if updates:
        return resp.model_copy(update=updates)
    return resp


def _run_landed_cost(
    req: LandedCostRequest,
    request: Request,
    presented: str | None,
    *,
    extracted_title: str | None = None,
    extracted_description: str | None = None,
    url_fetch_fallback: bool | None = None,
) -> LandedCostResponse:
    settings = get_settings()
    enforce_optional_api_key(settings, presented)
    request.app.state.landed_cost_limiter.check(
        client_identity_for_limit(request, presented)
    )

    graph = request.app.state.graph
    init = _initial_state(req)
    session_id = str(uuid.uuid4())
    t0 = time.perf_counter()
    final: AgentState | None = None
    err_msg: str | None = None
    try:
        final = graph.invoke(init)
    except Exception:
        err_msg = "Agent execution failed"
    latency_ms = int((time.perf_counter() - t0) * 1000)
    if err_msg or not final or not final.get("duty_result"):
        return _finalize_response(
            _fallback_payload(req),
            extracted_title=extracted_title,
            extracted_description=extracted_description,
            url_fetch_fallback=url_fetch_fallback,
        )
    try:
        resp = _build_response(
            final,
            session_id=session_id,
            include_retrieval_debug=bool(getattr(req, "include_retrieval_debug", False)),
        )
        log_query(
            settings.query_log_db,
            session_id,
            req.product_title,
            dict(final),
            str(final.get("classification_model_used") or "unknown"),
            latency_ms,
        )
        return _finalize_response(
            resp,
            extracted_title=extracted_title,
            extracted_description=extracted_description,
            url_fetch_fallback=url_fetch_fallback,
        )
    except Exception:
        return _finalize_response(
            _fallback_payload(req),
            extracted_title=extracted_title,
            extracted_description=extracted_description,
            url_fetch_fallback=url_fetch_fallback,
        )


def _fallback_payload(
    req: LandedCostRequest,
    classification_reasoning: str | None = None,
) -> LandedCostResponse:
    settings = get_settings()
    calc = DutyCalculator(settings.data_dir)
    duty = calc.compute(req.price_inr, req.destination_country, "9999.99")
    fta = duty.get("fta_savings") or {}
    cr = classification_reasoning or (
        "The full classification assistant did not finish, so we used a generic import "
        "category. Someone who specializes in customs can narrow this down for you."
    )
    return LandedCostResponse(
        hs_code="9999.99",
        hs_description="Unable to classify — fallback tariff bucket",
        classification_confidence=0.0,
        confidence_label=_buyer_confidence_label(0.0),
        classification_reasoning=cr,
        simple_explanation="We couldn't put this in a specific product category, so duty uses a generic fallback—get a human review before you rely on the number.",
        key_factors=[],
        alternatives=[],
        reasoning_chain=[
            ReasoningStep(
                step="pipeline",
                summary="Classification agent unavailable; duty estimate uses generic bucket 99.",
            )
        ],
        breakdown=Breakdown(
            product_value_inr=float(duty.get("product_value_inr", 0)),
            product_value_dest=float(duty.get("product_value_dest", 0)),
            currency=str(duty.get("currency", "USD")),
            exchange_rate=float(duty.get("exchange_rate", 0)),
            mfn_duty_rate_pct=float(duty.get("mfn_duty_rate_pct", 0)),
            effective_duty_rate_pct=float(duty.get("effective_duty_rate_pct", 0)),
            duty_type=str(duty.get("duty_type", "MFN")),
            duty_amount=float(duty.get("duty_amount", 0)),
            vat_name=str(duty.get("vat_name", "VAT")),
            vat_rate_pct=float(duty.get("vat_rate_pct", 0)),
            vat_amount=float(duty.get("vat_amount", 0)),
            total_landed_cost=float(duty.get("total_landed_cost", 0)),
            de_minimis_applied=bool(duty.get("de_minimis_applied", False)),
        ),
        fta_savings=FTASavings(
            fta_applicable=bool(fta.get("fta_applicable")),
            fta_name=fta.get("fta_name"),
            fta_rate=fta.get("fta_rate"),
            standard_duty_rate_pct=fta.get("standard_duty_rate_pct"),
            preferential_rate=fta.get("preferential_rate"),
            standard_duty_inr=fta.get("standard_duty_inr"),
            preferential_duty_inr=fta.get("preferential_duty_inr"),
            duty_with_fta=fta.get("duty_with_fta"),
            duty_without_fta=fta.get("duty_without_fta"),
            savings_per_order=fta.get("savings_per_order"),
            requires_coo=fta.get("requires_coo"),
            rules_of_origin=fta.get("rules_of_origin"),
        ),
        error=FRIENDLY_FALLBACK_ERROR,
    )


@app.get("/eval")
def eval_dashboard():
    return FileResponse(EVAL_HTML)


@app.get("/api/v1/eval-results")
def eval_results():
    if EVAL_RESULTS_JSON.exists():
        return json.loads(EVAL_RESULTS_JSON.read_text(encoding="utf-8"))
    return {"error": "Run scripts/eval_accuracy.py first"}


@app.get("/api/v1/eval-results-large")
def eval_results_large():
    if EVAL_RESULTS_LARGE_JSON.exists():
        return json.loads(EVAL_RESULTS_LARGE_JSON.read_text(encoding="utf-8"))
    return {"error": "Run scripts/eval_large.py first (docs/eval_results_large.json missing)"}


@app.post("/api/v1/correct")
def correct_hs_code(body: HSCodeCorrectionRequest):
    submit_correction(
        get_settings().query_log_db,
        body.session_id,
        body.corrected_hs_code,
    )
    return {"status": "ok", "session_id": body.session_id}


@app.get("/api/v1/query-log")
def query_log_debug():
    """Last 50 query_log rows (debug — no auth for now)."""
    return fetch_recent(get_settings().query_log_db, 50)


@app.get("/api/v1/supported-countries")
def supported_countries():
    return {
        "countries": [
            {"code": "AE", "name": "United Arab Emirates", "currency": "AED"},
            {"code": "US", "name": "United States", "currency": "USD"},
            {"code": "GB", "name": "United Kingdom", "currency": "GBP"},
            {"code": "AU", "name": "Australia", "currency": "AUD"},
            {"code": "SA", "name": "Saudi Arabia", "currency": "SAR"},
            {"code": "ZA", "name": "South Africa", "currency": "ZAR"},
        ]
    }


@app.post("/api/v1/landed-cost", response_model=LandedCostResponse)
def landed_cost(
    req: LandedCostRequest,
    request: Request,
    x_api_key: Optional[str] = Header(None, alias="X-API-Key"),
    authorization: Optional[str] = Header(None),
):
    presented = extract_api_key(x_api_key, authorization)
    return _run_landed_cost(req, request, presented)


@app.post("/api/v1/classify-url", response_model=LandedCostResponse)
def classify_url(
    body: ClassifyUrlRequest,
    request: Request,
    x_api_key: Optional[str] = Header(None, alias="X-API-Key"),
    authorization: Optional[str] = Header(None),
):
    presented = extract_api_key(x_api_key, authorization)
    raw_url = (body.url or "").strip()
    if not raw_url or not url_is_public_http(raw_url):
        raise HTTPException(
            status_code=400,
            detail="Couldn't read that URL. Try describing your product instead.",
        )

    title, description, used_kw_fallback = extract_product_from_url(raw_url)

    dest = normalize_country_code(body.destination_country.strip())
    price = body.price_inr
    if price is None or float(price) <= 0:
        price = 100.0
    desc_for_agent = description[:4000] if description else None
    note = "Classified from URL keywords (page blocked)" if used_kw_fallback else None
    if note and desc_for_agent:
        desc_for_agent = f"{note}\n\n{desc_for_agent}"
    elif note:
        desc_for_agent = note

    landed_req = LandedCostRequest(
        product_title=title[:500],
        product_description=desc_for_agent,
        destination_country=dest,
        price_inr=float(price),
    )
    preview = description[:600] if description else None
    if used_kw_fallback:
        preview = note
    return _run_landed_cost(
        landed_req,
        request,
        presented,
        extracted_title=title,
        extracted_description=preview,
        url_fetch_fallback=used_kw_fallback,
    )


STATIC_DIR = ROOT / "src" / "static"
INDEX_HTML = STATIC_DIR / "index.html"


@app.get("/")
def serve_landing():
    """Serve SPA HTML. Do not mount StaticFiles at '/' — it intercepts POST /api/v1/* with 405."""
    if not INDEX_HTML.is_file():
        raise HTTPException(status_code=404, detail="src/static/index.html missing")
    return FileResponse(INDEX_HTML)


@app.get("/index.html")
def serve_landing_index():
    if INDEX_HTML.is_file():
        return FileResponse(INDEX_HTML)
    raise HTTPException(status_code=404, detail="Not found")


# Mount static demo only after all API routes and HTML routes are registered.
if DEMO_DIR.exists():
    app.mount("/demo", StaticFiles(directory=str(DEMO_DIR), html=True), name="demo")
