# Landed — What We're Doing and What's Next
*Update this every time something completes or a new idea comes in*
**Version 5.0 — Last updated: April 5, 2026**

---

## RIGHT NOW

**Language register is the constraint, not “more tariff rows.”**

We read **Shopify carts**: product titles and descriptions are **informal D2C language**.
Ground truth scraped from **Seair** (export declarations) is **formal trade-register** text.
Evaluating our pipeline on Seair taught us tariff edge cases, but those **accuracy numbers are not comparable** to how the product behaves on real store copy.

**Current accuracy baseline (informal D2C language):**

- **~62%** on informal / variant evals (most relevant to Shopify copy).
- **~76%** on the synthetic 50-product fixture (clean informal descriptions).

**Segment snapshot (clean v2 fixtures, Groq, April 2026):**

- **Jewellery:** ~72.7% HS4 (strongest segment today).
- **Garments:** needs improvement (register + chapter noise still costly).
- **Handicraft:** needs more work; **7419 vs 8306** is a real tariff judgment zone, not a single “right” bucket for every brass line.

**Seair:** useful for **stress-testing** retrieval and borderline headings; **flagged as wrong language register** for primary product metrics.

---

## CURRENT ACCURACY (REFERENCE)

| Context | What it measures | Approx. score |
|--------|-------------------|---------------|
| Synthetic 50 (informal) | Curated D2C-style copy | **~76%** HS4 |
| Informal variants | Closer to messy real listings | **~62%** HS4 |
| Seair-based v2 | Formal declaration language | **Not** primary KPI |

Treat **62–76% on informal** as the **honest band** for “how good is classification for our actual input” until we have **Shopify + Etsy** ground truth at scale.

---

## NEXT — IN ORDER (do not skip ahead)

### Priority 1 — Etsy API (pending approval)

**Why:** Real **informal seller language** paired with **declared HS codes** for international shipping — closest public proxy to “what’s on the listing.”

**When key is active:** Pull listings; build `real_products` style dataset; refresh segment evals.

**Status:** API access **pending** (approval ~hours once app is live).

### Priority 2 — Shopify API / endpoint (the actual product)

**Why:** Landed’s input is **the merchant’s catalog**, not customs declarations.

**Target:** Read cart / line items (title, description, variant metadata) as the canonical classification input; log corrections in `query_log`.

### Priority 3 — Five beta users (Indian D2C brands)

**Why:** Validates register, categories, and duty UX on **live** copy + real corrections.

**Target:** 5 brands committed to feedback + optional HS corrections for training signal.

### Still on the roadmap (not displaced)

- **CBIC Advance Rulings:** official precedent text — complements D2C eval, does not replace informal baseline.
- **D2C brand language scraper / chapter routing:** after Etsy + Shopify inputs are stable.

---

## BLOCKED ON

- **Etsy Open API v3:** key approval / activation (then OAuth as required by endpoint).

---

## IDEAS PARKING LOT
*Good ideas that came up but not the right time yet*

**Zonos/Avalara benchmarking**
Run same 50 products through Zonos API and Avalara.
Compare accuracy on Indian categories.
When: After informal + Etsy-grounded eval is stable.

**Multimodal classification (image input)**
When: After text classification is reliable at 85%+ on informal data.

**Shopify app (full catalog pre-classify)**
When: After beta users confirm accuracy on cart flow.

**Fine-tuning small model**
When: Phase 3 — `query_log` has 2,000+ corrections.

---

## THE THREE DOCUMENTS
1. `docs/landed_master_v4.md` — architecture + product spec
2. `docs/landed_build_journal_v2.md` — engineering story + decisions
3. `docs/NEXT_BUILD.md` — this file, what to do right now

---

## RULE
When a new idea comes up:
1. Add it to Ideas Parking Lot above
2. Do not build it until current item is complete
3. Update this file every session

*If you don't know what to do next, read this file first.*
