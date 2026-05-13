# Landed — Project Plan
## From 72% Synthetic to 90%+ Real-World Accuracy
*Version 1.0 — March 28, 2026*
*In sync with: landed_master_v4.md, landed_build_journal_v2.md, NEXT_BUILD.md*

---

## THE NORTH STAR

> **90%+ classification accuracy on real informal Indian seller input,
> with a system that improves automatically with every user query.**

This is not a vanity metric. At 90% on real data:
- Sellers can trust DDP pricing at checkout
- CHAs can use Landed as a classification co-pilot
- The system is commercially defensible
- We can say "advisory" confidently, not apologetically

At current 72% on synthetic data (likely 55-60% on real):
- The product is not ready for real users
- Every wrong classification is a wrong duty charge
- We must not ship until real-data accuracy is validated

---

## WHERE WE ARE (March 28, 2026)

### What Is Built and Working
```
✅ FastAPI app with health, landed-cost, demo, eval routes
✅ LangGraph 6-node pipeline:
   extract_materials → analyze_function → retrieve_hs_codes →
   retrieve_precedents → classify_product → verify_classification →
   compute_duty
✅ ChromaDB with 11,476 HS code documents (full USITC corpus)
✅ BGE-small-en-v1.5 embeddings
✅ Cross-encoder reranker (ms-marco-MiniLM-L-6-v2)
✅ Chapter Notes embedded in retrieval corpus
✅ 220 synthetic CBIC rulings (placeholder — real ones needed)
✅ Duty calculator: 5 countries (US, UAE, UK, AU, SA)
✅ FTA lookup: India-UAE CEPA + India-AU ECTA
✅ Groq Llama-3.1-8b (paid tier) as primary LLM
✅ Claude Haiku as fallback on retry path
✅ SQLite query log + correction endpoint
✅ Eval pipeline: 50-product synthetic fixture
✅ GitHub repo: github.com/freezeindigo/Landed
```

### What Is Not Built Yet
```
❌ Real CBIC Advance Rulings (220 are synthetic placeholders)
❌ D2C brand language scraper
❌ Chapter routing layer
❌ Auth (Clerk.dev)
❌ Payments (Stripe)
❌ Redis per-user quota metering
❌ Shopify integration
❌ Real-world eval dataset
❌ Fine-tuned model
```

### Current Accuracy
- Synthetic eval (50 products, clean descriptions): **72%**
- Real-world eval (CBIC rulings): **Not yet measured**
- Honest estimate on real informal input: **~55-60%**

---

## THE ACCURACY IMPROVEMENT ROADMAP

```
NOW:   72% synthetic
       ↓ Phase 1: Real ground truth
~60%   Real CBIC eval baseline (honest, harder than synthetic)
       ↓ Phase 2: Language intelligence
~75%   Real eval + D2C language layer + chapter routing
       ↓ Phase 3: Model intelligence
~85%   Real eval + Claude Sonnet + real CBIC precedents
       ← BETA USER THRESHOLD
       ↓ Phase 4: Flywheel
90%+   Fine-tuned model on real Indian trade corrections
       ← PRODUCTION THRESHOLD
```

---

## PHASE 1 — REAL GROUND TRUTH
*Goal: Stop measuring ourselves against synthetic data*
*Timeline: Week 1-2*
*Success metric: 200 real CBIC rulings, 40 locked test set*

### Why This Phase First

Everything we've built so far has been measured against 50
synthetic products with clean descriptions. This is not the
real problem. The real problem is classifying "nariyal tel
cold pressed organic 500ml" — informal, abbreviated, SEO-written
Indian seller language.

Before improving the system further, we need to know where
we actually stand on real data. The CBIC Advance Ruling database
is the best available ground truth — real product descriptions
submitted by Indian exporters, with official HS code rulings
by customs authorities.

### Tasks

**Task 1.1 — CBIC Advance Rulings Scraper**
File: scripts/scrape_cbic_rulings.py
Source: cbic-gst.gov.in advance ruling database
Target: 200+ rulings for Indian export products
Focus categories:
- Textiles and garments (Chapters 50-63)
- Jewellery and handicrafts (Chapters 69-71, 83)
- Food and spices (Chapters 09, 15, 20-21)
- Leather and wood (Chapters 42, 44)
- Ayurveda and cosmetics (Chapter 33)

Each ruling stored as:
```json
{
  "ruling_id": "AAR/GST/...",
  "product_description": "applicant's original text",
  "hs_code_ruled": "6206",
  "ruling_reasoning": "The product is classified...",
  "applicant_category": "exporter",
  "ruling_date": "2023-01-15"
}
```

**Task 1.2 — Build locked test set**
Take 200 rulings.
Randomly select 40 → locked_test_set.json
NEVER use these 40 for:
- Prompt changes
- Corpus additions
- Model selection
- Any tuning decision
Use remaining 160 → development_set.json

**Task 1.3 — Run accuracy on real data**
Run eval_accuracy.py against development set (160 rulings)
Run eval_accuracy.py against locked test set (40 rulings)
Document both numbers.
The locked test set number is the only one we report externally.

**Task 1.4 — Analyse real failure patterns**
Categorise failures:
- Is the correct HS code in the retrieval window? (corpus gap)
- Is it in the window but wrong one selected? (reasoning failure)
- Is the product description too informal to parse? (language gap)
Each category has a different fix.

### Success Criteria for Phase 1
- 200+ real CBIC rulings collected
- 40-ruling locked test set established
- Baseline accuracy on real data measured
- Failure patterns categorised
- No prompt changes made based on synthetic failures

---

## PHASE 2 — LANGUAGE INTELLIGENCE
*Goal: Understand informal Indian seller language*
*Timeline: Week 3-4*
*Success metric: 75-80% on real CBIC eval*

### Why This Phase

The system currently sees "cotton kurti festive mirror work XL"
and struggles. The extract_materials and analyze_function nodes
need to understand Indian trade vocabulary — not just English.

"Kurti" is not in any Western training dataset as a garment
category. "Dupatta" is not in Zonos's classification model.
"Diya" as a lamp category. "Thali" as a plate. "Jhumka" as
an earring type. This is the vocabulary gap that causes
real-world failure on Indian products.

### Tasks

**Task 2.1 — D2C Brand Scraper**
File: scripts/scrape_d2c_brands.py
Target brands:
- kalkifashion.com (ethnic wear)
- jaypore.com (handloom, craft)
- fabindia.com (textiles, home)
- tribeamrapali.com (jewellery)
- kamaayurveda.com (Ayurveda)
- hidesign.com (leather)

Per product, collect:
- Title (as written for customers/SEO)
- Full description
- Material mentions
- Category/subcategory tags
- Price range
- Image URLs

Target: 500+ products per brand, 3,000+ total
Output: data/d2c_products/ (one JSON per brand)

**Task 2.2 — Indian Trade Language Dictionary**
File: data/indian_trade_language.json
Built from D2C scrape data.

Structure:
```json
{
  "kurti": {
    "formal_term": "women's garment",
    "product_type": "clothing",
    "hs_chapters": ["61", "62"],
    "distinguishing_note": "woven=62, knitted=61"
  },
  "dupatta": {
    "formal_term": "scarf or stole",
    "product_type": "clothing accessory",
    "hs_chapters": ["62", "63"]
  },
  "diya": {
    "formal_term": "oil lamp",
    "product_type": "decorative/functional",
    "hs_chapters": ["94", "83"]
  }
}
```

Target: 200+ Indian trade terms mapped to formal taxonomy

**Task 2.3 — Chapter Routing Layer**
File: src/agent/nodes.py (new node: predict_chapter)
Position in graph: after analyze_function, before retrieve_hs_codes

Logic:
1. Use enriched description + trade language dictionary
2. Predict top-3 most likely HS chapters
3. Restrict ChromaDB search to those chapters only
4. Much more precise retrieval than full 11,476 doc search

Expected accuracy lift: +4-6% from more precise retrieval

**Task 2.4 — Update few-shot examples in prompts**
Add 10-15 real Indian product examples to classify_product prompt
Using actual D2C brand product descriptions as examples
Shows the model what "kurti", "dupatta", "dokra" look like
in formal classification context

**Task 2.5 — Re-run real eval**
Run against 160-ruling development set
Run against 40-ruling locked test set
Target: 75-80% on locked test set

### Success Criteria for Phase 2
- 3,000+ D2C product listings collected
- 200+ Indian trade terms mapped
- Chapter routing layer implemented
- 75%+ accuracy on locked CBIC test set
- No synthetic eval tuning

---

## PHASE 3 — MODEL INTELLIGENCE
*Goal: Better reasoning on genuinely hard cases*
*Timeline: Week 5-8*
*Success metric: 85%+ on real CBIC eval = beta user threshold*

### Why This Phase

Even with the best corpus and language layer, some products
are genuinely ambiguous. Bidri vase (base metal or jewellery?),
Phulkari dupatta (embroidered textile piece or garment?),
Brass telescope replica (optical instrument or brass article?).

These require legal reasoning — applying the General Rules
of Interpretation in sequence, weighing Chapter Notes against
heading descriptions, considering the product's primary function.

Llama-3.1-8b struggles with this. Claude Sonnet doesn't.

### Tasks

**Task 3.1 — Claude Sonnet for classification**
Single change: src/utils/llm.py
get_llm("standard") → Claude Sonnet (claude-sonnet-4-6)
Keep Groq as fallback for cost control

Run real eval before and after.
Document exact accuracy delta.
If delta < 3%: the model is not the bottleneck, corpus is.
If delta > 8%: model upgrade justified, update cost model.

Cost impact: ~$3/Pro user/month at 200 queries.
At ₹999 Pro revenue this is acceptable.

**Task 3.2 — Real CBIC rulings into ChromaDB**
Replace 220 synthetic rulings with real ones from Task 1.1
Rebuild cbic_rulings ChromaDB collection
Expected lift: +3-5% on genuinely ambiguous Indian products

**Task 3.3 — Verify node replacement**
Current verify_classification has same model checking itself.
Adds latency, minimal accuracy value.
Replace with: rule-based contradiction detection
- Check HS code format validity
- Check chapter consistency with product type
- Flag known misclassification patterns from Phase 1 analysis
Remove LLM from verify path entirely.

**Task 3.4 — Confidence calibration**
Current: 0.95 on almost everything.
Target: confidence actually predicts accuracy.
0.9+ band should be correct 90%+ of the time.
0.7-0.9 band should be correct 75%+ of the time.
Implement calibration check in eval pipeline.
Add temperature parameter tuning to classification prompt.

**Task 3.5 — Target: 85% on locked test set**
Run locked test set eval.
85%+ = beta user threshold reached.
Below 85% = identify remaining failure patterns, fix specifically.

### Success Criteria for Phase 3
- Claude Sonnet integrated with measured accuracy delta
- Real CBIC rulings in ChromaDB
- Verify node replaced with rule-based checks
- Confidence calibration within acceptable range
- 85%+ on locked 40-ruling test set
- Ready for beta users with "advisory" positioning

---

## PHASE 4 — THE FLYWHEEL
*Goal: System that gets better with every user query*
*Timeline: Month 3+*
*Success metric: 90%+ sustained, improving over time*

### Why This Phase Is The Moat

Every other improvement in Phases 1-3 can be replicated
by a well-funded competitor. The flywheel cannot.

The query_log table captures: every product description
a real Indian seller typed, the HS code returned, and
whether the seller corrected it. After 2,000+ corrections,
this is a labelled dataset of informal Indian trade language
→ verified ITC-HS codes that does not exist anywhere else.

Zonos has more data globally. They do not have this data.
They cannot get this data without Indian users.
We get this data as a byproduct of running the product.

### Tasks

**Task 4.1 — Beta user onboarding**
5-10 Indian D2C brands willing to use Landed in exchange
for feedback on accuracy.
They use it, we watch query_log, we see real failures.
Free for them. Invaluable for us.

Target beta users:
- Ethnic wear brand (Chapters 61-62)
- Handicraft brand (Chapters 69, 83)
- Jewellery brand (Chapter 71)
- Ayurveda/wellness brand (Chapter 33)
- Food/spice brand (Chapter 09)

**Task 4.2 — Correction feedback loop**
POST /api/v1/correct endpoint is already built.
Add correction UI to the response:
"Was this classification correct? [Yes] [No — correct code is: ___]"
Every correction written to query_log.
Weekly review of corrections → identify systematic failures.

**Task 4.3 — Fine-tuning dataset preparation**
At 500 corrections: analyse patterns, identify chapters
At 1,000 corrections: prepare fine-tuning dataset
At 2,000 corrections: fine-tune Phi-3 or Llama-3-8B

Fine-tuning format:
```
Input: "navy blue georgette anarkali suit with zari embroidery"
Output: {
  "hs_code": "6204",
  "reasoning": "Women's suit, woven fabric, Chapter 62..."
}
```

**Task 4.4 — Fine-tuned model deployment**
Deploy fine-tuned model alongside Claude Sonnet.
Use fine-tuned model for high-confidence cases (>0.85).
Use Claude Sonnet for ambiguous cases (<0.85).
Cost drops 80%+ while accuracy holds.

**Task 4.5 — Continuous eval pipeline**
Every week: run locked test set automatically.
Alert if accuracy drops > 2% from previous week.
This is the CI gate for the production system.

### Success Criteria for Phase 4
- 10 beta users actively using Landed
- 2,000+ corrections in query_log
- Fine-tuned model deployed
- 90%+ on locked test set
- Accuracy improving week-over-week

---

## FREEMIUM AND MONETISATION
*Builds on top of accuracy milestones*

### Tier Structure (unchanged from architecture doc)

| Feature | Free | Pro ₹999/mo | Team ₹2,999/mo |
|---------|------|------------|----------------|
| Queries/month | 10 | 200 | Unlimited |
| Countries | USA | 5 countries | 5 + expandable |
| FTA analysis | ✗ | ✓ | ✓ |
| API access | ✗ | ✗ | ✓ |

### When to Build Monetisation

**Not before 85% on real eval.**
Building auth + payments on top of a system that's 60%
accurate on real data is premature. Fix accuracy first.

Monetisation build sequence (Phase 3 milestone unlocks this):
1. Clerk.dev auth
2. Redis query metering
3. Stripe payments
4. FTA delta shown-but-gated for free tier (conversion trigger)

### The Conversion Trigger

Free user query result always shows:
```
HS Code: 6204 (confidence: 87%)
MFN Duty to UAE: 12.0%
Basic landed cost: $58.80

⚡ India-UAE CEPA may apply.
   Upgrade to Pro to check if you qualify for 0% duty.
   Potential saving: up to $6.00 per shipment.
```

That last line converts. The saving is real. The gate is Pro.

---

## ACCURACY CLAIMS POLICY

| Claim | When acceptable |
|-------|----------------|
| "72% accuracy" | Never — synthetic data |
| "X% accuracy on CBIC rulings" | After Phase 1, using locked test set |
| "Advisory — verify with CHA" | Always, until 90%+ on real data |
| "90%+ accuracy" | Only after Phase 4 fine-tune, locked test set |

**The rule:** Only report accuracy measured on the locked
40-ruling test set that was never used for tuning.
Any other number is not an accuracy claim — it's a
development metric.

---

## COMPETITIVE BENCHMARKING
*When to do this and how*

After Phase 3 (85%+ on real eval), run the benchmark:

1. Take 100 real Indian D2C product descriptions
   (from Zauba Corp + D2C brand scrape)
2. Run through: Landed, Zonos API, Avalara HS API
3. Measure 6-digit match rate for each system
4. Publish results

Expected outcome:
- Zonos: high accuracy on Western categories,
  poor on Indian-specific (Dokra, Bidri, lac jewellery)
- Avalara: similar to Zonos
- Landed: higher on Indian categories if Phase 1-3 done right

"We outperform Zonos on Indian export categories" is a
fundable, defensible claim if the benchmark backs it up.

---

## TECHNOLOGY UPGRADE PATH

| Component | Now | Phase 3 | Phase 4 |
|-----------|-----|---------|---------|
| Primary LLM | Groq Llama-3.1-8b | Claude Sonnet | Fine-tuned Phi-3/Llama |
| Fallback LLM | Claude Haiku | Claude Haiku | Claude Sonnet |
| Vector DB | ChromaDB local | ChromaDB local | Qdrant (if scale requires) |
| Embeddings | BGE-small-en-v1.5 | BGE-small-en-v1.5 | BGE-base (if accuracy gap) |
| Corpus | 11,476 USITC lines | + Real CBIC rulings | + D2C language data |
| Auth | None | Clerk.dev | Clerk.dev |
| Payments | None | Stripe | Stripe |
| Infra | Local/Railway | Railway/Render | AWS EC2 |

---

## MILESTONE SUMMARY

| Milestone | Metric | Phase |
|-----------|--------|-------|
| Real baseline established | 200 CBIC rulings, 40 locked | Phase 1 |
| Language layer working | 3,000 D2C products scraped | Phase 2 |
| Beta-ready | 85%+ on locked test set | Phase 3 |
| Monetisation live | Auth + Stripe + metering | Phase 3 |
| Production-ready | 90%+ on locked test set | Phase 4 |
| Moat established | 2,000+ real corrections | Phase 4 |
| Fine-tuned model | 90%+ at low cost | Phase 4 |

---

## WEEKLY RHYTHM

**Every session:**
1. Read NEXT_BUILD.md — know where you are
2. Do only the current phase task
3. Measure with locked test set after each change
4. Update all four docs
5. Push to GitHub

**Every week:**
1. Run locked test set eval
2. Update accuracy table in this doc
3. Review query_log for patterns (once beta users active)
4. Decide if phase milestone is met

**Never:**
- Skip ahead to a later phase because it's more exciting
- Tune against the locked test set
- Claim accuracy on synthetic data

---

*This document is in sync with:*
- *landed_master_v4.md — architecture and product spec*
- *landed_build_journal_v2.md — engineering decisions and walls hit*
- *NEXT_BUILD.md — what to do right now*

*Last updated: March 28, 2026*
