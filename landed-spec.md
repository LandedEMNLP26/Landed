# Landed — Leg 1 Specification
## AI-Powered Landed Cost Intelligence for Indian Cross-Border D2C Commerce

---

## One-Line Summary

Landed helps Indian D2C brands show the true total price to international buyers — before checkout.

---

## The Problem (With Sources)

| Stat | Source |
|------|--------|
| 48% of cross-border shoppers abandon carts due to unexpected costs | Baymard Institute, 2025 |
| 58% of cross-border buyers report surprise customs charges on delivery | Avalara Global Survey, Jul 2024 |
| 49% of buyers who face surprise fees refuse delivery entirely | Avalara, 2024 |
| 75% of buyers reconsider future purchases after hidden fee experience | Avalara, 2024 |
| 75% of businesses still ship DDU — buyer pays duties on arrival | Avalara, 2024 |
| $260 billion in recoverable revenue from surprise-cost abandonment | Neontri analysis, 2025 |
| 94% of businesses experience delays from incorrect customs docs | Neontri, 2025 |
| Shipping consumes 20-30% of order value for Indian D2C brands | eShipz, 2026 |

Indian D2C brands get international traffic from Instagram and social commerce. The demand exists. The sale dies at checkout because nobody tells the buyer what they'll actually pay including import duties and taxes. Amazon solves this internally (classify, calculate duties, ship DDP) but takes 25-30% in fees. Indian D2C brands on Shopify have no equivalent solution.

---

## What Landed Does

One API call:

**Input:** Product description + price (INR) + destination country
**Output:** Total landed cost in buyer's currency, with HS classification, duty breakdown, FTA savings opportunities, and full reasoning chain

---

## Why This Needs AI

Duty rates are a database lookup. Product classification is not.

"Handcrafted brass diya with meenakari enamel work" could be:
- HS 7419 (brass articles) — by material
- HS 8306 (ornamental articles) — by decorative function
- HS 9405 (lamps/lighting) — by functional use

Indian craft terms (Kundan, Meenakari, Bidri, Chikankari, Zari, Kalamkari) don't appear in standard tariff descriptions. Classification requires multi-step reasoning about material composition, product function, and craft technique.

---

## Architecture: Multi-Step Reasoning Agent

A single LangGraph agent that reasons through 6 steps, each using different tools. This is NOT a simple RAG query — it's a chain-of-thought reasoning pipeline with tool use and self-verification.

```
POST /api/v1/landed-cost
        │
        ▼
┌──────────────────────────────────────────────┐
│  STEP 1: MATERIAL EXTRACTION                  │
│                                               │
│  LLM parses product description to extract:   │
│  - Primary material (e.g., sterling silver)   │
│  - Secondary materials (kundan stones)        │
│  - Material percentages if stated             │
│  - Craft technique (kundan, meenakari, etc.)  │
│                                               │
│  Tool: LLM with structured output             │
└───────────────────┬──────────────────────────┘
                    │
                    ▼
┌──────────────────────────────────────────────┐
│  STEP 2: FUNCTION ANALYSIS                    │
│                                               │
│  LLM determines:                              │
│  - Primary function: decorative / functional  │
│    / wearable / consumable / art              │
│  - Product category                           │
│  - Construction: woven / knitted / carved     │
│    / molded / hand-assembled / etc.           │
│                                               │
│  Tool: LLM with category taxonomy             │
└───────────────────┬──────────────────────────┘
                    │
                    ▼
┌──────────────────────────────────────────────┐
│  STEP 3: HS CODE RETRIEVAL                    │
│                                               │
│  Using enriched query (material + function),  │
│  retrieve top-5 matching HS code sections     │
│  from ChromaDB vector store                   │
│                                               │
│  Tool: ChromaDB similarity search             │
└───────────────────┬──────────────────────────┘
                    │
                    ▼
┌──────────────────────────────────────────────┐
│  STEP 4: CLASSIFICATION REASONING             │
│                                               │
│  LLM receives ALL prior context:              │
│  - Original product description               │
│  - Extracted materials                         │
│  - Function analysis                           │
│  - Retrieved HS sections                       │
│                                               │
│  Reasons to final HS code with confidence,    │
│  explanation, key factors, and alternatives    │
│                                               │
│  Tool: LLM with Indian craft glossary prompt  │
└───────────────────┬──────────────────────────┘
                    │
                    ▼
┌──────────────────────────────────────────────┐
│  STEP 5: SELF-VERIFICATION                    │
│                                               │
│  Check classification against known edge      │
│  cases (saree ≠ clothing, brass kundan ≠      │
│  precious jewelry, ayurvedic cream ≠ medicine)│
│                                               │
│  If confidence < 0.6 AND retry_count < 1:     │
│  → Loop back to Step 3 with modified query    │
│                                               │
│  Output: verified classification with         │
│  final confidence + confidence label          │
│  (High / Medium / Low)                        │
│                                               │
│  Tool: Edge case database + conditional retry │
└───────────────────┬──────────────────────────┘
                    │
                    ▼
┌──────────────────────────────────────────────┐
│  STEP 6: DUTY & FTA COMPUTATION               │
│  (Deterministic — no LLM)                     │
│                                               │
│  1. MFN duty rate lookup (HS → country rate)  │
│  2. FTA preferential rate check               │
│  3. De minimis threshold check                │
│  4. VAT/GST calculation                       │
│  5. Currency conversion                       │
│  6. FTA savings estimate                      │
│                                               │
│  Tool: DutyCalculator (Python + CSV lookups)  │
└───────────────────┬──────────────────────────┘
                    │
                    ▼
             Final Response
        (includes full reasoning chain
         from every step — visible to user)
```

---

## Tech Stack

| Component | Choice |
|-----------|--------|
| Language | Python 3.11+ |
| API | FastAPI |
| Agent Framework | LangGraph |
| RAG | LangChain + ChromaDB |
| Embeddings | sentence-transformers/all-MiniLM-L6-v2 |
| LLM (local) | Ollama + Mistral-7B-Instruct-v0.3 |
| LLM (cloud fallback) | Groq free tier — Llama 3.1 8B Instant |
| Duty Data | Static CSV/JSON files |
| Demo UI | Single HTML file, vanilla JS |

**NOT using:** PostgreSQL, Redis, Celery, Docker, React, any paid APIs.

---

## Project Structure

```
landed/
├── landed-spec.md                     # This file
├── README.md
├── pyproject.toml
├── .env.example
│
├── src/
│   ├── __init__.py
│   ├── main.py                        # FastAPI app (3 endpoints)
│   ├── config.py                      # Settings from env vars
│   ├── models.py                      # Pydantic request/response schemas
│   │
│   ├── agent/                         # Multi-step reasoning agent
│   │   ├── __init__.py
│   │   ├── graph.py                   # LangGraph StateGraph — 6 nodes, conditional retry
│   │   ├── state.py                   # TypedDict for agent state
│   │   ├── nodes.py                   # Node functions: extract_materials, analyze_function, retrieve_hs_codes, classify, verify, compute_duty
│   │   ├── prompts.py                 # All prompts (material extraction, function analysis, classification with Indian craft glossary, verification)
│   │   └── tools.py                   # Tool wrappers: vector_search, duty_calc, fta_check, edge_case_check
│   │
│   ├── rag/                           # RAG infrastructure
│   │   ├── __init__.py
│   │   └── vector_store.py            # ChromaDB build + query
│   │
│   ├── duty/                          # Deterministic calculation
│   │   ├── __init__.py
│   │   ├── calculator.py              # DutyCalculator class
│   │   ├── fta.py                     # FTA lookup
│   │   └── currency.py                # FX rates + country→currency mapping
│   │
│   └── utils/
│       ├── __init__.py
│       └── llm.py                     # LLM factory: Ollama or Groq based on config
│
├── data/
│   ├── hs_codes/                      # One JSON per chapter (20 files)
│   │   ├── chapter_09_spices.json
│   │   ├── chapter_33_cosmetics.json
│   │   ├── chapter_42_leather.json
│   │   ├── chapter_44_wood.json
│   │   ├── chapter_46_basketwork.json
│   │   ├── chapter_50_silk.json
│   │   ├── chapter_52_cotton.json
│   │   ├── chapter_57_carpets.json
│   │   ├── chapter_61_knitted_clothing.json
│   │   ├── chapter_62_woven_clothing.json
│   │   ├── chapter_63_textile_articles.json
│   │   ├── chapter_68_stone.json
│   │   ├── chapter_69_ceramics.json
│   │   ├── chapter_71_jewelry.json
│   │   ├── chapter_74_copper_brass.json
│   │   ├── chapter_83_base_metal.json
│   │   ├── chapter_94_furniture.json
│   │   ├── chapter_95_toys_games.json
│   │   ├── chapter_96_misc.json
│   │   └── chapter_97_art.json
│   │
│   ├── duty_rates/                    # MFN rates per country
│   │   ├── ae_uae.csv
│   │   ├── us_usa.csv
│   │   ├── gb_uk.csv
│   │   ├── au_australia.csv
│   │   └── sa_saudi.csv
│   │
│   ├── fta_rates/                     # FTA preferential rates
│   │   ├── india_uae_cepa.csv
│   │   └── india_australia_ecta.csv
│   │
│   ├── edge_cases.json                # Known misclassification patterns
│   ├── de_minimis.json                # Duty-free thresholds by country
│   └── vat_rates.json                 # VAT/GST rates by country
│
├── scripts/
│   ├── build_vector_store.py          # Ingest HS JSONs → ChromaDB
│   └── demo.py                        # Run 10 test products, print reasoning chains
│
├── demo/
│   └── index.html                     # Single-page demo UI
│
├── tests/
│   ├── test_agent.py                  # Test full reasoning graph
│   ├── test_duty_calculator.py        # Test duty computation
│   ├── test_end_to_end.py             # Test API endpoint
│   └── fixtures/
│       └── sample_products.json       # 10 test products
│
└── docs/
    └── PRODUCT_THESIS.md              # Full vision (where this goes after Leg 1)
```

---

## Agent State

```python
from typing import TypedDict, Optional

class AgentState(TypedDict):
    # --- Input ---
    product_title: str
    product_description: Optional[str]
    material_input: Optional[str]
    weight_grams: Optional[int]
    price_inr: float
    destination_country: str

    # --- Step 1: Material Extraction ---
    materials: Optional[dict]
    # {
    #   "primary_material": "sterling silver",
    #   "secondary_materials": ["kundan stones", "gold foil"],
    #   "percentages": {"silver": 85, "stones": 10, "gold_foil": 5},
    #   "craft_technique": "kundan"
    # }

    # --- Step 2: Function Analysis ---
    function_analysis: Optional[dict]
    # {
    #   "primary_function": "wearable_decorative",
    #   "category": "jewelry",
    #   "construction": "hand_assembled",
    #   "is_finished_product": true
    # }

    # --- Step 3: Retrieved HS Codes ---
    retrieved_codes: Optional[list]  # Raw document chunks from ChromaDB

    # --- Step 4: Classification ---
    classification: Optional[dict]
    # {
    #   "hs_code": "7113.11",
    #   "hs_description": "Articles of jewelry of silver",
    #   "confidence": 0.91,
    #   "reasoning": "...",
    #   "key_factors": [...],
    #   "alternatives": [...]
    # }

    # --- Step 5: Verification ---
    verification: Optional[dict]
    # {
    #   "verified": true,
    #   "edge_case_flags": [],
    #   "final_confidence": 0.91,
    #   "confidence_label": "High — suitable for pricing decisions",
    #   "adjustments": null
    # }
    needs_retry: bool  # If True and retry_count < 1, loop back to Step 3
    retry_count: int

    # --- Step 6: Duty Result ---
    duty_result: Optional[dict]  # Full duty breakdown from DutyCalculator

    # --- Reasoning Chain (accumulated) ---
    reasoning_chain: list
    # [
    #   {"step": "material_extraction", "summary": "Primary: sterling silver 925. Technique: kundan stone-setting."},
    #   {"step": "function_analysis", "summary": "Wearable decorative item. Category: jewelry."},
    #   {"step": "hs_retrieval", "summary": "Retrieved 5 codes: 7113.11, 7113.19, 7117.19, 8306.29, 7116.20"},
    #   {"step": "classification", "summary": "7113.11 (silver jewelry) — confidence 0.91"},
    #   {"step": "verification", "summary": "Verified. No edge case flags."},
    #   {"step": "duty_computation", "summary": "MFN 5%, VAT 5%. Total: AED 219.40. CEPA savings: AED 9.95"}
    # ]
```

---

## LangGraph Definition

```python
from langgraph.graph import StateGraph, END

def build_agent_graph():
    workflow = StateGraph(AgentState)

    workflow.add_node("extract_materials", extract_materials)
    workflow.add_node("analyze_function", analyze_function)
    workflow.add_node("retrieve_hs_codes", retrieve_hs_codes)
    workflow.add_node("classify", classify_product)
    workflow.add_node("verify", verify_classification)
    workflow.add_node("compute_duty", compute_duty)

    workflow.set_entry_point("extract_materials")
    workflow.add_edge("extract_materials", "analyze_function")
    workflow.add_edge("analyze_function", "retrieve_hs_codes")
    workflow.add_edge("retrieve_hs_codes", "classify")
    workflow.add_edge("classify", "verify")

    # Conditional: retry if low confidence
    workflow.add_conditional_edges(
        "verify",
        should_retry,
        {
            "retry": "retrieve_hs_codes",  # Loop back with modified query
            "continue": "compute_duty"
        }
    )

    workflow.add_edge("compute_duty", END)

    return workflow.compile()

def should_retry(state: AgentState) -> str:
    if state.get("needs_retry") and state.get("retry_count", 0) < 1:
        return "retry"
    return "continue"
```

---

## Prompts

### Material Extraction Prompt

```
You are analyzing an Indian product to extract material composition.

Product:
- Title: {title}
- Description: {description}
- Stated material: {material}

Extract the following as JSON:
{
  "primary_material": "the main material by weight/value",
  "secondary_materials": ["list of other materials"],
  "percentages": {"material": percentage} (if stated or inferable),
  "craft_technique": "Indian craft technique if identifiable (kundan, meenakari, zari, bidri, chikankari, kalamkari, block_print, phulkari, dokra, lac, etc.) or null"
}

Indian craft technique reference:
- Kundan: stone-setting in gold foil on metal base
- Meenakari: enamel work on metal
- Zari: metallic thread in textiles (real zari = gold/silver, imitation = copper/polyester)
- Bidri: silver inlay on zinc-copper alloy
- Chikankari: hand embroidery on fabric (usually cotton or georgette)
- Kalamkari: hand-painted or block-printed textile
- Block print: carved wooden block printing on fabric
- Phulkari: embroidery on cotton (Punjab)
- Dokra/Dhokra: lost-wax brass casting
- Lac: natural resin for bangles and decorative items

Return ONLY valid JSON.
```

### Function Analysis Prompt

```
You are analyzing an Indian product to determine its primary function and category.

Product:
- Title: {title}
- Description: {description}
- Materials: {materials_json}

Determine the following as JSON:
{
  "primary_function": one of ["wearable_decorative", "functional_household", "consumable_food", "consumable_cosmetic", "decorative_display", "art_collectible", "textile_fabric", "game_toy"],
  "category": specific category like "jewelry", "clothing", "spice", "skincare", "statue", "fabric", "essential_oil", "bag", "game", etc.,
  "construction": one of ["woven", "knitted", "carved", "cast", "hand_assembled", "molded", "printed", "distilled", "ground", "sewn", "other"],
  "is_finished_product": true/false (a saree is unstitched fabric, not finished clothing)
}

IMPORTANT DISTINCTIONS:
- An unstitched saree is FABRIC (textile_fabric), not clothing (wearable_decorative)
- An ayurvedic face cream is COSMETIC (consumable_cosmetic), not medicine
- A decorative brass statue is DECORATIVE (decorative_display), not functional
- A chess set is primarily a GAME unless the material craftsmanship (marble, ivory) is the primary value

Return ONLY valid JSON.
```

### Classification Prompt

```
You are an expert Indian customs classification agent. Classify this product into an HS (Harmonized System) tariff code.

PRODUCT DETAILS:
- Title: {title}
- Description: {description}
- Materials: {materials_json}
- Function: {function_json}

RELEVANT HS CODE SECTIONS (from tariff database):
{retrieved_context}

CLASSIFICATION RULES:
1. Classify by PRIMARY MATERIAL unless the product has a more specific functional heading
2. For composite products, classify by material giving ESSENTIAL CHARACTER
3. "Handmade" or "handcrafted" does not change classification
4. Decorative articles of base metal → 8306 if primarily ornamental
5. Clothing: woven = Ch.62, knitted = Ch.61. Material determines subheading.
6. Unstitched fabric (sarees, dupattas) → classify as fabric by material, NOT as clothing
7. Imitation jewelry (base metal, even with precious plating) → 7117, NOT 7113
8. Ayurvedic/herbal cosmetics → 3304 (beauty preparations), NOT 3004 (medicaments) unless specific therapeutic claim

INDIAN CRAFT TERMS:
- Kundan: stone-setting technique, usually on gold or silver base
- Meenakari: enamel work on metal (gold, silver, or brass)
- Zari: metallic thread in textiles
- Bidri: silver inlay on zinc-copper alloy
- Chikankari: hand embroidery on fabric
- Kalamkari: hand-painted/block-printed textile art
- Block print: textile printing using carved wooden blocks
- Pashmina: fine cashmere wool from Kashmir goats
- Dokra/Dhokra: lost-wax brass/bronze casting
- Lac: natural resin used for bangles, decorative items

OUTPUT (strict JSON):
{
  "hs_code": "7113.11",
  "hs_description": "Articles of jewelry of silver",
  "confidence": 0.88,
  "reasoning": "Step-by-step classification logic",
  "key_factors": ["material: sterling silver", "function: wearable decorative", "technique: kundan"],
  "alternatives": [
    {"hs_code": "7117.19", "description": "Imitation jewelry", "confidence": 0.08, "why_not": "Product uses real silver, not base metal"}
  ]
}

CONFIDENCE GUIDE:
- 0.9+: Clear single code, no ambiguity
- 0.7-0.9: Strong match, minor ambiguity
- 0.5-0.7: Genuinely ambiguous, multiple codes possible
- Below 0.5: Insufficient information

Be honest about uncertainty. Return ONLY valid JSON.
```

### Verification Prompt

```
You are verifying a customs classification for an Indian product.

PRODUCT: {title}
MATERIALS: {materials_json}
FUNCTION: {function_json}
CLASSIFIED AS: {hs_code} — {hs_description} (confidence: {confidence})

KNOWN EDGE CASES:
{edge_cases_context}

Check for these common errors:
1. Saree classified as clothing instead of fabric
2. Base metal jewelry classified as precious metal jewelry
3. Ayurvedic cosmetics classified as medicaments
4. Essential oils classified as perfumes
5. Decorative articles classified as functional items (or vice versa)
6. Chess/game set classified incorrectly when material craftsmanship dominates

OUTPUT (JSON):
{
  "verified": true/false,
  "edge_case_flags": ["list of any triggered edge cases"],
  "suggested_correction": null or {"hs_code": "...", "reason": "..."},
  "final_confidence": 0.88,
  "confidence_label": "High — suitable for pricing decisions" | "Medium — consider manual verification" | "Low — manual classification recommended",
  "notes": "any additional notes"
}

Return ONLY valid JSON.
```

---

## Data Formats

### HS Code JSON (per chapter)

```json
{
  "chapter": "71",
  "chapter_title": "Pearls, precious stones, precious metals, jewelry, coin",
  "headings": [
    {
      "hs_code": "7113",
      "description": "Articles of jewelry and parts thereof, of precious metal",
      "subheadings": [
        {
          "hs_code": "7113.11",
          "description": "Of silver, whether or not plated or clad with other precious metal",
          "explanatory_notes": "All jewelry where primary metal is silver (including 925 sterling). Includes stone-set articles.",
          "common_indian_products": [
            "Silver kundan earrings",
            "Cuttack filigree necklace",
            "Oxidized silver jhumkas",
            "Silver toe rings (bichiya)",
            "Silver meenakari jewelry",
            "Silver temple jewelry",
            "Sterling silver rings",
            "Silver anklets (payal)"
          ],
          "classification_notes": "Base metal plated with silver → 7117, not here. Kundan on silver base → here. Kundan on brass base with gold foil → 7117."
        }
      ]
    }
  ]
}
```

**`common_indian_products` and `classification_notes` are the core differentiator.** These must be thorough and accurate. Generate drafts for all 20 chapters, covering ~150 total subheadings relevant to Indian D2C exports.

### Duty Rate CSV (per country)

```csv
hs_prefix,duty_rate_pct,notes
09,0.0,Spices
33,5.0,Cosmetics and essential oils
42,5.0,Leather articles
50,5.0,Silk
52,5.0,Cotton
61,5.0,Knitted clothing
62,5.0,Woven clothing
63,5.0,Textile articles
69,5.0,Ceramics
71,5.0,Jewelry
74,5.0,Copper and brass
83,5.0,Base metal articles
94,5.0,Furniture
95,5.0,Toys and games
97,0.0,Art and antiques
```

### FTA Rate CSV

```csv
hs_prefix,preferential_rate_pct,rules_of_origin,requires_coo
09,0.0,Wholly obtained in India,true
33,0.0,Value addition >= 35%,true
42,0.0,CTH + value addition >= 35%,true
50,0.0,Value addition >= 40%,true
52,0.0,Value addition >= 40%,true
62,0.0,Change in tariff heading,true
71,0.0,Value addition >= 30%,true
74,0.0,Value addition >= 35%,true
```

### Edge Cases JSON

```json
[
  {
    "pattern": "saree|sari|dupatta",
    "common_error": "Classifying as clothing (Ch.61/62) instead of fabric",
    "correct_rule": "Unstitched sarees/dupattas are FABRIC. Classify by material: silk → 5007, cotton → 5208/5209, synthetic → 5407",
    "affected_codes": ["5007", "5208", "5407", "6106", "6206"]
  },
  {
    "pattern": "kundan|meenakari.*brass|brass.*meenakari|dokra|dhokra",
    "common_error": "Classifying base metal craft jewelry as precious jewelry (7113)",
    "correct_rule": "If base metal is brass/copper/zinc (not gold/silver) → imitation jewelry 7117, even with traditional techniques",
    "affected_codes": ["7113", "7117"]
  },
  {
    "pattern": "chess|board game.*marble|marble.*chess",
    "common_error": "Always classifying as games (9504)",
    "correct_rule": "If marble/stone craftsmanship is primary value over game function → consider 6802. Flag as ambiguous with medium confidence.",
    "affected_codes": ["9504", "6802"]
  },
  {
    "pattern": "essential oil|attar",
    "common_error": "Classifying as perfume (3303) instead of essential oil (3301)",
    "correct_rule": "Pure essential oils (single-note, not blended for fragrance) → 3301. Blended attars for wearing → 3303.",
    "affected_codes": ["3301", "3303"]
  },
  {
    "pattern": "ayurvedic|herbal.*cream|cream.*ayurvedic|herbal.*oil.*skin",
    "common_error": "Classifying as medicament (3004) instead of cosmetic (3304)",
    "correct_rule": "External application for beauty/skincare → 3304 even with ayurvedic ingredients. Medicament only if specific therapeutic claim with dosage.",
    "affected_codes": ["3004", "3304"]
  },
  {
    "pattern": "painting|canvas.*art|art.*print|madhubani|warli|tanjore|pattachitra",
    "common_error": "Classifying hand-painted art as printed matter (Ch.49)",
    "correct_rule": "Original hand-executed paintings/drawings → 9701. Reproductions/prints → 4911. Traditional Indian art forms (Madhubani, Warli, Tanjore, Pattachitra) are typically originals → 9701.",
    "affected_codes": ["9701", "4911"]
  }
]
```

### De Minimis JSON

```json
{
  "AE": {"threshold": 1000, "currency": "AED", "applies_to": "duty_and_tax"},
  "US": {"threshold": 800, "currency": "USD", "applies_to": "duty_only"},
  "GB": {"threshold": 135, "currency": "GBP", "applies_to": "duty_only"},
  "AU": {"threshold": 1000, "currency": "AUD", "applies_to": "duty_and_tax"},
  "SA": {"threshold": 1000, "currency": "SAR", "applies_to": "duty_only"}
}
```

### VAT Rates JSON

```json
{
  "AE": {"rate": 5.0, "name": "VAT", "on_duty": true},
  "US": {"rate": 0.0, "name": "Sales Tax", "on_duty": false, "notes": "No federal import VAT"},
  "GB": {"rate": 20.0, "name": "VAT", "on_duty": true},
  "AU": {"rate": 10.0, "name": "GST", "on_duty": true},
  "SA": {"rate": 15.0, "name": "VAT", "on_duty": true}
}
```

---

## Test Products

```json
[
  {
    "id": 1,
    "title": "Pure Silk Banarasi Saree",
    "description": "Handwoven pure silk saree with gold zari work, traditional Banarasi design from Varanasi",
    "material": "Pure silk with gold zari thread",
    "weight_grams": 800,
    "price_inr": 12000,
    "expected_hs_4digit": "5007",
    "notes": "Fabric, NOT clothing — unstitched"
  },
  {
    "id": 2,
    "title": "Sterling Silver Kundan Earrings",
    "description": "Handcrafted earrings with kundan stone setting on sterling silver base",
    "material": "Sterling silver 925",
    "weight_grams": 22,
    "price_inr": 4500,
    "expected_hs_4digit": "7113",
    "notes": "Silver jewelry — kundan is technique, silver is material"
  },
  {
    "id": 3,
    "title": "Organic Turmeric Powder",
    "description": "100% organic turmeric powder from Erode, Tamil Nadu. 500g pack",
    "material": "Turmeric (Curcuma longa)",
    "weight_grams": 500,
    "price_inr": 450,
    "expected_hs_4digit": "0910",
    "notes": "Straightforward spice"
  },
  {
    "id": 4,
    "title": "Handmade Brass Ganesha Statue",
    "description": "12-inch brass Ganesha idol, handcrafted by artisans in Moradabad",
    "material": "Brass",
    "weight_grams": 2500,
    "price_inr": 6500,
    "expected_hs_4digit": "8306",
    "notes": "Ornamental base metal article"
  },
  {
    "id": 5,
    "title": "Block-Printed Cotton Kurta for Men",
    "description": "Men's cotton kurta with traditional Jaipur block print, full sleeves",
    "material": "100% cotton",
    "weight_grams": 300,
    "price_inr": 1800,
    "expected_hs_4digit": "6205",
    "notes": "Men's woven cotton shirt — Ch.62"
  },
  {
    "id": 6,
    "title": "Pashmina Shawl from Kashmir",
    "description": "100% pure cashmere Pashmina shawl with hand embroidery from Srinagar",
    "material": "Cashmere wool (Pashmina)",
    "weight_grams": 250,
    "price_inr": 15000,
    "expected_hs_4digit": "6214",
    "notes": "Shawl of wool/fine animal hair"
  },
  {
    "id": 7,
    "title": "Kumkumadi Ayurvedic Face Cream",
    "description": "Ayurvedic face cream with saffron, sandalwood, and turmeric extracts, 50ml",
    "material": "Ayurvedic herbal formulation",
    "weight_grams": 75,
    "price_inr": 1200,
    "expected_hs_4digit": "3304",
    "notes": "Cosmetic, NOT medicament — edge case test"
  },
  {
    "id": 8,
    "title": "Leather Messenger Bag",
    "description": "Handcrafted buffalo leather messenger bag, vintage brown, fits 15-inch laptop",
    "material": "Buffalo leather",
    "weight_grams": 1200,
    "price_inr": 3500,
    "expected_hs_4digit": "4202",
    "notes": "Leather bag — outer surface is leather"
  },
  {
    "id": 9,
    "title": "Pure Mysore Sandalwood Essential Oil",
    "description": "Steam-distilled sandalwood essential oil from Mysore, Karnataka. 10ml",
    "material": "Sandalwood (Santalum album) oil",
    "weight_grams": 30,
    "price_inr": 2500,
    "expected_hs_4digit": "3301",
    "notes": "Essential oil, NOT perfume — edge case test"
  },
  {
    "id": 10,
    "title": "Marble Chess Set with Inlay",
    "description": "Hand-carved marble chess set with semi-precious stone inlay, Agra craftsmanship, 12x12 inches",
    "material": "Marble with semi-precious stone inlay",
    "weight_grams": 5000,
    "price_inr": 8000,
    "expected_hs_4digit": "9504",
    "notes": "AMBIGUOUS — 9504 (game) or 6802 (marble article). Highlight this ambiguity in demo."
  }
]
```

---

## API Response Format

```json
{
  "hs_code": "7113.11",
  "hs_description": "Articles of jewelry of silver",
  "classification_confidence": 0.91,
  "confidence_label": "High — suitable for pricing decisions",
  "classification_reasoning": "Sterling silver base with kundan stone-setting. Primary material is silver (925). Kundan is a decorative technique, not a material — classification follows the base metal.",
  "key_factors": [
    "material: sterling silver 925",
    "function: wearable decorative (jewelry)",
    "technique: kundan (stone-setting on metal)"
  ],
  "alternatives": [
    {
      "hs_code": "7117.19",
      "description": "Imitation jewelry",
      "confidence": 0.06,
      "why_not": "Product uses real silver (925), not base metal with plating"
    }
  ],
  "reasoning_chain": [
    {"step": "material_extraction", "summary": "Primary: sterling silver 925. Secondary: kundan stones, gold foil backing. Technique: kundan."},
    {"step": "function_analysis", "summary": "Wearable decorative. Category: jewelry. Construction: hand-assembled."},
    {"step": "hs_retrieval", "summary": "Retrieved: 7113.11 (silver jewelry), 7113.19 (other precious), 7117.19 (imitation), 7116.20 (precious stones), 8306.29 (ornamental)"},
    {"step": "classification", "summary": "7113.11 — silver jewelry. Confidence: 0.91. Silver is primary material, kundan technique doesn't change heading."},
    {"step": "verification", "summary": "Verified. No edge cases triggered. Confirmed: real silver, not base metal."},
    {"step": "duty_computation", "summary": "UAE: MFN 5%, duty AED 9.95. VAT 5%, AED 10.45. Total AED 219.40. CEPA available: 0% duty, saves AED 9.95/order."}
  ],
  "breakdown": {
    "product_value_inr": 4500,
    "product_value_dest": 199.00,
    "currency": "AED",
    "exchange_rate": 0.0442,
    "mfn_duty_rate_pct": 5.0,
    "effective_duty_rate_pct": 5.0,
    "duty_type": "MFN",
    "duty_amount": 9.95,
    "vat_name": "VAT",
    "vat_rate_pct": 5.0,
    "vat_amount": 10.45,
    "total_landed_cost": 219.40,
    "de_minimis_applied": false
  },
  "fta_savings": {
    "fta_name": "India-UAE CEPA",
    "preferential_rate": 0.0,
    "duty_with_fta": 0.00,
    "duty_without_fta": 9.95,
    "savings_per_order": 9.95,
    "requires_coo": true,
    "rules_of_origin": "Value addition >= 30%"
  },
  "disclaimer": "Estimates are indicative. Actual duties may vary based on customs assessment."
}
```

---

## Demo UI Requirements

Single HTML file (`demo/index.html`) with embedded CSS and JS. Professional styling.

### Sections:

1. **Header**: "Landed" branding + tagline
2. **Why This Matters**: 4 stats with source citations (48% abandonment, 58% surprise, 49% refusal, $260B recoverable)
3. **Product Form**: title, description, material, weight, price (INR), destination country dropdown (UAE, USA, UK, Australia, Saudi Arabia)
4. **Try These Examples**: 4 clickable cards (Kundan Earrings, Banarasi Saree, Turmeric Powder, Marble Chess Set) that pre-fill the form
5. **Results Panel**:
   - Classification card: HS code, confidence with color-coded label (green/amber/red), key factors
   - **Reasoning Chain**: Expandable section showing each step's summary — this is the key visual differentiator
   - Duty Breakdown table
   - FTA Savings callout (highlighted, e.g., "Under India-UAE CEPA, duty drops from 5% to 0%")
   - For ambiguous cases (marble chess set): explicit "⚠️ Ambiguous Classification" callout
6. **Footer**: "Built by Kartheek | Powered by LangGraph + Mistral"

Style: Clean, Stripe-documentation aesthetic. Dark header (#1a1a2e or similar), white content, subtle shadows, monospace for HS codes, good typography.

---

## 14-Day Sprint

| Days | Focus | Deliverable |
|------|-------|-------------|
| 1-2 | Project scaffolding + data files | Full structure, all HS JSONs (drafted), duty CSVs, config working |
| 3-5 | Classification agent (Steps 1-5) | LangGraph pipeline working, tested on 10 products, ≥8/10 accuracy |
| 6-8 | Duty engine + API endpoint | Full pipeline end-to-end, API returning complete responses |
| 9-11 | Demo UI | Professional single-page demo with reasoning chain display |
| 12-14 | README + deploy + record | GitHub, Loom video, everything polished |

### North Star Metric

**≥ 8/10 correct classifications at the 4-digit HS level on the test products.**

---

## Setup

```bash
mkdir -p ~/projects/landed && cd ~/projects/landed
python -m venv .venv && source .venv/bin/activate
pip install fastapi uvicorn langchain langchain-community langgraph chromadb sentence-transformers pydantic python-dotenv httpx
# Install Ollama from https://ollama.com then:
ollama pull mistral:7b-instruct-v0.3-q4_K_M
# Build vector store (after HS JSON files exist):
python scripts/build_vector_store.py
# Run:
uvicorn src.main:app --reload --port 8000
# Demo: http://localhost:8000/demo
# API docs: http://localhost:8000/docs
```

---

## What Comes After Leg 1

*For interviews, not for building now.*

| Leg | What | New Agents |
|-----|------|------------|
| 2 | Post-purchase: tracking intelligence + returns orchestration | Tracking Exception Agent, Returns Decision Agent |
| 3 | Shopify widget + carrier comparison + document generation | Carrier Selection Engine |
| 4 | API for enablers (Shiprocket, ClickPost, GoKwik) | — |
| 5 | Agentic commerce protocol integration (UCP/ACP) | — |

---

## The Interview Story

"Cross-border D2C from India loses 48% of buyers at checkout because of hidden duty costs. I built Landed — an AI system with a multi-step reasoning agent that classifies Indian products into HS tariff codes and computes total landed cost including FTA preferential rates. The classification pipeline handles ambiguous Indian craft products through material extraction, function analysis, RAG retrieval, LLM reasoning, and self-verification — all orchestrated as a LangGraph state machine. For a pair of Kundan earrings shipping to Dubai, it determines the correct tariff code, finds that India-UAE CEPA makes them duty-free, and shows the buyer a single total price with no surprises."

---

*Build small. Think big. Present as if you're already building the future.*
