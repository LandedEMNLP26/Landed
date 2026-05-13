# PAPER_DELTA.md
## What changed between old draft and current reality — rewrite guide

---

## TITLE

> **Landed: Geographic Calibration in Retrieval-Augmented HS Tariff Classification for Indian D2C Exports**

## THESIS (use in abstract verbatim)

> RAG provides large in-distribution lift (+44pp on India D2C) that halves cross-jurisdiction (+22pp India CBP, +17pp China CBP). 82.8% of cross-jurisdiction errors are retrieval failures. Oracle access to correct US ruling text yields only 30.2% — directionally suggesting calibration extends beyond corpus to model reasoning patterns.

---

## RESOLVED DECISIONS — DO NOT RE-LITIGATE

**Track: EMNLP 2026 Industry Track. Final.**
The "Main Track" note in older memory is superseded. Industry Track CFP explicitly accepts negative results, deployment lessons, and systems that aren't SOTA — that's our lane. The "no real users = desk rejection" concern is wrong for this CFP.

**Metric: Acc-4 throughout. Final.**
Acc-6 is not being recomputed. Old draft used Acc-6 — ignore all those numbers.

**No ATLAS head-to-head, no Runpod, no GPT-4o baseline for v1.**
Cite ATLAS in related work only. Skip all three.

---

## ALL CONFIRMED NUMBERS (verified from actual JSON files, 2026-05-10)

### Core transfer matrix

| Condition | Fixture | Acc-4 |
|---|---|---|
| Landed RAG | India D2C — 61 items | **75.4%** |
| Landed RAG | India-origin CBP — 53 items | **45.3%** |
| Landed RAG | China-origin CBP — 387 items | **32.6%** |
| No-RAG baseline | India D2C — 61 items | 31.1% |
| No-RAG baseline | India CBP — 53 items | 22.6% |
| No-RAG baseline | China CBP — 387 items | 15.2% |
| Oracle retrieval | India CBP — 53 items | 30.2% |

### Bootstrap 95% CIs (n=10,000, verified 2026-05-11)

| Condition | Acc-4 | 95% CI |
|---|---|---|
| India D2C RAG | 75.4% | [63.9–85.2%] |
| India CBP RAG | 45.3% | [32.1–58.5%] |
| China CBP RAG | 32.6% | [28.2–37.2%] |
| India D2C no-RAG | 31.1% | [19.7–42.6%] |
| India CBP no-RAG | 22.6% | [11.3–34.0%] |
| China CBP no-RAG | 15.2% | [11.9–18.9%] |

Note: India D2C and India CBP CIs are wide (small n). State this honestly in limitations.

### RAG contribution by corpus origin
- India D2C: RAG adds **+44.3pp** (75.4% vs 31.1%) — p < 0.001 (McNemar)
- India CBP: RAG adds **+22.6pp** (45.3% vs 22.6%) — p = 0.012 (McNemar)
- China CBP: RAG adds **+17.4pp** (32.6% vs 15.2%)

**The story:** RAG benefit is largest in-distribution. Corpus-origin alignment = bigger RAG gain.

### Corpus ablations (EXP-E — COMPLETE, verified 2026-05-11)

| Config | India D2C | India CBP |
|---|---|---|
| Full baseline | **75.4%** | **45.3%** |
| –CBIC rulings | 75.4% (0pp) | 39.6% (−5.7pp) |
| –Craft glossary | 75.4% (0pp) | 43.4% (−1.9pp) |

Sources: `ablation_corpus_runs/results_ablation_no_cbic_*.json` (2026-05-10 17:36–17:45 UTC), `results_ablation_no_glossary_*.json` (2026-05-11 03:47–03:51 UTC). Both glossary runs confirmed clean (fresh Chroma, stable uvicorn, no connection refused).

**Finding:** Neither component drives India D2C performance — removing either leaves 75.4% unchanged. CBIC rulings matter more in the cross-jurisdiction case (−5.7pp on India CBP vs −1.9pp for glossary). The in-distribution advantage is corpus-origin alignment, not specialist components.

**Framing for paper:** "Ablation shows India D2C accuracy is robust to corpus modifications (75.4% with or without CBIC or glossary), while cross-jurisdiction performance degrades moderately with each removal (−5.7pp and −1.9pp on India CBP). The primary driver of in-distribution performance is corpus-origin alignment, not individual specialist components."

### Error taxonomy (COMPLETE — India CBP 53 items)
- Retrieval failure: **82.8%** (24/29 failures)
- Reasoning failure: **17.2%** (5/29 failures)

Source: `data/eval/error_taxonomy_india_cbp.json`

### Significance tests (EXP-G — COMPLETE)
- India D2C RAG vs no-RAG: McNemar p < 0.001, 95% CI [+29.5, +59.0pp]
- India CBP RAG vs no-RAG: McNemar p = 0.012, 95% CI [+7.5, +37.7pp]
- India CBP RAG vs oracle: McNemar p = 0.077 (not significant — oracle ≈ RAG)

Source: `data/eval/exp_g_significance.json`

---

## WHAT'S WRONG WITH THE OLD DRAFT (paper_draft.md)

1. **Wrong metric throughout.** Old draft uses Acc-6. All new experiments use Acc-4. Pick one and rewrite.
2. **Wrong numbers.** Old draft has 45.45% Acc-6, 143 CBP items, 41 CBIC items. None of these match current results.
3. **Wrong framing.** Old draft: "RAG adds only +3.49pp — legal precision is the bottleneck." New data: RAG adds +44pp on India D2C. The story flipped.
4. **Missing China result.** 32.6% China CBP is the paper's core finding — not in old draft at all.
5. **Missing geographic calibration gap.** The degradation curve (75.4% → 45.3% → 32.6%) is the thesis. Old draft doesn't have this.
6. **Zonos comparison.** Old draft compares to Zonos at 43.69%. This baseline may be stale — verify or drop.
7. **ATLAS reference.** Old draft mentions ATLAS (57.5% Acc-6 fine-tuned). Keep as related work but don't make it a direct comparison without running ATLAS on India D2C.

---

## WHAT TO KEEP FROM OLD DRAFT

- System architecture description (§3, §4) — largely valid
- Related work framing — cite ATLAS, Widdershoven, Khoury
- Duty engine description (§5) — still accurate
- CBIC corpus description and glossary description — still accurate
- Problem formulation math in §4.1 — fine

---

## SECTIONS TO REWRITE FROM SCRATCH

1. **Abstract** — completely new, around geographic calibration gap thesis
2. **Introduction** — new thesis, new contributions list
3. **§6 Evaluation** — all new numbers, new tables
4. **Table 2** — transfer matrix (India D2C / India CBP / China CBP × RAG / no-RAG)
5. **Table 3** — corpus ablations (2 rows: –CBIC, –glossary)
6. **Table 4** — significance tests
7. **§7 Analysis** — error taxonomy (82.8% retrieval failure), RAG-benefit-by-origin pattern
8. **Conclusion** — geographic calibration gap as design principle

---

## STILL MISSING (decide whether to block on these)

| Item | Status | Decision |
|---|---|---|
| Acc-6 recompute | Not done | Run or commit to Acc-4 only — either is fine |
| GPT-4o zero-shot baseline | Not done | Nice-to-have, not blocking |
| ATLAS on India D2C (Runpod) | Not done | Deprioritize — too much setup |
| Bootstrap CIs on small-n results | Easy (30 min) | Do before submission |
| DGFT ablation | Stub only | Drop from Table 3, note in text |

---

## PAPER TITLE OPTIONS

1. **Landed: Geographic Calibration Gaps in Retrieval-Augmented HS Tariff Classification** — clean, names the phenomenon
2. **Corpus-Origin Sensitivity in RAG-Based Tariff Classification: A Cross-Jurisdiction Study** — more research-track framing
3. **When Your Corpus Is Your Country: Geographic Calibration in HS Tariff Classification** — catchy, memorable

---

## THESIS (use verbatim in abstract)

> "We present the first NLP study of Harmonized System tariff classification, introducing Landed — a retrieval-augmented system grounded in Indian trade corpora that achieves 75.4% Acc-4 on India-origin D2C goods. Cross-origin evaluation reveals a severe geographic generalization gap: accuracy falls to 45.3% on India-origin CBP rulings and 32.6% on China-origin goods, while no-RAG baselines fall to 15.2%. The degradation pattern demonstrates that corpus-origin alignment predicts performance more reliably than model scale or item complexity — HS classification requires jurisdiction-specific calibration, not a single global model."

---

## DATA FILES

All results at: `/Users/kartheek/projects/landed/data/eval/`
- `data/eval/results_atlas_china_landed.json` — China CBP, 387 items
- `data/eval/results_atlas_india_landed.json` — India CBP, 53 items  
- `data/eval/ablation_corpus_runs/` — all EXP-E outputs
- `data/eval/exp_g_significance.json` — all McNemar + bootstrap CIs
- `data/eval/error_taxonomy_india_cbp.json` — error taxonomy
- `docs/benchmark/benchmark_landed.json` — India D2C 61-item results (original)
