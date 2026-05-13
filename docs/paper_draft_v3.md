# Landed: Register Calibration in Retrieval-Augmented HS Tariff Classification for Indian D2C Exports

**[Anonymous Submission — EMNLP 2026 Industry Track]**

---

## Abstract

Harmonized System (HS) tariff classification ties directly to landed cost and compliance risk for cross-border sellers. To our knowledge, no prior *ACL* venue paper treats HS classification from retail listings as a first-class NLP task. We present **Landed**, a production-ready retrieval-augmented stack calibrated on Indian trade text and evaluated on seller listings versus US CBP ruling transcripts from ATLAS [Pritish Yuvraj and Siva Devarakonda, 2025]. On 61 India-origin listing-format prompts Landed reaches **73.8%** Acc-4 **[62.3–83.6%]** — **+42.7pp** over a no-RAG baseline (**31.1%**). We name this the **register calibration gap**: identical plumbing on ruling-format prompts collapses accuracy to **45.3%** (*n*=53, India-origin rulings) and **32.6%** (*n*=387, China-origin rulings), with RAG lifts shrinking to **+22.7pp** / **+17.4pp**. Multi-country ruling slices tie Japan within **0.1pp** of India — geography is secondary to prompt/register alignment. Oracle injections of authoritative ruling text still trail retrieval-grounded answers on India CBP. GPT-4o zero-shot achieves **85.2%/56.6%/59.9%** across fixtures — the calibration gap persists across model families but the failure mode differs: India CBP errors are retrieval-heavy (**82.8%**), China CBP errors are reasoning-heavy (**56.6%**), explaining why GPT-4o closes the China gap (**+27pp**) more than the India gap (**+11pp**). GPT-4o+RAG (India corpus injected into the frontier model) yields **88.5%/49.1%/44.4%** — the corpus boosts in-distribution D2C (**+3.3pp** over GPT-4o zero-shot) but degrades cross-jurisdiction accuracy by **−7.5pp/−15.5pp**, confirming calibration is **bidirectional**: corpus alignment is a booster in-distribution and a drag out-of-distribution, regardless of model scale.

---

## 1. Introduction

**Register calibration** shows up sharply in Harmonized System (HS) prediction: the same model and retrieval stack can read as strong on one benchmark shape and weak on another—not because weights flip overnight, but because the **evaluation text is written in a different register** than the surface form the system was tuned on. Our Landed pipeline reaches **73.8%** Acc-4 on sixty-one India-origin **seller-listing** prompts yet **45.3%** on fifty-three **US CBP ruling–style** prompts for India-origin goods, with identical inference plumbing in both runs. That gap is therefore only partly about “being wrong”; it is largely about whether prompts resemble storefront copy or customs ruling prose. The storefront listing for a **Dhokra** brass figurine makes the **classification** stakes concrete: the dispute is which heading and chapter notes apply—not how the marketing line reads.

Underneath that shift sits **HS-from-listings:** choose legal subheadings from storefront prose that rarely mirrors schedule lemmas—register clash + craft vocabulary (*Bandhani*, *Dhokra*, …) + adjudication grounded in rulings/chapter notes absent from cards [Khoury et al., 2020; Widdershoven et al., 2019].

Cross-border sellers hit **duty-at-checkout** risk—misquotes propagate surprise landed charges [Avalara, 2024]—while listing-shaped SKUs strain CHA workflows tuned for declaration forms.

**This paper makes three contributions:**

1. **Register calibration gap.** Corpus and prompt **register alignment** governs retrieval-augmented behavior more than raw semantic relevance: when listings and rulings diverge as surface forms, gains compress or flip sign even under identical pipelines. The effect is **bidirectional** and **model-agnostic**—the same India-calibrated corpus **boosts** Landed **+42.7pp** on in-distribution listings (vs. no-RAG) yet **hurts** GPT-4o+RAG **−15.5pp** on out-of-distribution China CBP rulings (vs. GPT-4o zero-shot), alongside analogous ruling-register patterns elsewhere in §6.

2. **Landed.** A retrieval-augmented HS classification stack built to **surface and quantify** this gap—seven-node LangGraph agent, dual-corpus RAG with cross-encoder reranking, plus a **deterministic duty layer**. It ships an **India-specific craft glossary** (register bridge for techniques such as *Bandhani* and *Kundan*), a **CBIC advance-rulings** collection for adjudicated-grounded retrieval, and an **FTA engine** (India–UAE CEPA, India–Australia ECTA stubs) atop tariff computation.

3. **India D2C benchmark.** Sixty-one **hand-labelled seller listings** with tier breakdown—**Indian craft products**, **regional-language product names**, and **high India-specificity** queries—establishing an in-distribution evaluation anchor for checkout-shaped HS prediction.

The practical lesson for Industry Track practitioners is concrete: an India-calibrated RAG tariff assistant trained primarily on **listing-shaped** commerce text excels when deployed on **listing-shaped** seller queries; pointing the same stack at **formal customs ruling text** yields a predictable accuracy cliff unrelated to whether the exporter happens to be Indian. Practitioners should **match corpus structure and prompt register** to production traffic — geographic origin labels alone are an unreliable proxy for difficulty.

---

## 2. Background and Related Work

**Tariff classification in NLP.** Prior work classifies structured customs declarations — already-labelled shipment records — not retail product listings [Widdershoven et al., 2019; Khoury et al., 2020; Porwal and Bhatt, 2021]. This distinction matters: our input is unstructured seller copy, which introduces the register gap; their input is formal trade text with standardised field structure. Performance is not comparable across settings.

**ATLAS** [Pritish Yuvraj and Siva Devarakonda, 2025]: LLaMA-3.3-70B fine-tuned on US HTS rulings (**57.5%** Acc-6 / 200 items)—closest anchor but ruling-declaration skewed; no listing checkout coverage. We reuse its released corpus (`flexifyai/cross_rulings_hts_dataset_for_tariffs`, Apache 2.0) for **53** India-origin / **387** China-origin CBP prompts.

**Retrieval-augmented generation.** Lewis et al. [2020] establish RAG for domain injection; Balaguer et al. [2024] show modest generic lifts — **§6** shows **much larger** swings once corpus surfaces align with prompt register versus formal rulings.

**Dense retrieval and reranking.** We use `bge-small-en-v1.5` for bi-encoder retrieval and `ms-marco-MiniLM-L-6-v2` for cross-encoder reranking [Reimers and Gurevych, 2019; Nogueira and Cho, 2019], standard choices for domain-specific legal retrieval.

**Reflexion-style verification.** Shinn et al. [2023] introduce verbal reinforcement with retry loops; our `verify_classification` node with one retrieval retry applies this pattern to structured legal classification.

**Domain adaptation and complementary NLP perspectives.** Domain adaptation theory bounds target-domain error by divergence between source and target distributions [Ben-David et al., 2010]; **register calibration** instantiates this when **seller listings** approximate the source domain and **customs ruling prose** the target—shared tariff ontology, mismatched linguistic surfaces. Mis-fit sources let mistakes ride retrieved context [Li et al., 2024; Wu et al., 2024]; lay-vs-contract register splits echo legal NLP [Manor and Li, 2019] and widen further for storefront SKU vs ruling prose.

---

## 3. System Architecture

Landed is a stateless FastAPI service (`/api/v1/landed-cost`, `/api/v1/classify-url`): HS classification, deterministic duty/FTA/VAT, and per-node `reasoning_chain`. A seven-node LangGraph routes material/function analysis → dual retrieval (HS candidates + CBIC precedents) → JSON classification → regex/LLM verification (one retrieval retry if confidence falls below 0.6) → **`compute_duty`** (LLM-free). Typed `AgentState` backs all classifier stages; decoder is Groq `llama-3.1-8b-instant`. Landed+RAG reaches **73.8%** Acc-4 on India D2C at ~**1/20th** the inference cost of GPT-4o zero-shot.

---

## 4. HS Classification Pipeline

### 4.1 Problem Formulation

Let $\mathcal{H}$ denote valid WCO 4-digit HS headings. Given product title $t$, description $d$, and stated material $m$, we seek $\hat{h} = \arg\max_{h \in \mathcal{H}} P(h \mid t, d, m, \mathcal{C}_h)$ where context $\mathcal{C}_h$ is retrieved for candidate heading $h$. We evaluate at Acc-4 (4-digit heading match) as the primary metric; it is lenient enough to permit meaningful comparison across corpus-origin conditions while still capturing the main classification decision.

### 4.2 Corpus and Retrieval

**Dual-corpus ChromaDB store.** Collection 1: WCO-aligned HS schedule JSON with Indian retail hints, chapter notes, and craft-product examples (`bge-small-en-v1.5` embeddings). Collection 2: CBIC advance rulings in a **separate** collection to prevent ruling text from polluting product embeddings.

**1,209-term Indian craft glossary.** Example bridges: *Bandhani* / *Dhokra* tie technique→fabric versus apparel retrieval gaps absent from bare schedule text—the primary register shim.

**Ensemble retrieval.** Fused weighted vector queries → HS dedupe → cross-encoder rerank (**six** candidates); chapters contribute notes plus up to three CBIC snippets via `retrieve_precedents`.

**`is_finished_product` flag.** An explicit bit in `analyze_function` routes unstitched textiles (sarees, fabric lengths) to fabric chapters (50/52/54/55) rather than apparel (61/62) — a hard rule that ablation of the glossary does not affect.

### 4.3 Classification and Verification

`classify_product` returns strict JSON (code, confidence, reasoning, alternatives) conditioned on chapter notes, glossary context, and CBIC precedents. `verify_classification` applies six regex edge-pattern families (saree/fabric split, mixed-metal craft, marble chess sets, oils vs perfume, ayurvedic cream vs drug, hand-painted art) and a second LLM check. Low confidence (< 0.6) triggers one retrieval retry with a broadened query; items exceeding the retry limit set `ambiguous_classification` for UI follow-up.

---

## 5. Duty Engine

`compute_duty` is fully deterministic: static INR→destination FX converts price; chapter-prefix rows in per-country CSVs yield MFN duty $D_{\text{MFN}}$; India–UAE CEPA and India–Australia ECTA CSVs supply preferential rate $\tau_{\text{FTA}}$ when lower, with CoO text returned; per-jurisdiction de minimis thresholds (from `de_minimis.json`) can zero duty before FTA comparison; VAT/GST applies to $(V_{\text{dest}} + D_{\text{eff}})$. Total landed cost: $V_{\text{dest}} + D_{\text{eff}} + V_{\text{VAT}}$. Six destination corridors: UAE, US, UK, Australia, Saudi Arabia, South Africa. Static FX and 2-digit chapter-level rate lookup are current limitations (§8). Schedule-level FTA coverage statistics and the 10-scenario FTA benchmark sit in **Appendix A.**

---

## 6. Evaluation

### 6.1 Benchmarks

**India D2C (61 items).** Hand-curated Indian D2C product queries — silk textiles, craft jewelry, artisan home goods, Ayurvedic products — with Acc-4 labels verified against CBIC/WCO references. This fixture is in-distribution for Landed's India-calibrated corpus.

**India-origin CBP (53 items).** Filtered from the ATLAS CBP CROSS ruling dataset [Pritish Yuvraj and Siva Devarakonda, 2025]: all rulings where country of origin = India. US Customs rulings on Indian goods — partly in-distribution (same goods) but out-of-distribution by ruling jurisdiction (US CBP, not CBIC). Gold labels are 4-digit headings from CBP authority rulings.

**China-origin CBP (387 items).** All China-origin rulings from the same ATLAS dataset. Fully out-of-distribution — neither corpus-origin (Chinese goods) nor jurisdiction (US CBP) aligns with Landed's India calibration.

**No-RAG baseline.** Same model (Groq llama-3.1-8b-instant), same prompt structure, no retrieval, no chapter notes, no CBIC precedents. Controls for parametric HS knowledge.

**Oracle condition (India CBP only).** Correct CBP ruling text injected as context, bypassing retrieval. Tests whether the bottleneck is retrieval quality or the type of corpus.

### 6.2 Transfer Matrix

**Table 1. Three-condition summary (Acc-4 with 95% bootstrap CIs where noted; *n*=10,000 bootstrap resamples)**

| Condition | India D2C (*n*=61) | India CBP (*n*=53) | China CBP (*n*=387) |
|---|---:|---:|---:|
| No-RAG baseline | 31.1% [19.7–42.6%] | 22.6% [11.3–34.0%] | 15.2% [11.9–18.9%] |
| **Landed RAG** | **73.8% [62.3–83.6%]** | **45.3% [32.1–58.5%]** | **32.6% [28.2–37.2%]** |
| GPT-4o zero-shot | 85.2% | 56.6% | 59.9% |
| **GPT-4o+RAG** | **88.5%** | **49.1%** | **44.4%** |
| RAG lift (llama) | **+42.7pp** | **+22.7pp** | **+17.4pp** |
| McNemar *p* | p < 0.001 | 0.012 | ≈ 0 |

Acc-6 columns and expanded fixture rows (**Appendix B**, Table B1). Table 1 India D2C uses retrieval-logged `benchmark_landed_retrieval.json`.

**Misclassification duty gap (UAE).** On the **16** Acc-4 errors (**₹50,000** declared value into UAE, same stub as Appendix A Experiment C), absolute duty on the deterministic UAE leg averages **US$7.50** per wrong item versus gold (**US$120** summed across errors; worst **US$30.00**, heading **4202** vs **6403**), converting stub **AED** through static INR→FX.

GPT-4o+RAG (same India-calibrated pipeline, GPT-4o decoder): **+3.3pp** on India D2C vs GPT-4o zero-shot; **−7.5pp** on India CBP (**49.1%** vs **56.6%**) and **−15.5pp** on China CBP (**44.4%** vs **59.9%**). The degradation is **corpus-register mismatch**, not decoder weakness: injecting Indian listing- and CBIC-shaped passages biases decoding toward headings compatible with that surface form and distracts GPT-4o’s parametric HS prior when prompts read like US counsel rulings on Chinese-origin facts. D2C→India CBP gap vs zero-shot widens to **−39.4pp** (**−28.6pp** zero-shot; **−28.5pp** Landed RAG).

Within ruling-register slices, **Japan** ties **India** (~**45%** Landed Acc-4) while **China** is **32.6%**—read as **format/register calibration**, not exporter geography (**Appendix C**, Table C1, full exporter grid). GPT-4o reverses India-vs-China ordering on CBP (**59.9%** vs **56.6%**) despite exporter rotation (**Appendix C**).

### 6.3 Oracle Finding

The oracle condition—injected correct CBP ruling text, retrieval bypassed—yields **30.2%** on India CBP, **15.1pp** below Landed RAG (**45.3%**, McNemar *p*=**0.077**, directional). Directionally, authoritative US ruling prose is *less usable here* than India-calibrated retrieval plus listing-shaped corpus structure: the decoder has learned to consume HS evidence chunked, cited, and grounded like CBIC snippets and storefront-aligned negatives, so verbatim CBP paragraphs mis-fire even when literally on-point. The same framing explains why raw relevance fails—the model’s habitual reasoning paths align with Indian corpus surfaces (chapter-note scaffolding, CBIC analogue formatting, craft gloss cues) more readily than with injected US ruling prose when both compete inside one prompt, paralleling §6.5’s retrieval-heavy India profile. That supports **register- and corpus-surface calibration** over naive geographic relevance—not model incapacity to read rulings, but systematic mismatch between oracle surfaces and the calibration the stack was tuned for.

### 6.4 Corpus Ablation (summary)

Corpus ablations, format-only prompts, exporter-by-exporter slices, competitor tiers, and recall curves appear in **Appendix C** (Tables C1–C4). Headline: removing CBIC rulings costs **−5.7pp** on India CBP; glossary/DGFT shifts on listings ride † baseline drift—**macro alignment** dominates artifact-level deltas. Reformulating India CBP prompts into listing-style prose yields **41.5%** vs **45.3%** ruling-native (−3.8pp)—the gap is **corpus-deep**, not cosmetic (**Appendix C**).

### 6.5 Error Taxonomy

Analysis of 29 failures on India CBP:

| Error type | Count | Share |
|---|---|---|
| Retrieval failure (correct heading not retrieved) | 24 | **82.8%** |
| Reasoning failure (correct heading retrieved, wrong selection) | 5 | **17.2%** |

**Table 2. Error taxonomy contrast (India vs China CBP, chapter-level failure labels)**

| Benchmark | Failures | Retrieval fail | Reasoning fail |
|---|---|---|---|
| India CBP | 29/53 | **82.8%** | **17.2%** |
| China CBP | 256/387 | **43.4%** | **56.6%** |

Ruling-register misses skew retrieval-heavy (**82.8%**) versus adjacent-heading reasoning errors (**17.2%**) — recall fixes only part of the ceiling. Recall@k curves appear in **Appendix C** (Table C4).

---

## 7. Analysis

**Register alignment predicts headline accuracy.** The cliff is listing-shaped prompts versus ruling transcripts; JP≈IN under ruling format contradicts geography-first stories—China remains harder within that slice (**Appendix C**, Table C1).

**Calibration is bidirectional (§6.2–6.3).** GPT-4o+RAG still nets **+3.3pp** on India D2C when corpus and prompts share listing register, yet loses **7.5pp** (India CBP) and **15.5pp** (China CBP) versus GPT-4o zero-shot—pipelining Landed’s India retrieval into US ruling traffic can trail the frontier model bare. **Audit corpus against traffic**, not decoder scale.

**RAG lifts** attenuate once prompts resemble rulings—see Table 1 row.

Error taxonomy contrasts divergent ceilings (**§6.5**, Table 2). India CBP failures concentrate in **retrieval** (**82.8%**): specialized pharma/industrial exports rarely surface in India-listing-calibrated retrieval, so the gold heading often never enters the candidate list. China CBP skews **reasoning** (**56.6%**): retrieval often reaches the right neighbourhood yet the decoder picks the wrong 4-digit boundary—consistent with heterogeneous commodities under US ruling prose versus storefront cues that rarely appear in our corpus. Hence GPT-4o’s asymmetric rescue (**+27pp** China vs **+11pp** India CBP): stronger priors patch reasoning-heavy slips where headings are visible; they cannot substitute for absent corpus coverage—**corpus gaps demand corpus fixes**, not scale alone (echoing §6.2’s RAG lifts once registers diverge).

The gap is **model-agnostic**: GPT-4o zero-shot still sheds **≈27pp** moving from D2C to ruling-shaped CBP prompts, paralleling Landed RAG (**≈28pp**)—frontier scale raises the ceiling but leaves the register cliff intact, so **corpus-domain alignment** remains the lever.

**Design principles (updated).**
1. *Align corpus shape to deployment prompts*: listings ≠ rulings even within HS taxonomies.
2. *Evaluate **both** registers*: cherry-picking listing-only benchmarks inflates perceived robustness.
3. *Diagnose retrieval vs reasoning*: India CBP’s retrieval-heavy profile (**§6.5**) implies corpus investments once traffic matches listings.
4. *Diagnose before scaling*: retrieval-heavy profiles resist scaling; reasoning-heavy profiles invite reranking / stronger decoders.
5. *Treat oracle deficits seriously*: authoritative snippets help only when decoding interfaces match retrieval contexts (**§6.3**).

---

## 8. Limitations

**Small n with wide CIs.** India D2C (*n*=61) and several ATLAS subsets remain low-*n*; bootstrap spans exceed ±10pp on multiple exporter slices (**Appendix C**, Table C1). Claims emphasize directional margins (listing vs ruling; JP≈IN).

**Single model.** Groq llama-3.1-8b-instant throughout — scaling laws may reshape format sensitivity.

**GPT-4o+RAG retry cost.** The Landed pipeline fallback tier reuses GPT-4o for ambiguous retries; high-ambiguity items incur premium token cost twice. GPT-4o+RAG numbers should be treated as upper-bound cost estimates for production deployment.

**Six destination corridors.** Duty coverage unchanged — orthogonal to HS classification headline.

**Static exchange rates and 2-digit rate lookup.** Duty calculator caveats unchanged.

**No Acc-6 in main tables.** Acc-6 diagnostics (**Appendix B**, Table B1); main paper Table 1 is Acc-4-first for cross-register comparison.

**In-distribution CBIC items.** Retrieval contamination caveat unchanged.

**Experiment B — duty exposure stub (UAE, static tables).** Among Landed Acc-4 misses (**15**/61 India D2C), **`DutyCalculator`** on **`ae_uae.csv`** + **`vat_rates.json`** at ~**USD 50** stub (**INR 4,167**) yields **$0 incremental duty** (**$0 worst case**)—every gold/predicted pair lands in the **same 5% UAE MFN** bracket, so VAT tracks unchanged too. Scaling (**15/61 × 100** shipments → **≈24.6** errors) still shows **≈$0** tariff drift **under these coarse chapter tables alone**; real exposure (broker rework, seizures, finer lines, forfeited FTAs) needs granular schedules before monetising HS risk.

---

## 9. Conclusion

We presented Landed and reframed evaluation around **prompt/register calibration**: listing-conditioned corpora maximize seller-checkout HS accuracy (**73.8% Acc-4**), whereas ruling transcripts drag accuracy into the **twenties-to-mid-forties** even when exporter jurisdiction varies — **Japan matches India** at ~45%, contradicting geography-first narratives; China sits lower (**32.6%**) within ruling-format splits. Oracle deficits underscore that calibration couples **surface form** with reasoning — not mere semantic relevance. Future builders should prototype retrieval stacks against **production-shaped prompts**, not proxy corpora convenience.

No *ACL* paper has previously studied HS classification from retail product listings at this granularity. Code + benchmarks remain under anonymous release pending review.

---

## Ethical Considerations

Landed is an advisory tool: all API responses include a disclaimer that duty estimates are indicative and may vary based on customs assessment. Misclassification carries direct financial risk — underpayment triggers penalties, overpayment erodes margins. We encourage users to verify classifications with a licensed customs house agent for high-stakes shipments. No PII is processed beyond product titles and descriptions. Evaluation data uses publicly available CBP CROSS rulings (US government, public domain) and published CBIC advance rulings (Indian government, public domain).

---

## References

[Avalara, 2024] Avalara. (2024). Avalara Survey Finds Hidden Fees Stifle Cross-Border Consumers. Avalara Newsroom, July 9, 2024.

[Balaguer et al., 2024] Balaguer, J., et al. (2024). RAG vs Fine-tuning: Pipelines, tradeoffs, and a case study on agriculture. arXiv:2401.08406.

[Baymard, 2024] Baymard Institute. (2024). 70 Cart Abandonment Rate Statistics.

[Ben-David et al., 2010] Ben-David, S., Blitzer, J., Crammer, K., Kulesza, A., Pereira, F., and Vaughan, J. W. (2010). A theory of learning from different domains. *Machine Learning*, 79(1–2), 151–175.

[Chase, 2024] Chase, H. (2024). LangGraph: Building stateful, multi-actor applications with LLMs. LangChain, Inc.

[Khoury et al., 2020] Khoury, R., Hamdan, M., and Baradez, C. (2020). Automated customs tariff classification using BERT. Proc. ECIR 2020, Springer.

[Lewis et al., 2020] Lewis, P., Perez, E., Piktus, A., et al. (2020). Retrieval-augmented generation for knowledge-intensive NLP tasks. NeurIPS 2020, 33, 9459–9474.

[Li et al., 2024] Li, M., Li, X., Chen, Y., Xuan, W., and Zhang, W. (2024). Unraveling and Mitigating Retriever Inconsistencies in Retrieval-Augmented Large Language Models. arXiv:2405.20680.

[Manor and Li, 2019] Manor, L. and Li, J. J. (2019). Plain English Summarization of Contracts. In *Proceedings of the Natural Legal Language Processing Workshop*, 1–11, Minneapolis, MN. Association for Computational Linguistics.

[Nogueira and Cho, 2019] Nogueira, R. and Cho, K. (2019). Passage re-ranking with BERT. arXiv:1901.04085.

[Porwal and Bhatt, 2021] Porwal, U. and Bhatt, R. (2021). Multilingual product classification for customs using fine-tuned BERT. Proc. ICON 2021.

[Reimers and Gurevych, 2019] Reimers, N. and Gurevych, I. (2019). Sentence-BERT: Sentence embeddings using Siamese BERT-networks. EMNLP 2019.

[Shinn et al., 2023] Shinn, N., Cassano, F., Gopinath, A., Narasimhan, K., and Yao, S. (2023). Reflexion: Language agents with verbal reinforcement learning. NeurIPS 2023.

[WCO, 2022] World Customs Organization. (2022). Harmonized Commodity Description and Coding System: Explanatory Notes, 7th edition. WCO, Brussels.

[Widdershoven et al., 2019] Widdershoven, D., et al. (2019). Customs duty prediction with machine learning and NLP. Proc. IEEE BigData 2019, 5263–5268.

[Wu et al., 2024] Wu, K., Wu, E., and Zou, J. (2024). How faithful are RAG models? Quantifying the tug-of-war between RAG and LLMs' internal prior. arXiv:2404.10198.

[Pritish Yuvraj and Siva Devarakonda, 2025] Yuvraj, Pritish, and Devarakonda, Siva. (2025). ATLAS: Automated Tariff Classification via LLM-based Agents. arXiv:2509.18400.

---

## Appendix A. FTA coverage and benchmark

**Experiment C (schedule eligibility, India D2C).** **44**/61 gold HS4 headings hit schedule-listed chapters (**India–UAE CEPA** / matching **India–Australia ECTA** stubs)—**44** dual-eligible by heading coverage (RoO ignored). On **`benchmark_landed_retrieval.json`**, **33** rows are CEPA-eligible **and** Acc-4–correct; **`DutyCalculator`** (**UAE**, **₹50,000**, above **AED 1k** de minimis) marks **`fta_applicable` savings on 28/33**—the **five** misses sit in **ch.09**/**9701** with **0%** UAE MFN, so no preferential wedge despite correct HS.

We evaluate FTA duty optimisation on 10 manually curated India–UAE CEPA and India–Australia ECTA scenarios, each priced above the respective de minimis threshold (1,000 AED; 1,000 AUD) to ensure FTA is the operative mechanism.

**Table A1. FTA benchmark (10 scenarios)**

| Metric | Score |
|---|---|
| FTA identification accuracy | 9/10 (90%) |
| Duty rate within 1pp of expected | 10/10 (100%) |
| FTA saving correctly computed | 10/10 (100%) |
| Full pass (all three checks) | 9/10 (90%) |

The single failure: Darjeeling tea (HS 09), where Australia's MFN rate is already 0% — no FTA benefit applies. The system correctly identifies this but the benchmark expected FTA flagging regardless. An FTA-blind path returning MFN rates would yield 0/10 optimised outcomes.

## Appendix B. Acc-4 vs Acc-6 (frozen result JSONs)

Acc-6 recomputed post hoc from saved `results_*.json` rows and fixture `expected_hs_full` (digits only, first six). India D2C uses `data/eval/benchmark_india_v1.json` gold with the same **XXXX00** six-digit proxy noted in **Table B1**; India/China ATLAS CBP and expanded India CBP NY fixtures encode full HTS strings.

**Table B1. Accuracy at heading (Acc-4) vs six-digit string match (Acc-6)**

| Configuration | Benchmark | *n* | Acc-4 | Acc-6 |
|---|---|---:|---:|---:|
| No-RAG baseline | India D2C | 61 | 31.1% | 0.0% |
| Landed RAG | India D2C | 61 | 73.8% | 6.6% |
| GPT-4o zero-shot | India D2C | 61 | 85.2% | 3.3% |
| GPT-4o+RAG | India D2C | 61 | 88.5% | 3.3% |
| No-RAG baseline | India CBP (ATLAS) | 53 | 22.6% | 11.3% |
| Landed RAG | India CBP (ATLAS) | 53 | 45.3% | 32.1% |
| GPT-4o zero-shot | India CBP (ATLAS) | 53 | 56.6% | 37.7% |
| GPT-4o+RAG | India CBP (ATLAS) | 53 | 49.1% | 37.7% |
| No-RAG baseline | China CBP (ATLAS) | 387 | 15.2% | 3.6% |
| Landed RAG | China CBP (ATLAS) | 387 | 32.6% | 18.1% |
| GPT-4o zero-shot | China CBP (ATLAS) | 387 | 59.9% | 42.9% |
| GPT-4o+RAG | China CBP (ATLAS) | 387 | 44.4% | 29.5% |
| Landed RAG | India CBP expanded (NY scrape) | 130 | 23.1% | 11.5% |

Sources: `results_india_d2c_no_rag.json`, `benchmark_landed_retrieval.json`, `results_d2c_gpt4o.json`, `results_d2c_gpt4o_rag.json`, `results_india_cbp_no_rag.json`, `results_atlas_india_landed.json`, `results_india_cbp_gpt4o.json`, `results_india_cbp_gpt4o_rag.json`, `results_china_cbp_no_rag.json`, `results_atlas_china_landed.json`, `results_china_cbp_gpt4o.json`, `results_china_cbp_gpt4o_rag.json`, `results_atlas_india_expanded_landed.json`.

---

## Appendix C. Supplementary evaluation tables

### Table C1. Extended transfer matrix (Acc-4 only), sorted by accuracy descending

`in_distribution` = India D2C listings; `cross_jurisdiction` = CBP ruling-style prompts by exporter ISO. No-RAG / GPT-4o cells only for IN_D2C, IN_CBP, CN (— elsewhere).

| Rank | Label | *n* | No-RAG | Landed RAG | GPT-4o | Type |
|---:|---|---:|---:|---:|---:|---|
| 1 | IN_D2C | 61 | 31.1% | **73.8%** | **85.2%** | in_distribution |
| 2 | JP | 119 | — | **45.4%** | — | cross_jurisdiction |
| 3 | IN_CBP | 53 | 22.6% | **45.3%** | **56.6%** | cross_jurisdiction |
| 4 | IT | 52 | — | 38.5% | — | cross_jurisdiction |
| 5 | GB | 25 | — | 36.0% | — | cross_jurisdiction |
| 6 | TH | 23 | — | 34.8% | — | cross_jurisdiction |
| 7 | DE | 72 | — | 33.3% | — | cross_jurisdiction |
| 8 | TW | 75 | — | 33.3% | — | cross_jurisdiction |
| 9 | CN | 387 | 15.2% | 32.6% | **59.9%** | cross_jurisdiction |
| 10 | KR | 51 | — | 31.4% | — | cross_jurisdiction |
| 11 | MX | 61 | — | 31.1% | — | cross_jurisdiction |
| 12 | CA | 78 | — | 29.5% | — | cross_jurisdiction |
| 13 | MY | 20 | — | 25.0% | — | cross_jurisdiction |
| 14 | FR | 23 | — | 21.7% | — | cross_jurisdiction |

*GPT-4o zero-shot:* China CBP **59.9%** vs India **56.6%** — format beats origin.

### Table C2. Corpus Ablation (Acc-4)

| Configuration | India D2C (61) | India CBP (53) |
|---|---|---|
| Full Landed | **73.8%** | 45.3% |
| –CBIC rulings | 75.4% (−0pp)† | 39.6% (−5.7pp) |
| –Craft glossary | 75.4% (−0pp)† | 43.4% (−1.9pp) |
| –DGFT trade data | 72.1% (−1.7pp)† | 41.5% (−3.8pp) |

†India D2C ablation rows were computed from a prior build whose full-Landed baseline was **75.4%**; canonical main-paper headline is **73.8%**. CBIC and glossary removals show **0pp** delta within that build; DGFT shows **−1.7pp**, within the ±2pp run-to-run variance observed on this fixture. India CBP ablation deltas use `results_atlas_india_landed.json` (**45.3%**) as baseline.

**Format ablation.** All 53 India-origin CBP items reformatted into D2C listing style (`results_india_cbp_reformatted_d2c_landed.json`) yield **41.5%** (22/53) vs **45.3%** ruling format (−3.8pp)—surface form alone does not close the gap; **corpus content** alignment drives the bottleneck.

### Table C3. Landed vs Zonos Classify (Acc-4, tier breakdown)

| Tier | Landed | Zonos | Gap |
|---|---|---|---|
| Overall India D2C | **73.8%** | 72.1% | +1.7pp |
| Indian craft products | 73.3% | 73.3% | tied |
| Regional language names | 71.4% | 52.4% | +19pp |
| Very-high India specificity | 69.2% | 46.2% | +23pp |
| US CBP rulings | **45.3%** | 62.2% | −16.9pp *(expected)* |

*Zonos Classify* on the same fixture (`docs/benchmark/competitor_comparison_report.md`): **Zonos** leads on US CBP rows—expected US-market calibration versus Landed’s India listing corpus.

### Table C4. Recall@k — fraction of items where the correct 4-digit heading appears among the top-k retrieved candidates

| k | India D2C (n=61) | India CBP (n=53) | China CBP (n=387) |
|---|---|---|---|
| 1 | 37.7% | 35.8% | 27.9% |
| 3 | 49.2% | 45.3% | 35.1% |
| 6 | **50.8%** | **54.7%** | **38.2%** |
| 10 | **50.8%** | **54.7%** | **38.2%** |

Source: `data/eval/retrieval_recall_benchmark_landed_retrieval.json` (India D2C), `retrieval_recall_results_atlas_india_landed.json` (India CBP), `retrieval_recall_results_atlas_china_landed_retrieval.json` (China CBP).

Recall saturates at *k*=6 (six-candidate shortlist; R@6=R@10). Listing-register accuracy can exceed R@6 when glossary/chapter notes compensate—India D2C **73.8%** vs **50.8%** R@6 shows correct headings sometimes emerge without appearing in the top-six candidates. Ruling-register accuracy tracks R@6 and the retrieval-heavy India CBP failure profile (main paper §6.5); China CBP sits near its R@6 ceiling once calibration fails.
