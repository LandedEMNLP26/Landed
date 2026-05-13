# Landed Paper — Session Context
**READ THIS FIRST in every new session before touching anything.**

---

## Where things stand

Paper file: `docs/paper_draft_v3.md` — canonical draft. Do not create v4.
Track: **EMNLP 2026 Industry Track**. Deadline: **June 16, 2026**.
- No Findings track exists at EMNLP 2026. Only Main and Industry.
- "Soon-to-be-deployed" explicitly covers Landed — no real users is NOT a desk rejection risk.
- GPT/Grok LLM feedback recommended "Findings" — that track does not exist. Ignore that advice.
- Track debate is closed. Industry Track. Done.

Model: **llama-3.1-8b-instant on Groq** (LLM_PROVIDER=groq in .env). GPT-4o+RAG rows are separate experiments, not the production model.

---

## All confirmed numbers (frozen — do not re-derive)

### Acc-4 (primary metric)

| System | India D2C (n=61) | India CBP-ATLAS (n=53) | India CBP-NY (n=130) | China CBP (n=387) |
|---|---|---|---|---|
| No-RAG (llama-3.1-8b) | 31.1% | 22.6% | — | 15.2% |
| Landed RAG (llama-3.1-8b) | 73.8% | 45.3% | 23.1% | 32.6% |
| GPT-4o zero-shot | 85.2% | 56.6% | — | 59.9% |
| GPT-4o+RAG (India corpus) | 88.5% | 49.1% | — | 44.4% |
| Zonos Classify API | 72.1% | 62.2%* | — | — |
| Oracle (correct ruling injected) | — | 30.2% | — | — |

*Zonos CBP from 143-item slice, not same n=53. Footnote in paper.

### Acc-6 (added 2026-05-13, Appendix B)

| System | India D2C | India CBP-ATLAS | China CBP |
|---|---|---|---|
| No-RAG | 0.0% | 11.3% | 3.6% |
| Landed RAG | 6.6% | 32.1% | 18.1% |
| GPT-4o zero-shot | 3.3% | 37.7% | 42.9% |
| GPT-4o+RAG | 3.3% | 37.7% | 29.5% |
| Landed RAG (India CBP-NY, n=130) | — | 11.5% | — |

D2C Acc-6 near zero: fixture only has 4-digit gold (padded to XXXX00). Footnote in paper.

---

## Three-point register calibration curve (new key finding, 2026-05-13)

73.8% (seller listing) → 45.3% (ATLAS conversational) → 23.1% (formal CBP ruling prose)

Same model, same pipeline, same inference plumbing. Performance drops as prompt register gets more formal. This is the register calibration finding made concrete across three points, not two.

**India CBP-ATLAS vs India CBP-NY distinction:**
- India CBP-ATLAS (n=53): built from HuggingFace ATLAS dataset, conversational format, gold from assistant turn. Chapters 29/39/61.
- India CBP-NY (n=130): scraped from live CBP NY rulings, formal legal text, gold from official tariffs. Chapters 62/63 heavy.
- These are NOT the same benchmark. 23.1% is not a regression — it's a different (harder) register. Both rows in Table 1.

---

## Other key numbers

**Tier breakdown (India D2C vs Zonos):**
- Indian craft products: Landed 73.3% vs Zonos 73.3% (tied)
- Regional language names: Landed 71.4% vs Zonos 52.4% (+19pp Landed)
- Very-high India specificity: Landed 69.2% vs Zonos 46.2% (+23pp Landed)

**Key deltas:**
- GPT-4o+RAG vs GPT-4o zero-shot: D2C +3.3pp, India CBP −7.5pp, China CBP −15.5pp
- India corpus HURTS GPT-4o on cross-jurisdiction queries — bidirectional calibration
- Register gap (D2C→India CBP): Landed −28.5pp, GPT-4o −28.6pp, GPT-4o+RAG −39.4pp
- Oracle (30.2%) is 15.1pp BELOW Landed RAG (45.3%) — p=0.077, directional only

**Ablations (India CBP):**
- –CBIC rulings: 39.6% (−5.7pp)
- –Craft glossary: 43.4% (−1.9pp)
- –DGFT trade data: 41.5% (−3.8pp)
- Format ablation (CBP reformatted to listing style): 41.5% (−3.8pp)

**Recall@k:**
- India D2C R@6: 50.8%
- India CBP R@6: 54.7%
- China CBP R@6: 38.2%

**Error taxonomy:**
- India CBP: 82.8% retrieval failures, 17.2% reasoning failures
- China CBP: 43.4% retrieval failures, 56.6% reasoning failures

---

## What the paper argues (layman version)

Indian small sellers can't show delivery duty paid (DDP) pricing at checkout because they don't know the HS code. Landed solves this with India-specific craft vocabulary, CBIC rulings corpus, and FTA engine — for free. It matches Zonos on Indian craft products and beats it by 19-23pp on regional language product names. The core finding: a system calibrated on seller listing language scores 73.8% on listings but 45.3% on customs ruling prose — not because it's wrong, but because those are different registers. That's a measurement problem the paper quantifies for the first time. Bonus: plugging the India corpus into GPT-4o actively hurts it on China (−15.5pp), proving corpus miscalibration drags even frontier models.

---

## Central finding

**Register calibration gap** — performance drops as prompt register moves from seller listing → conversational → formal legal prose. Not geography — Japanese goods in CBP ruling style score 45.4%, tied with Indian goods at the same register.

---

## Paper structure decisions (locked)

1. §1 Intro opens on register calibration phenomenon, not seller business problem. One paragraph max on seller motivation.
2. Three contributions: (1) register calibration gap — bidirectional, model-agnostic, (2) Landed system, (3) India D2C benchmark.
3. FTA and glossary are system details, not standalone contributions.

---

## What was done (session 2026-05-13, earlier)

1. ✅ Added –DGFT row to Table 3, format ablation paragraph, fixed ⚠ symbols
2. ✅ GPT-4o+RAG experiment (88.5% / 49.1% / 44.4%) — added to paper
3. ✅ Zonos comparison table (Table 6) added to §6.1
4. ✅ Abstract rewritten

## What was done (session 2026-05-13, this session)

1. ✅ CBP CROSS scraper → n=130 India NY rulings (`data/eval/benchmark_atlas_india_origin_expanded.json`)
2. ✅ Landed benchmark on expanded set → 23.1% Acc-4, added as new Table 1 row
3. ✅ Acc-6 recompute on all result JSONs → Table 1 updated + Appendix B added
4. ✅ §1 Intro rewritten — phenomenon first, Dhokra as classification problem, seller motivation confined to para 3
5. ✅ Contributions compressed to 3
6. ✅ Related work expanded — Ben-David 2010, Li et al. 2024 (arXiv:2405.20680), Wu et al. 2024 (arXiv:2404.10198), Manor & Li 2019 (W19-2201)
7. ✅ Track debate closed — Industry Track, June 16, final

**Pre-submission flag:** Verify Wu et al. arXiv:2404.10198 proceedings string — listed as NeurIPS 2024 D&B, add venue string before camera-ready.

---

## Remaining before June 16

| Task | Notes |
|---|---|
| ✅ FTA coverage count | 44/61 (72.1%) CEPA-eligible; Landed 100% recall on eligible; 39/44 (88.6%) positive wedge. Added to §6.2. |
| ✅ Economic cost of misclassification | 16 wrong predictions; mean $7.50 duty error; worst $30 (4202 vs 6403); total $120. UAE ₹50k. Added to §6.2. |
| ✅ Compression + LaTeX | Claude web produced full LaTeX at exactly 6 pages. **CRITICAL: page limit is 6, not 8.** Exempt: Limitations, Ethics, References, Appendices A-D. File: docs/paper_draft_v3.tex |
| Overleaf upload + verify | Upload with ACL 2026 template. Check page breaks, float placement. Fix 1 overfull hbox (1.8pt, cosmetic). |
| Anonymous repo link | Replace [anonymous repository] placeholder before submission. |
| Submit | June 16, EMNLP 2026 Industry Track |

**Hard deadline: no new experiments after May 25. Writing and polish only after that.**

---

## Key file locations

| File | What it is |
|---|---|
| `docs/paper_draft_v3.md` | THE paper — canonical |
| `docs/SESSION_CONTEXT.md` | This file |
| `docs/benchmark/competitor_comparison_report.md` | Zonos comparison source |
| `data/eval/benchmark_atlas_india_origin.json` | Original India CBP-ATLAS fixture (n=53) |
| `data/eval/benchmark_atlas_india_origin_expanded.json` | India CBP-NY scraped fixture (n=130) |
| `data/eval/results_atlas_india_landed.json` | Landed India CBP-ATLAS canonical (45.3%) |
| `data/eval/results_atlas_india_expanded_landed.json` | Landed India CBP-NY (23.1%) |
| `data/eval/results_atlas_china_landed.json` | Landed China CBP canonical (32.6%) |
| `data/eval/results_india_cbp_reformatted_d2c_landed.json` | Format ablation (41.5%) |
| `data/eval/results_d2c_gpt4o_rag.json` | GPT-4o+RAG D2C (88.5%) |
| `data/eval/results_india_cbp_gpt4o_rag.json` | GPT-4o+RAG India CBP (49.1%) |
| `data/eval/results_china_cbp_gpt4o_rag.json` | GPT-4o+RAG China CBP (44.4%) |

---

## Data warnings

- China has TWO result files: `results_atlas_china_landed.json` (32.6% = paper headline) and `results_atlas_china_landed_retrieval.json` (33.9% = recall/matrix). Paper always uses 32.6%.
- `compute_recall_at_k.py` has NO --input flag. Paths are hardcoded.
- `analyze_experiment_results.py` is legacy scaffolding. Do not use for paper numbers.
- India CBP canonical is 45.3% (not 41.5% which is the format ablation).
- Ablation D2C rows used 75.4% baseline (older build). Paper Table 1 uses 73.8%. † footnote handles this.
- India CBP-ATLAS (n=53) and India CBP-NY (n=130) are different benchmarks — different source, different register, different HS chapter distribution. Do not merge or substitute.

---

## Acceptance probability: 55-60% (Industry Track)
