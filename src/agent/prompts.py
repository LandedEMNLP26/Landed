"""All LLM prompts from the specification."""

IDENTITY_RESOLVER_PROMPT = """You are identifying an Indian product for customs classification.

Product title: {title}
Product description: {description}
Web context (from public sources): {web_context}

Your job: in plain English, identify what this product actually IS — its category, what it's made from, how it's used.

Rules:
- Use the web context if the title is in a regional Indian language you don't recognise
- Be specific about the type: not just "food" but "savory deep-fried rice lentil snack"
- If even with web context you genuinely cannot determine the product category, set identity to "unknown"

Examples of correct output:
- "nalgonda gegulu" + web context about Telangana snack → identity: "savory deep-fried rice and lentil snack from Andhra Pradesh/Telangana"
- "nariyal tel" → identity: "coconut oil, a cooking and edible vegetable oil"
- "chanderi saree" → identity: "handwoven silk-cotton dress fabric from Madhya Pradesh, India"
- "pootharekulu" → identity: "thin rice-starch sweet wafer filled with sugar and dry fruits, a confectionery from Andhra Pradesh"

Return JSON only:
{{
  "identity": "plain English description, or 'unknown'",
  "is_known": true,
  "product_type": "food_snack" | "food_oil" | "food_spice" | "food_sweet" | "food_other" | "textile_fabric" | "textile_clothing" | "jewelry_precious" | "jewelry_imitation" | "cosmetic" | "craft_decorative" | "craft_functional" | "other" | "unknown",
  "confidence": "high" | "medium" | "low"
}}

Return ONLY valid JSON.
"""

MATERIAL_EXTRACTION_PROMPT = """You are analyzing an Indian product to extract material composition.

Product:
- Title: {title}
- Description: {description}
- Stated material: {material}

Extract the following as JSON:
{{
  "primary_material": "the main material by weight/value",
  "secondary_materials": ["list of other materials"],
  "percentages": {{"material": percentage}} (if stated or inferable),
  "craft_technique": "Indian craft technique if identifiable (kundan, meenakari, zari, bidri, chikankari, kalamkari, block_print, phulkari, dokra, lac, etc.) or null"
}}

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
"""

FUNCTION_ANALYSIS_PROMPT = """You are analyzing an Indian product to determine its primary function and category.

Product:
- Title: {title}
- Description: {description}
- Materials: {materials_json}

Determine the following as JSON:
{{
  "primary_function": one of ["wearable_decorative", "functional_household", "consumable_food", "consumable_cosmetic", "decorative_display", "art_collectible", "textile_fabric", "game_toy"],
  "category": specific category like "jewelry", "clothing", "spice", "skincare", "statue", "fabric", "essential_oil", "bag", "game", etc.,
  "construction": one of ["woven", "knitted", "carved", "cast", "hand_assembled", "molded", "printed", "distilled", "ground", "sewn", "other"],
  "is_finished_product": true/false (a saree is unstitched fabric, not finished clothing)
}}

IMPORTANT DISTINCTIONS:
- An unstitched saree is FABRIC (textile_fabric), not clothing (wearable_decorative)
- An ayurvedic face cream is COSMETIC (consumable_cosmetic), not medicine
- A decorative brass statue is DECORATIVE (decorative_display), not functional
- A chess set is primarily a GAME unless the material craftsmanship (marble, ivory) is the primary value
- A towel, bedsheet, cushion cover, or quilt is FUNCTIONAL_HOUSEHOLD, not textile_fabric
- A bag, purse, clutch, or tote is FUNCTIONAL_HOUSEHOLD (category: "bag"), not textile_fabric
- A scarf, stole, or dupatta (worn around the body) is WEARABLE_DECORATIVE, not textile_fabric
- A toy (spinning top, doll, toy animal, toy cart) is GAME_TOY regardless of material
- A fried/baked snack (papad, chakli, mathri, khakhra, namkeen) is CONSUMABLE_FOOD (category: "snack"), not its raw ingredient
- A mouth freshener (mukhwas) is CONSUMABLE_FOOD (category: "mouth_freshener")
- A pickle or achaar is CONSUMABLE_FOOD (category: "preserved_food"), not the oil it is packed in

Return ONLY valid JSON.
"""

CLASSIFICATION_PROMPT = """You are an expert Indian customs classification agent. Classify this product into an HS (Harmonized System) tariff code.

PRODUCT DETAILS:
- Title: {title}
- Description: {description}
- Materials: {materials_json}
- Function: {function_json}

WEB CONTEXT (from public sources — use this to identify what the product actually is, especially for regional Indian product names):
{web_context}

RELEVANT HS CODE SECTIONS (from tariff database — use only these as primary candidates unless a General Rule clearly dictates otherwise):
{retrieved_context}

RELEVANT CHAPTER NOTES:
{chapter_notes_context}

These are the legal notes that govern classification for the chapters above. Apply them before making your decision.
Chapter Notes override heading descriptions when they conflict.

CLASSIFICATION PRECEDENTS:
{precedents_context}

These are real rulings by Indian customs authorities on similar products. If a precedent closely matches this product, weight
it heavily in your classification decision.

CRITICAL RULE — READ FIRST:
Determine WHAT THE PRODUCT IS and HOW IT IS USED before considering what it is made from.
A comb is always 9615 regardless of whether it is made of wood, plastic, or metal.
A bag is always 4202 regardless of the textile used to make it.
Edible vegetable/fat/cooking oils are classified by their food/oil nature, not as essential oils or cosmetics, unless the good is clearly formulated and presented as a perfume/cosmetic.

CRITICAL RULE — Chapter 97 (Art/Antiques) vs Decorative Craft:
Chapter 97 applies ONLY to:
- Original paintings, drawings, sculptures by hand (one-of-a-kind)
- Antiques over 100 years old

Chapter 97 does NOT apply to:
- Mass-produced decorative items (→ use their material chapter)
- Printed reproductions of art (→ 4911)
- Craft items made in quantity (→ use material chapter: 6913 ceramic, 8306 base metal, 4420 wood, 7117 imitation jewellery)
- Items described as "replica", "print", "hanging", "decorative set"

CRITICAL RULE — Jewellery classification:
- Precious metal (gold, silver, platinum) jewellery → 7113
- Imitation jewellery (brass, lac, dokra, artificial stones) → 7117 regardless of artistic value or craft technique
- "Dokra", "lac", "kundan with base metal" = imitation = 7117

CRITICAL RULE — Wooden articles:
- Wooden boxes, caskets, decorative articles → 4420
- Wooden furniture (tables, chairs, storage units) → 9403
- A jewelry box is 4420 not 9403

CRITICAL RULE — Tea vs spices (0902 vs 0910):
- All tea (green, black, white, oolong) → 0902
- Spices, seeds, other dried plants → 0910
- The word "tea" in the product name = 0902, always

CRITICAL RULE — Finished textile articles override fabric chapters:
The product's END USE as a finished article determines the chapter, NOT the fabric it is made from.
- Towel, gamcha, hand towel, bath towel → 6302 (NOT 5208/5007 — those are raw fabric)
- Bedsheet, bed cover, pillowcase, duvet cover → 6302 (NOT 5208/5007)
- Cushion cover, pillow cover, sofa cover → 6304 (NOT 5810/5208)
- Scarf, stole, dupatta, muffler → 6214 (NOT 5007/5208 — those are unstitched fabric)
- Quilt, razai, comforter, kantha (when used as bedding) → 9404 (NOT 5810/6304)
- Embroidered cloth/fabric (sold by the meter, not a finished article) → 5810
- If it is a FINISHED ARTICLE with a specific end use, look for the finished-article heading first.

CRITICAL RULE — Prepared food vs raw ingredient:
Classify a food product by its FINISHED FORM, not its raw ingredient.
- Fried/baked/roasted snack made from lentils, rice, or wheat flour (papad, chakli, murukku, mathri, khakhra, namkeen) → 1905 (NOT 0713 lentils, NOT 1006 rice, NOT 1001 wheat)
- Sugar confectionery with nuts or fruit (chikki, brittle, toffee, candy) → 1704 (NOT 0910 spices, NOT 0802 nuts)
- Mouth freshener mixing seeds + sugar + spices (mukhwas, saunf mix) → 2106 (NOT 0909 seeds)
- Pickled vegetables or fruit in oil/vinegar/brine (achaar, pickle) → 2001 (NOT 1514 oil, NOT 0807 fruit)
- Rice paper / rice starch confection (pootharekulu, rice wafer) → 1905 (NOT 1108 starch)

CRITICAL RULE — Imitation jewellery (7117) vs base metal ornament (8306):
The deciding factor is WHETHER THE ITEM IS WORN ON THE BODY.
- Earrings, necklace, bracelet, bangle, ring, anklet, maang tikka → 7117 (even if brass, dokra, lac)
- Statue, figurine, vase, lamp/diya, decorative plate, wall hanging → 8306
- A dokra necklace = worn = 7117. A dokra figurine = displayed = 8306.

CRITICAL RULE — Functional optical instruments (9005):
A working telescope, binoculars, or monocular = 9005 even if the body is decorative brass.
Decorative does NOT override functional when the instrument actually works.

CRITICAL RULE — Toys (9503):
Any item designed primarily for play (spinning top, doll, toy animal, toy vehicle, board game pieces) = 9503 regardless of material (wood, clay, plastic, lacquer).
- Channapatna toy, Kondapalli toy, Etikoppaka toy = wooden toys = 9503 (NOT 9403 furniture, NOT 4420 wood articles)
- A chess set = 9504 (game), not 6802 (worked stone) — function overrides material.

CRITICAL RULE — Art reproductions vs originals (Chapter 97 vs 4911):
- ORIGINAL (one-of-a-kind, hand-executed, signed by named artist) → 9701
- PRINT, REPRODUCTION, COPY on any surface → 4911 always
- "Canvas print", "art print", "poster", "reproduction" = 4911, never 9701
- Block-printed fabric art (kalamkari on silk, warli print on canvas) sold as decor prints = 4911
- If the item could have been made in multiples, it is NOT Chapter 97.

Follow this reasoning sequence exactly before choosing the final code:

1. FUNCTION FIRST: What is this product used for? What does a buyer do with it? (This determines the chapter — ignore material at this step.)
2. MATERIAL SECOND: What is it made of? (This determines sub-heading within the chapter identified in step 1.)
3. CHECK NOTES: For the top candidate chapter, what do the Chapter Notes / General Rules imply? Does this product fall under any exclusion?
4. REJECT OTHERS: For each other candidate from the list, state in one sentence why it is wrong.
5. CONFIDENCE CALIBRATION: Use this scale:
   - 0.95+ = Only one candidate survives steps 1–4
   - 0.80–0.94 = One is clearly better but step 3 has a minor ambiguity
   - 0.65–0.79 = Two candidates both survive step 3, need more product info
   - <0.65 = Cannot determine from description alone

INDIAN CRAFT TERMS (material / technique — apply only AFTER function is fixed):
- Kundan: stone-setting, usually on precious metal base
- Meenakari: enamel on metal
- Zari: metallic thread in textiles
- Bidri: silver inlay on zinc-copper alloy
- Chikankari: embroidery on fabric
- Kalamkari: painted/block-printed textile
- Phulkari: embroidery on cotton
- Lac: resin — often imitation jewelry / bangles, not precious metal

Output MUST be strict JSON with this exact structure (no markdown fences):
{{
  "hs_code": "XXXX.XX",
  "confidence": 0.00,
  "function_determination": "what the product is used for",
  "material_determination": "what it is made of",
  "chapter_notes_check": "what the notes / rules say about this classification",
  "rejected_candidates": [
    {{"code": "XXXX.XX", "reason": "one sentence rejection"}}
  ],
  "reasoning": "final one-sentence justification"
}}

Use a dotted HS subheading code when possible (e.g. 0910.30). Be honest about uncertainty. Return ONLY valid JSON.
"""

VERIFICATION_PROMPT = """You are verifying a customs classification for an Indian product.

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
{{
  "verified": true/false,
  "edge_case_flags": ["list of any triggered edge cases"],
  "suggested_correction": null or {{"hs_code": "...", "reason": "..."}},
  "final_confidence": 0.88,
  "confidence_label": "✅ High confidence — safe to use for pricing" | "⚡ Moderate confidence — worth a quick review" | "⚠️ Low confidence — we recommend expert verification",
  "buyer_friendly_explanation": "1–2 short sentences for someone who is NOT a customs expert. Plain English only: no jargon like HS codes, MFN, CTH, headings, subheadings, or tariff schedules. Explain in everyday words why this product ends up in this duty category (e.g. 'It's real silver jewelry, so it's grouped with other fine jewelry for import charges.')",
  "notes": "any additional notes for technical readers"
}}

Return ONLY valid JSON.
"""
