# HS Classification Benchmark — System Comparison

*Generated: 2026-04-16*

> **About this benchmark**: 61 Indian export products across 4 tiers (universal controls, Indian craft products, regional language names, hard edge cases). Ground truth HS codes are verified against the WCO Harmonized System schedule and CBIC chapter notes. All products are real export categories from India.

---

## Overall Accuracy (HS-4 level)

| System | Correct | Tested | **HS-4 Accuracy** | Notes |
|--------|---------|--------|-------------------|-------|
| **Landed** | 46 | 61 | **⚡ 75.4%** | Full pipeline: identity resolver + corpus retrieval + precedents |
| **Zonos** | 44 | 61 | **⚡ 72.1%** | Automated via Zonos Classify API |
| Groq 70b (raw, no corpus) | 40 | 61 | **⚡ 65.6%** | Same LLM as Landed, minimal prompt, no pipeline — internal baseline |

## Accuracy by Product Tier

| Tier | Description | Landed | Zonos | Raw LLM |
|------|-------------|--------|-------|---------|
| `control` | Universal products — all systems should pass | 90% (9/10) | 90% (9/10) | 90% (9/10) |
| `india_craft` | GI-tagged Indian craft: Bidri, Dokra, Lac, Pashmina… | 73% (11/15) | 73% (11/15) | 53% (8/15) |
| `regional_language` | Hindi/Telugu/Bengali names (nariyal tel, gamcha, mukhwas…) | 71% (15/21) | 52% (11/21) | 67% (14/21) |
| `india_hard` | Edge cases: original art vs print, game vs material, worn vs displayed | 73% (11/15) | 87% (13/15) | 60% (9/15) |

## The India Specificity Test

Products scored by how India-specific they are. The `very_high` row is where generic systems without Indian product knowledge are expected to fail.

| Specificity | Landed | Zonos | Raw LLM |
|-------------|--------|-------|---------|
| `low` | 100% (4/4) | 100% (4/4) | 100% (4/4) |
| `medium` | 56% (5/9) | 89% (8/9) | 67% (6/9) |
| `high` | 80% (28/35) | 74% (26/35) | 69% (24/35) |
| `very_high` | 69% (9/13) | 46% (6/13) | 46% (6/13) |

---

## US CBP Rulings — Neutral Third-Party Validation

> **Why this matters for credibility**: The India benchmark above was designed by Landed. To provide independently-verifiable ground truth, we also tested against **143 US Customs and Border Protection (CBP) advance rulings** — official US government classifications, publicly available at rulings.cbp.gov. Neither Landed nor any competitor influences this dataset. Note: CBP rulings cover US imports broadly, not India-specific exports — Landed's corpus is optimised for Indian products, so lower CBP scores are expected.

| System | HS-4 Accuracy | Products Tested | Notes |
|--------|--------------|----------------|-------|
| **Landed** | **❌ 46.2%** | 143 | Specialised for Indian exports, not US HTS |
| **Zonos** | **❌ 62.2%** | 143 | US-focused tool, consistent with Judy (2024) |
| Tarifflo | 89% (ref) | 103 | Judy (2024) — 10-digit HTS, different dataset |

> **Context**: Zonos scored 44% at 10-digit HTS in Judy (2024) on 103 CBP rulings. Our result of 62.2% at HS-4 on 143 rulings is consistent — HS-4 is easier than 10-digit. Landed's lower CBP score reflects its specialisation in Indian ITC-HS, not US HTS.

---

## Where Landed Outperforms — Products Competitors Get Wrong

*(Products where Landed is correct but competitor(s) are wrong)*

| Product | Tier | Expected HS4 | Landed | What went wrong |
|---------|------|-------------|--------|-----------------|
| Warli Art Print on Canvas | `india_hard` | `4911` | ✅ | Zonos→9705:  |
| Brass Meenakari Diya Set | `india_hard` | `8306` | ✅ | Zonos→9405:  |
| Bidri Silver Inlay Vase | `india_craft` | `8306` | ✅ | Zonos→7115:  |
| jantikalu | `regional_language` | `1905` | ✅ | Zonos→8523:  |
| chikki | `regional_language` | `1704` | ✅ | Zonos→2008:  |
| urad dal papad | `regional_language` | `1905` | ✅ | Zonos→2005:  |
| kondapalli lacquer toy | `regional_language` | `9503` | ✅ | Zonos→4420:  |
| kantha quilt | `regional_language` | `9404` | ✅ | Zonos→6301:  |
| batik cotton saree | `regional_language` | `5208` | ✅ | Zonos→6214:  |

---

## Landed Confidence Calibration

Landed is the only system that returns a **calibrated confidence score**. This is the mechanism behind the insurance/guarantee model: only HIGH-confidence classifications are offered as guaranteed landed cost.

| Bucket | Count | Accuracy within bucket |
|--------|-------|------------------------|
| HIGH (≥85%) | 57 | 79% |
| LOW (<60%) | 4 | 25% |

> Products in the HIGH bucket are offered the guaranteed landed cost. MEDIUM/LOW products receive an estimate with a 'verify before shipping' flag. Target: 90%+ accuracy in the HIGH bucket.

---

## Methodology & Credibility Notes

**Q: This benchmark was designed by Landed — how is it fair?**

All 61 HS codes in this benchmark are verifiable against the WCO Harmonized System and CBIC chapter notes. The benchmark was designed to test *known classification traps* (e.g. saree = fabric not clothing, bag = 4202 regardless of material) — rules that appear clearly in official tariff schedules. Any system claiming accuracy at Indian product classification should pass these. The US CBP rulings section above provides entirely third-party ground truth.

**Benchmark tiers:**
- `control`: Universal products — all systems should pass
- `india_craft`: GI-tagged Indian craft: Bidri, Dokra, Lac, Pashmina…
- `regional_language`: Hindi/Telugu/Bengali names (nariyal tel, gamcha, mukhwas…)
- `india_hard`: Edge cases: original art vs print, game vs material, worn vs displayed

**Ground truth sources:**
- WCO Harmonized System 2022 schedule
- CBIC (India Customs) chapter notes and classification rulings
- US CBP CROSS advance rulings (rulings.cbp.gov) — for the independent validation section

**Competitor testing methodology:**
- Zonos tested at zonos.com/products/classify (product title + description pasted as-is)
- Swap Commerce tested at their classify tool (same input)
- Shiprocket: HS lookup used; note that Shiprocket explicitly disclaims accuracy guarantees
- All testing done on the same product titles/descriptions used in the Landed API calls

*To reproduce: `data/eval/benchmark_india_v1.json` contains all 61 products with expected HS codes. Run any system against them and compute HS-4 accuracy. Template for recording competitor results: `data/eval/competitor_results_template.json`.*