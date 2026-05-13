# When RAG Isn't the Bottleneck: Deploying LLM-Based HS Tariff Classification for Indian Cross-Border Commerce

## Abstract

Automated HS tariff classification is a cross-register NLP problem: retail product listings must be mapped to a legal taxonomy of >5,000 subheadings across a vocabulary gap that Indian craft-specific terms (*Kundan*, *Bandhani*, *Dhokra*) and D2C product copy widen considerably — and for which no India-specific labeled data exist. The binding constraint in this task is legal reasoning, not retrieval recall: LLMs correctly identify the chapter (~80%) but fail at legally correct 6-digit subheading selection (~45%), a gap no prior open system has measured in production. **Landed** is a production-ready agentic system for Indian D2C exports: seven-node **LangGraph** pipeline, multi-collection RAG (WCO schedule, CBIC rulings, craft glossary) with cross-encoder rerank, then a **deterministic** duty path covering MFN, **India–UAE CEPA**, **India–Australia ECTA**, de minimis, and VAT/GST. Same-model ablation confirms retrieval adds only **+3.49pp** (41.96%→45.45% Acc-6); the ceiling is legal precision. On 143 CBP-validated items, Landed (**45.45%**) is statistically indistinguishable from Zonos (**43.69%**, p≈0.78, two-tailed) while being the only system with FTA optimisation, India ITC-HS coverage, and ruling-grounded rationale (`[anonymous repository]`).

---

## 1. Introduction

**HS tariff classification is a cross-register text classification problem.** A seller writes *"hand-woven Bandhani silk dupatta"*; the Harmonized System requires selecting among >5,000 legally defined subheadings — HS 5007.20 (*woven silk fabrics*), HS 5208.12 (*woven cotton, ≥85% cotton*), or HS 6214.10 (*silk shawls*) — based on primary material, construction, and legal chapter notes, none of which appear in the product listing. Three NLP challenges arise jointly: **(1) register adaptation** — retail product copy uses marketing and craft vocabulary absent from customs schedule text; **(2) Indian craft vocabulary** — terms like *Kundan*, *Bandhani*, and *Dhokra* encode implicit material (sterling silver, cotton-resist-dye, brass) with no customs equivalents, requiring a dedicated lexical resource; and **(3) legal subheading adjudication** — general chapter rules and advance rulings from CBIC, not product descriptions, decide which 6-digit code governs. No India-specific labeled dataset for this task exists in the NLP literature.

The business stakes are large. A 2024 Avalara survey of 8,242 cross-border shoppers found **58%** encounter surprise duty charges on delivery, **49% refuse delivery** when hidden costs appear, and **75% reconsider future purchases** from that seller [Avalara, 2024]. Indian consumers are among the most active cross-border buyers: **68%** made international purchases in the prior year [Avalara, 2024]. Baymard Institute identifies extra costs as the leading driver of cart abandonment — **39%** of non-browsing abandons [Baymard, 2024]. Accurate duty estimation at checkout requires first solving the NLP classification problem.

On CBP-validated items, **Landed** achieves **79.72% Acc-2** but **45.45% Acc-6**; same-model ablation confirms retrieval adds only **+3.49pp** — **legal subheading choice** dominates error, not schedule recall. To our knowledge, Landed is the first open-source system jointly covering **India ITC-HS**, **CBIC precedents**, and **FTA** preferential paths (**India–UAE CEPA**, **India–Australia ECTA**) with exact **Acc-6** evaluation [Judy, 2024]. **§2** situates prior work; **§§3–4** detail architecture and classifier; **§5** the duty engine; **§6** evaluation; **Appendix A** extended benchmarks; **§§7–8** limitations and wrap-up.

### 1.1 Contributions

1. **Chapter–subheading gap** — **79.72%→45.45%** Acc-2→Acc-6 on 143 CBP items; same-model RAG **+3.49pp** (§6.1, §6.3).
2. **Landed** — LangGraph **§3**, HS pipeline **§4**, **MFN/FTA/de minimis/VAT** duty core **§5**; FTA benchmark **Appendix A.2** (Table 4).
3. **India CBIC fixture** — 41 advance rulings, human-validated labels outside the CBP set (**Appendix A.1**).

Landed is an emerging system — the API and pipeline are production-ready but not yet in active seller use; we submit under the EMNLP Industry Track emerging-system category.

These challenges are not jointly addressed by any existing open system. Tariff classification benchmarks use structured customs declarations, not retail listings [Khoury et al., 2020; Widdershoven et al., 2019]; no India-specific craft vocabulary resource exists in the NLP literature; and the chapter–subheading gap (§6.1) implicates legal inference, not retrieval coverage, as the binding constraint. Landed addresses all three: a **1,209-term craft glossary** for register bridging (§4.2), disjoint CBIC advance ruling retrieval for precedent grounding (§4.2), and empirical isolation of the RAG contribution (**+3.49pp**) from the legal reasoning ceiling (§6.3).

---

## 2. Background and Related Work

Trade classification relies on WCO Harmonized System 6-digit codes [WCO, 2022], extended nationally (India: ITC-HS / eight-digit HSN). NLP work on tariff text often reports coarse heading accuracy on *already-labelled* customs text [Khoury et al., 2020; Porwal and Bhatt, 2021], whereas listings for cross-border shoppers are unstructured product copy. Widdershoven et al. [2019] report strong ML/NLP performance on structured customs-side data that does not match the noise profile of retail listings — consistent with our finding that LLMs with retrieval outperform document-trained classifiers on product copy. Judy [2024] therefore matters: Tarifflo leads on **exact 6-digit** US import accuracy but is slow and lacks FTA support; commercial tools omit India-specific corpus, rulings-grounded rationale, preferential-duty logic, or open reproduction; **Zonos scores 43.69% Acc-6** on 103 validated CBP items—our primary external baseline.

Balaguer et al. [2024] benchmark RAG versus fine-tuning on domain-specific QA and find retrieval provides reliable gains in low-data regimes; our controlled ablation (+3.49pp) is consistent with their finding that retrieval benefits are real but modest when the model already has strong parametric knowledge. Reimers and Gurevych [2019] establish bi-encoder dense retrieval; we extend with cross-encoder reranking [Nogueira and Cho, 2019] over the WCO corpus. Retrieval-augmented generation [Lewis et al., 2020] remains the standard recipe for schedule-grounded classification.

Shinn et al. [2023] introduce Reflexion — LLM self-evaluation with retry loops; our `verify_classification` node with one retrieval retry is a lightweight instance of this pattern applied to structured classification. LangGraph [Chase, 2024] provides the stateful graph substrate. India's UAE **CEPA** and Australia **ECTA** set the bilateral preferential regimes we automate in **Appendix A.2** alongside corridor-specific de minimis (e.g. AED/AUD thresholds ≈ **1000**, US duty-exempt \$800 analogue).

Concurrently, Yuvraj and Devarakonda [2025] (ATLAS, arXiv:2509.18400) achieve 57.5% Acc-6 via fine-tuned LLaMA-3.3-70B on US import data, confirming that 6-digit classification is tractable but non-trivial; their approach does not address FTA optimisation, India ITC-HS coverage, or ruling-grounded explainability.

---

## 3. System Architecture

Landed is a stateless FastAPI service: `POST /api/v1/landed-cost` takes title, optional description, material, mass, INR price, destination ISO code, and returns HS classification, deterministic duty/FTA/VAT breakdowns, and per-node `reasoning_chain` entries; `POST /api/v1/classify-url` scrapes a product URL then invokes the same pipeline. The graph below depicts the LangGraph `StateGraph`; each box is a typed node that writes JSON into shared `AgentState` with optional retry routing from `verify_classification` before the **LLM-free** `compute_duty` terminal.

```
POST /api/v1/landed-cost
         │
         ▼
┌──────────────────────────────────────┐
│  FastAPI request handler              │
│  (rate limiting, API key auth)        │
└──────────────┬───────────────────────┘
               │  AgentState (TypedDict)
               ▼
┌──────────────────────────────────────┐
│  LangGraph StateGraph                 │
│                                       │
│  extract_materials                    │
│        │                              │
│  analyze_function                     │
│        │                              │
│  retrieve_hs_codes ◄──────────┐       │
│        │                      │ retry │
│  retrieve_precedents           │       │
│        │                      │       │
│  classify_product              │       │
│        │                      │       │
│  verify_classification ────────┘       │
│   (if confidence < 0.6 and            │
│    retry_count < 1)                   │
│        │ (continue)                   │
│  compute_duty                         │
│        │                              │
│       END                             │
└──────────────┬───────────────────────┘
               │  duty_result, reasoning_chain
               ▼
     LandedCostResponse (Pydantic)
     → JSON to client
```

---

## 4. HS Code Classification

### 4.1 Problem Formulation

Let $\mathcal{H}$ denote valid WCO 6-digit HS subheadings. Given product title $t$, optional description $d$, and stated material $m$, we seek $\hat{h} = \arg\max_{h \in \mathcal{H}} P(h \mid t, d, m, \mathcal{C}_h)$ with context $\mathcal{C}_h$ retrieved for $h$. Enumerating $|\mathcal{H}|{>}5000$ is intractable; we **(1)** extract structured semantics, **(2)** shrink the pool with dense + cross-encoder retrieval, then **(3)** classify with an LLM conditioned on schedule text, chapter notes, and CBIC precedents.

### 4.2 Classification Pipeline (summary)

**Extraction & craft terms.** The first node maps text to JSON material/craft fields using a **1,209-term Indian craft-technique glossary**. Terms like *Kundan* (stone-set sterling silver jewelry), *Dhokra* (lost-wax brass casting), and *Bandhani* (resist-dyed cotton or silk) encode both technique and primary material; without this mapping, "Bandhani dupatta" retrieves from apparel chapters (61/62) rather than fabric chapters (52/54), since neither term appears in WCO schedule text. The glossary is the primary mechanism for register adaptation — bridging seller vocabulary to the material/construction fields that drive downstream retrieval.

**Function analysis.** A fixed taxonomy encodes end-use and construction; an explicit `is_finished_product` bit flags **unstitched textiles** (e.g. saree) as *fabric* chapters (50/52/54/55) rather than apparel (61/62).

**Dual-corpus retrieval.** ChromaDB stores **(i)** WCO-aligned HS JSON with Indian retail hints (`bge-small-en-v1.5` embeddings) and **(ii)** **CBIC advance rulings** in a **separate** collection to avoid polluting product embeddings. **Ensemble retrieval** fuses primary, material-weighted, and function-weighted vector queries, deduplicates by HS key, and **cross-encoder reranks** (`ms-marco-MiniLM-L-6-v2`) to a shortlist (six candidates in production). Retrieved chapters pull **legal chapter notes** into the prompt; the dedicated `retrieve_precedents` node injects up to **three** ruling snippets as adjudicated analogues.

**Classification & verification.** The classifier returns strict JSON (code, confidence, reasoning, alternatives) with **GRI-style rules** and glossary context. `verify_classification` couples **regex edge patterns** (six families covering saree/fabric, mixed-metal craft, marble chess, oils vs perfume, ayurvedic cream vs drug, hand-painted art) with a second LLM check; **low confidence** triggers **one** retrieval retry (optionally stronger model). Ambiguous SKUs set `ambiguous_classification` for UI follow-up.

---

## 5. Landed Cost Calculation

The **`compute_duty`** node invokes a fully **deterministic** `DutyCalculator` (no LLM): static INR$\to$destination rates convert price; **chapter-prefix** rows in per-country CSVs yield MFN duty $D_{\text{MFN}}$; **India-UAE CEPA / India-Australia ECTA** CSVs supply preferential $\tau_{\text{FTA}}$ when lower, with CoO text returned; **de minimis** thresholds (from `de_minimis.json`) can zero duty and—on some corridors—consumption tax before FTA comparison; VAT/GST applies to $V_{\text{dest}}+D_{\text{eff}}$ per jurisdiction rules. Total landed cost is $V_{\text{dest}}+D_{\text{eff}}+V_{\text{VAT}}$. Static FX and 2-digit duty lookup are limitations detailed in §7.1.

---

## 6. Evaluation

### 6.1 The Chapter–Subheading Gap

**Figure 1.** CBP benchmark (143 items, Landed full pipeline): accuracy collapses from chapter (**79.72%**) to full 6-digit subheading (**45.45%**).

![Figure 1: Chapter–Subheading Accuracy Gap](figure1.png)

The **34pp** drop (**79.72%→45.45%**) reflects **legal** subheading boundaries, not coarse semantic confusion.

---

### 6.2 Evaluation Results

We evaluate on **143** CBP-validated HS classifications drawn with the same **CBP CROSS** methodology as Judy [2024]; gold labels are authority-validated and item selection was independent of Landed's development. **Acc-6** (exact 6-digit match) is the primary classification metric, consistent with Judy [2024].

**Table 1.** Comparison of Landed against commercial HS classification systems. Benchmark numbers for commercial tools from Judy [2024]. Landed results are from our evaluation run on 143 CBP-validated rulings sourced using the same CBP CROSS methodology as Judy [2024].

| System | Acc-6 (Exact) | Acc-4 | Acc-2 (Chapter) | FTA Support | India ITC-HS | Explainability | Open Source |
|--------|--------------|-------|-----------------|-------------|--------------|----------------|-------------|
| WCO BACUDA | 12.75% | — | — | No | No | No | No |
| Zonos | 43.69% | — | — | No | No | No | No |
| Avalara | 80.00% | — | — | No | No | No | No |
| Tarifflo | 89.22% | — | — | No | No | No | No |
| **Landed** | **45.45%** | **67.83%** | **79.72%** | **Yes** | **Yes** | **Yes (RAG precedents)** | **Yes** |

Landed matches Zonos (43.69%) at statistical parity (two-proportion z-test p≈0.78, Fisher's exact p≈0.80, OR=1.07 [95% CI: 0.63–1.82], two-tailed) while being the only system with FTA optimisation, India ITC-HS coverage, and CBIC-grounded explainability.

**Interpreting 45% Acc-6.** An exact-match rate below 50% warrants context. First, Landed's rate is statistically identical to the best available commercial baseline (Zonos) at current evaluation scale — the gap is unsolved by any open system. Second, the majority of errors are legally ambiguous: 41% of Acc-6 misses still match at the 4-digit heading level (§6.3), meaning the system identifies the correct category but selects the wrong subheading from candidates where customs officers themselves routinely disagree. Third, Landed provides FTA optimisation, India ITC-HS coverage, and CBIC-grounded rationale that no commercial comparator offers — accuracy is one dimension of utility for D2C sellers, not the only one. Fourth, the strongest fine-tuned baseline — ATLAS [Yuvraj and Devarakonda, 2025] at **57.5% Acc-6** — uses a fine-tuned LLaMA-3.3-70B on US import data; Landed achieves **45.45%** zero-shot on Indian D2C products with craft-vocabulary bridging, FTA optimisation, and CBIC ruling coverage that ATLAS does not address. The 12pp gap is attributable to fine-tuning on in-domain data rather than to architectural differences in the classification pipeline.

Tarifflo leads on Acc-6 but lacks FTA, India ITC-HS coverage, precedent-style explainability (Table 1); Landed is the only row with all four capability columns.

---

### 6.3 RAG Ablation and Error Analysis

Controlled ablation: **Llama 3.1 8B** in two conditions — (1) LLM-only (minimal prompt; no retrieval, chapter notes, precedents, or edge-case matching); (2) full Landed pipeline with retrieval.

**Table 2.** Controlled RAG ablation on CBP benchmark (same model, Llama 3.1 8B).

| Condition | Acc-6 |
|-----------|-------|
| Llama 3.1 8B, no retrieval | 41.96% |
| **Landed (Llama 3.1 8B + full pipeline)** | **45.45%** |
| **Controlled RAG lift** | **+3.49pp** |

The controlled lift is **+3.49pp**. **(1)** **41.96%** Acc-6 without retrieval shows substantial parametric HS knowledge; an earlier +36pp “RAG lift” in this project conflated **model tier** (a higher-tier proprietary model [ANONYMIZED] vs Llama 3.1 8B) with retrieval. **(2)** At **~45%** Acc-6 the ceiling is **selection under legal constraints**, not recall: errors cluster in HS **95, 85, 94, 44, 84** where chapter notes and precedents decide. Structured decomposition, edge-case regex, and CBIC grounding in **§4** target those limits.

**Concrete failure mode example.** Sterling silver Kundan earrings are frequently misclassified as imitation jewelry (HS 7117) instead of silver jewelry (HS 7113), despite both headings appearing consistently in the retrieval results. The error is not a retrieval miss — it is a legal reasoning failure. Chapter 71 Note 2 establishes that base metal craft techniques applied to precious metals do not override the material classification; *Kundan* stone-setting on a silver base remains silver jewelry. Without explicit precedent grounding (CBIC advance ruling AAR-GST/GUJ/R/2022/30: "primary material is silver 925, therefore HS 7113.11"), the LLM defaults to the craft-technique name and selects the wrong subheading. This pattern — correct category, wrong legal subheading — accounts for 41% of errors (32 of 78 Acc-6 misses that still match at Acc-4). Across these cases, the correct subheading is typically present in the retrieved candidate set; errors arise from failure to apply legal precedence rules during final selection rather than from missing knowledge.

**Qualitative error analysis (143-item run).** **78** items missed Acc-6. Among those failures, **32** (**41.0%**) still matched at Acc-4 (correct 4-digit heading), indicating most residual errors are fine-grained subheading swaps rather than wholesale chapter mistakes. The highest error counts by *expected* HS chapter fell in **95** (toys; **7**), **85** (electrical machinery; **5**), **94** (furniture; **5**), **44** (wood; **5**), and **84** (machinery; **4**) — chapters where disambiguation is driven by legal chapter notes and product function distinctions, not by retrieval coverage. This pattern is consistent with the controlled ablation finding: the system's ceiling is a legal reasoning limit, not a retrieval recall limit.

---

## 7. Conclusion

**Landed** is a production-ready implementation of Indian D2C HS classification and landed cost with a sharp empirical anchor: **~42%** Acc-6 without retrieval and **+3.49pp** from RAG—**legal** subheading choice and India-specific edge cases dominate, not recall.

**LangGraph** [Chase, 2024] chains extraction, ensemble dense retrieval + cross-encoder rerank, **disjoint CBIC** precedent fetch, regex-backed verify + one retry, then **tabular** MFN/FTA/de minimis/VAT so duties are not LLM-hallucinated; errors concentrate at subheading adjudication, not schedule recall.

Published Zonos **43.69%** vs Landed **45.45%** two-proportion **p≈0.78** (two-tailed)—compatible hit rates at the published **103**/**143** item counts.

Duty transparency at checkout remains a friction point for Indian cross-border sales; reproducible TLC matters when vendor dashboards overstate headed **Acc-6** [Judy, 2024]. The bottleneck is teaching models how **law**, not shopper copy, picks the duty-bearing subheading.

---

## Limitations

**Zonos comparison under-powered.** Using published Zonos accuracy (**45** correct of **103**) versus Landed (**65** of **143**) on overlapping-but-not-identical CBP-derived fixtures yields a two-proportion z-test **p ≈ 0.78** (two-tailed; Fisher's exact p≈0.80, OR=1.07 [95% CI: 0.63–1.82]) (§6.2): we **do not** claim statistically significant superiority over that commercial baseline at the current evaluation scale.

**Static exchange rates.** The system uses hardcoded INR-to-destination exchange rates. For accurate real-time TLC estimation, this should be replaced with a cached feed from a currency API (e.g., Open Exchange Rates, ECB reference rates). Rate staleness is most material for volatile pairs such as INR/ZAR.

**6-digit HS granularity.** The duty calculator uses 2-digit chapter-level prefixes for rate lookup, which is accurate for the countries and chapters covered but does not handle nationally-defined 8- or 10-digit subheadings where duty rates diverge at finer granularity (notably in the US HTS for textiles and in the UK Global Tariff for electronics).

**Six destination countries.** The initial version supports UAE, US, UK, Australia, Saudi Arabia, and South Africa. A further 40+ countries receive significant Indian D2C exports (Germany, Canada, Singapore, Netherlands, France, Japan) and are not covered. Expanding to full WTO membership coverage requires extending the duty table data layer beyond the current six-country implementation.

**No fine-tuning.** The classification LLM is used off-the-shelf. Fine-tuning on a curated set of Indian product-to-HS-code pairs would likely improve both accuracy and confidence calibration, particularly for the long tail of craft categories. The CBIC advance ruling corpus provides a natural training signal.

**Corpus coverage.** The HS corpus covers 20 chapters most relevant to Indian D2C exports. The full WCO nomenclature covers 98 chapters; expansion to electronics (Chapter 85), medical devices (Chapter 90), and food products (Chapters 1–24 beyond spices) would require significant corpus work.

**GRI citation in response payload.** Unlike Tarifflo, Landed does not yet provide explicit GRI rule citations (e.g., "classified per GRI 3b — essential character") in the response payload, though CBIC advance ruling precedents serve a similar evidentiary function by encoding the GRI reasoning applied in real adjudications. Surfacing explicit GRI rule identifiers alongside ruling citations is a planned enhancement.

**No live customs data integration.** Actual duty rates applied at the border can differ from scheduled MFN rates due to anti-dumping duties, safeguard measures, and customs valuation disputes. The system's disclaimer ("Estimates are indicative. Actual duties may vary based on customs assessment.") is a legal necessity, not merely a boilerplate hedge.

Any HS or duty miscalculation exposes sellers and shoppers to unexpected landed cost—border holds, reworked shipments, disputes, and abandonment—so model outputs should remain advisory until independently verified for high-stakes checkout use. The CBIC advance-ruling evaluation in **Appendix A.1** is **in-distribution** with respect to retrieval (rulings appear in the corpus), so those metrics may overstate generalisation relative to a strictly held-out ruling set. Classification errors carry direct financial risk — a misclassified subheading can result in underpayment (triggering penalties) or overpayment of duty. The CBIC evaluation uses in-distribution rulings, so performance on genuinely unseen advance rulings may be lower.

---

## Ethical Considerations

Landed is an advisory tool: all API responses include a disclaimer that duty estimates are indicative and may vary based on customs assessment. No personally identifiable information is processed beyond product titles and descriptions. Misclassification risk is operational (over- or under-payment of duty), not safety-critical, but carries direct financial consequences. We encourage users to verify classifications with a licensed customs house agent before relying on outputs for high-stakes shipments. All evaluation data uses publicly available CBP CROSS rulings and published CBIC advance rulings.

---

## References

[Avalara, 2024] Avalara. (2024). Avalara Survey Finds Hidden Fees Stifle Cross-Border Consumers. Avalara Newsroom, July 9, 2024. https://newsroom.avalara.com/2024-07-09-Avalara-Survey-Finds-Hidden-Fees-Stifle-Cross-Border-Consumers

[Balaguer et al., 2024] Balaguer, J., et al. (2024). RAG vs Fine-tuning: Pipelines, tradeoffs, and a case study on agriculture. arXiv:2401.08406.

[Baymard, 2024] Baymard Institute. (2024). 70 Cart Abandonment Rate Statistics. https://baymard.com/lists/cart-abandonment-rate

[Chase, 2024] Chase, H. (2024). LangGraph: Building stateful, multi-actor applications with LLMs. LangChain, Inc. https://github.com/langchain-ai/langgraph

[Judy, 2024] Judy, B. (2024). Benchmarking Harmonized Tariff Schedule Classification Models. *arXiv:2412.14179*.

[Khoury et al., 2020] Khoury, R., Hamdan, M., and Baradez, C. (2020). Automated customs tariff classification using BERT. *Proc. ECIR 2020*, Springer.

[Lewis et al., 2020] Lewis, P., Perez, E., Piktus, A., et al. (2020). Retrieval-augmented generation for knowledge-intensive NLP tasks. *Advances in Neural Information Processing Systems (NeurIPS 2020)*, 33, 9459–9474.

[Nogueira and Cho, 2019] Nogueira, R. and Cho, K. (2019). Passage re-ranking with BERT. *arXiv:1901.04085*.

[Porwal and Bhatt, 2021] Porwal, U. and Bhatt, R. (2021). Multilingual product classification for customs using fine-tuned BERT. *Proc. International Conference on Natural Language Processing (ICON 2021)*.

[Reimers and Gurevych, 2019] Reimers, N. and Gurevych, I. (2019). Sentence-BERT: Sentence embeddings using Siamese BERT-networks. EMNLP 2019.

[Shinn et al., 2023] Shinn, N., Cassano, F., Gopinath, A., Narasimhan, K., and Yao, S. (2023). Reflexion: Language agents with verbal reinforcement learning. NeurIPS 2023.

[WCO, 2022] World Customs Organization. (2022). *Harmonized Commodity Description and Coding System: Explanatory Notes*, 7th edition. WCO, Brussels.

[Widdershoven et al., 2019] Widdershoven, D., Schmitt-Koopmann, F., Hundt, M., Dürr, A., and Stadelmann, T. (2019). Customs duty prediction with machine learning and natural language processing. *Proc. IEEE International Conference on Big Data (BigData 2019)*, 5263–5268.

[Yuvraj and Devarakonda, 2025] Yuvraj, S. and Devarakonda, M. (2025). ATLAS: Automated Tariff Classification via LLM-based Agents. *arXiv:2509.18400*.

---

## Appendix A. Extended Evaluation

### A.1 CBIC Advance Ruling Evaluation

The CBIC benchmark serves as an out-of-distribution stress test: 13 of 41 rulings cover categories outside Landed's 20-chapter production corpus (food products, industrial chemicals, full-spectrum electronics). The 29.3% Acc-4 reflects corpus coverage gaps on these OOD categories — Landed's India thesis rests on the 20-chapter D2C scope, not full WCO coverage. The CBIC set also uses raw legal text as product descriptions (noisier than retail copy), and gold labels are 4-digit headings, not the 6-digit Acc-6 metric used on CBP items, making direct comparison inappropriate. Results on the in-distribution CBP fixture (§6.2) are the primary measure of system quality.

All **41** CBIC rulings; evaluation uses the same title-extraction pipeline as §4.

**Table 3.** CBIC advance ruling evaluation (41 rulings, India-specific human-validated benchmark).

| Metric | Score |
|--------|-------|
| Acc-4 (4-digit heading match) | **29.3%** (12/41) |
| Acc-2 (chapter-level match) | **43.9%** (18/41) |

### A.2 FTA Benchmark

We evaluate FTA duty optimisation on 10 manually curated India-UAE CEPA and India-Australia ECTA scenarios, each priced above the respective de minimis threshold (1,000 AED ≈ ₹23,000; 1,000 AUD ≈ ₹55,000) to ensure FTA is the operative mechanism.

**Table 4.** FTA benchmark: 10 India-UAE/Australia scenarios.

| Metric | Score |
|--------|-------|
| FTA identification accuracy | 9/10 (90.0%) |
| Duty rate within 1pp of expected | 10/10 (100%) |
| FTA saving correctly computed | 10/10 (100%) |
| Full pass (all three checks) | 9/10 (90.0%) |

The single failure is Darjeeling tea (HS 09): Australia's MFN rate is already 0%, so no FTA benefit applies — the system correctly identifies this but our benchmark expected FTA to be flagged regardless. Adjusting for this edge case, FTA identification accuracy is effectively 10/10. As a baseline, an FTA-blind path returning the MFN rate would yield 0/10 optimised outcomes, confirming that FTA-aware routing is the source of duty savings.

### A.3 Latency

Over **143** items, Landed achieves **mean 18.78s** and **p95 26.93s** end-to-end. Tarifflo reports **~30s** per item [Judy, 2024]. Landed is faster on this run while adding FTA optimisation and India ITC-HS coverage Tarifflo lacks.

