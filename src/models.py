"""Pydantic request and response schemas for the Landed API."""

from __future__ import annotations

from typing import Any, Optional

from pydantic import BaseModel, Field


class HSCodeCorrectionRequest(BaseModel):
    session_id: str = Field(..., description="Session id returned server-side for this quote (logged).")
    corrected_hs_code: str = Field(..., description="Expert-corrected HS code")


class ClassifyUrlRequest(BaseModel):
    url: str = Field(..., description="Product page URL (Shopify, Etsy, etc.)")
    destination_country: str = Field(
        ...,
        description="Destination: US, AE, GB, AU, ZA, UAE, UK, etc.",
    )
    price_inr: Optional[float] = Field(
        None,
        description="Optional INR price for duty estimate; placeholder used if omitted.",
    )


class LandedCostRequest(BaseModel):
    product_title: str = Field(..., description="Product title or name")
    product_description: Optional[str] = Field(None, description="Longer product description")
    material: Optional[str] = Field(None, description="Stated material / composition")
    weight_grams: Optional[int] = None
    price_inr: float = Field(..., gt=0, description="Product price in INR")
    destination_country: str = Field(
        ...,
        description="Destination: AE, US, GB, AU, SA, ZA (or full names UAE, USA, UK, Australia, Saudi Arabia, South Africa)",
    )
    include_retrieval_debug: bool = Field(
        False,
        description="If true, include retrieved tariff chunks and CBIC precedents for benchmark / error taxonomy.",
    )
    oracle_ruling_context: Optional[str] = Field(
        None,
        description=(
            "When set (oracle experiment), this full ruling excerpt replaces tariff vector retrieval "
            "as the sole HS context chunk."
        ),
    )

    model_config = {"populate_by_name": True}


class ReasoningStep(BaseModel):
    step: str
    summary: str


class AlternativeHS(BaseModel):
    hs_code: str
    description: str
    confidence: float
    why_not: str


class Breakdown(BaseModel):
    product_value_inr: float
    product_value_dest: float
    currency: str
    exchange_rate: float
    mfn_duty_rate_pct: float
    effective_duty_rate_pct: float
    duty_type: str
    duty_amount: float
    vat_name: str
    vat_rate_pct: float
    vat_amount: float
    total_landed_cost: float
    de_minimis_applied: bool


class FTASavings(BaseModel):
    fta_applicable: bool = False
    fta_name: Optional[str] = None
    fta_rate: Optional[float] = Field(None, description="Preferential duty % under FTA when applicable.")
    standard_duty_rate_pct: Optional[float] = None
    preferential_rate: Optional[float] = None
    standard_duty_inr: Optional[float] = None
    preferential_duty_inr: Optional[float] = None
    duty_with_fta: Optional[float] = None
    duty_without_fta: Optional[float] = None
    savings_per_order: Optional[float] = None
    requires_coo: Optional[bool] = None
    rules_of_origin: Optional[str] = None


class LandedCostResponse(BaseModel):
    hs_code: str
    hs_description: str
    classification_confidence: float
    confidence_label: str
    classification_reasoning: str
    simple_explanation: Optional[str] = Field(
        None,
        description="Same story as classification_reasoning, rewritten for non-experts (plain English).",
    )
    key_factors: list[str]
    alternatives: list[AlternativeHS]
    reasoning_chain: list[ReasoningStep]
    breakdown: Breakdown
    fta_savings: FTASavings
    disclaimer: str = "Estimates are indicative. Actual duties may vary based on customs assessment."
    ambiguous_classification: bool = False
    error: Optional[str] = Field(None, description="Non-fatal pipeline note if any")
    session_id: Optional[str] = Field(
        None,
        description="Server-generated id for this quote; use with POST /api/v1/correct if fixing HS.",
    )
    extracted_title: Optional[str] = Field(
        None,
        description="Set when the product text came from a URL scrape (classify-url).",
    )
    extracted_description: Optional[str] = Field(
        None,
        description="Snippet of description scraped from the URL, if any.",
    )
    url_fetch_fallback: bool = Field(
        False,
        description="True when the page could not be fetched and keywords were taken from the URL path.",
    )
    oracle_result: Optional[str] = Field(
        None,
        description="Sonnet HS-4 oracle: agreement, disagreement, unavailable, or unset.",
    )
    oracle_hs4: Optional[str] = Field(
        None,
        description="4-digit HS from Sonnet oracle when it disagrees (or agreed, same field).",
    )
    retrieved_hs_hits: Optional[list[dict[str, Any]]] = Field(
        None,
        description="Tariff-library vector hits (when include_retrieval_debug was set on the request).",
    )
    precedent_hits: Optional[list[dict[str, Any]]] = Field(
        None,
        description="CBIC precedent vector hits (when include_retrieval_debug was set).",
    )
