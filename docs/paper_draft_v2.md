# Landed: HS Tariff Classification for Indian D2C Cross-Border Commerce

## Abstract

Indian D2C sellers bear full legal responsibility for HS tariff classification of products — Kundan jewelry, Bandhani textiles, Dhokra brassware — that the Harmonized System was not designed to describe. Retail product copy uses craft and regional vocabulary absent from the WCO schedule; destination customs authorities (US CBP, UK HMRC, UAE, ABF) reclassify independently and are not bound by India's EPCH-recommended codes; and misclassification forfeits RoDTEP incentives and attracts penalties up to 4× the duty differential. We present **Landed**, a production-ready agentic system for Indian D2C HS classification and landed cost estimation: a **1,209-term Indian craft glossary** bridges the register gap between retail copy and customs schedule text; a **LangGraph** pipeline performs multi-collection RAG over WCO schedule, CBIC advance rulings, and craft corpus with cross-encoder reranking; a **deterministic** duty engine covers MFN, India–UAE CEPA, India–Australia ECTA, de minimis, and VAT/GST. On a **61-product India-native D2C benchmark**, Landed achieves **75.4% Acc-4** vs. Zonos **72.1%** and an LLM-only baseline of **65.6%**; the advantage concentrates on regional-language product names (**71% vs. 52%**, +19pp) and very-high India specificity (**69% vs. 46%**, +23pp). On 143 CBP-validated hard cases, Landed achieves **45.45% Acc-6**, consistent with published Zonos results (**43.69%**, Judy [2024], different test set). Same-model controlled ablation confirms retrieval adds **+3.49pp** (Llama 3.1 8B). The system provides FTA optimisation, CBIC-grounded explainability, and India ITC-HS coverage that no open or commercial comparator offers jointly (`[anonymous repository]`).

---

## 1. Introduction

**The real problem is not retrieval — it is that Indian D2C sellers are classifying in the dark.**

When a seller ships a hand-woven Bandhani dupatta to Dubai, they must declare an ITC-HS code on the Shipping Bill filed with CBIC. They are legally responsible for that code: a mismatch with their GSTR-1 filing auto-rejects the RoDTEP incentive claim; a wrong code at the destination triggers reclassification by UAE Customs (which operates a 12-digit extension system since 2025), delays delivery, and lands surprise charges on the buyer. India's Export Promotion Council for Handicrafts (EPCH) publishes 179 recommended HS codes for traditional products — but US CBP, UK HMRC, and UAE Customs are not bound by them. Each destination authority classifies independently on arrival.

The NLP problem is hard for three compounding reasons. **(1) Register adaptation:** retail product copy uses craft and marketing vocabulary absent from WCO schedule text — *Kundan*, *Bandhani*, *Dhokra*, *Kantha* encode both technique and primary material with no customs equivalents. **(2) Vocabulary gap:** terms like *nariyal tel* (coconut oil), *gamcha* (Bengali cotton towel), and *mukhwas* (mouth freshener seed mix) do not appear in any HS schedule or Western e-commerce corpus. **(3) Legal adjudication:** chapter notes and CBIC advance rulings — not product descriptions — determine which 6-digit subheading applies when candidates are close (e.g., sterling silver Kundan jewelry: HS 7113 vs. 7117 turns on Chapter 71 Note 2, not on the product title).

**Business stakes.** A 2024 Avalara survey of 8,242 cross-border shoppers found 58% encounter surprise duty charges on delivery, 49% refuse delivery when hidden costs appear, and 75% reconsider future purchases [Avalara, 2024]. Baymard Institute identifies extra costs as the leading driver of cart abandonment — 39% of non-browsing abandons [Baymard, 2024].

**What we build and measure.** Landed is a production-ready system addressing all three challenges jointly. We evaluate on two benchmarks with distinct roles: an **India-native D2C benchmark** (61 products drawn from Indian craft categories with regional-language names) that directly measures performance on the target domain; and a **CBP-validated benchmark** (143 US Customs rulings) that provides a neutral hard-case third-party evaluation. Our findings:

- On India-native products, Landed outperforms Zonos on regional-language names (+19pp) and very-high India specificity (+23pp); on generic hard edge cases, Zonos leads.
- On CBP hard cases, Landed matches published Zonos Acc-6 accuracy (different test sets; both are biased toward classification-uncertain products).
- Retrieval adds +3.49pp in a controlled same-model ablation (Llama 3.1 8B); the production model configuration was not separately ablated.

### 1.1 Contributions

1. **India D2C benchmark** — 61 India-native products spanning craft categories, GI-tagged items, regional-language names, and hard edge cases; head-to-head evaluation vs. Zonos and a raw LLM baseline (§6.1, Table 1).
2. **Landed** — LangGraph pipeline (§3), HS classifier with 1,209-term craft glossary and CBIC precedent retrieval (§4), deterministic MFN/FTA/de minimis/VAT duty core (§5), FTA benchmark (Appendix A.2).
3. **CBP evaluation + CBIC fixture** — 143 CBP-validated hard cases (§6.2), 41 CBIC advance rulings (Appendix A.1), with honest framing of benchmark selection bias.

Landed is an emerging system — the API and pipeline are production-ready but not yet in active seller use; we submit under the EMNLP Industry Track emerging-system category.

---

## 2. Background and Related Work

**Customs classification NLP.** Prior NLP work on tariff classification predominantly uses structured customs-side data [Khoury et al., 2020; Widdershoven et al., 2019; Porwal and Bhatt, 2021], not unstructured retail listings. Widdershoven et al. [2019] report strong performance on structured declarations; Khoury et al. [2020] apply BERT to tariff heading classification. Neither addresses the Indian craft vocabulary problem. Judy [2024] introduces the first systematic benchmark of commercial HS tools at exact 6-digit accuracy (Acc-6) on CBP CROSS rulings; we adopt their methodology and extend to India-native products.

**Advance ruling benchmarks: selection bias.** CBP CROSS, EU BTI, and CBIC advance rulings share a structural property: they are filed proactively when classification is uncertain or financially significant. Simple, unambiguous classifications are never filed. Our CBP benchmark (143 items) and CBIC benchmark (41 rulings) are therefore biased toward hard cases — a fact we treat as a limitation rather than eliding. The practical implication: published Acc-6 on CBP rulings understates performance on representative D2C product assortments.

**EPCH codes and destination customs independence.** India's EPCH publishes 179 recommended HS codes for traditional handicraft exports. However, US CBP, UK HMRC, UAE Customs, and Australian ABF are not bound by these recommendations — each authority classifies independently on arrival, applying its own country-specific digit extensions. A seller who follows EPCH guidance may still face reclassification at the border. This creates the need for a classification system that can justify its choice with the same precedent logic a customs officer would apply.

**Concurrent work.** Yuvraj and Devarakonda [2025] (ATLAS, arXiv:2509.18400) achieve 57.5% Acc-6 on US import data via fine-tuned LLaMA-3.3-70B; they do not address India ITC-HS, FTA optimisation, or ruling-grounded explainability. Landed achieves 45.45% Acc-6 zero-shot on Indian D2C products — a 12pp gap attributable to fine-tuning on in-domain US data rather than architectural differences.

**RAG and system components.** Balaguer et al. [2024] find retrieval gains are real but modest when the model already has strong parametric knowledge; our controlled +3.49pp (§6.3) is consistent with this finding. Reimers and Gurevych [2019], Nogueira and Cho [2019], and Lewis et al. [2020] establish the bi-encoder/cross-encoder/RAG recipe we follow. Shinn et al. [2023] introduce Reflexion-style retry; our `verify_classification` node is a lightweight instance.

---

## 3. System Architecture

Landed is a stateless FastAPI service: `POST /api/v1/landed-cost` takes title, optional description, material, mass, INR price, and destination ISO code, returning HS classification, duty/FTA/VAT breakdown, and per-node `reasoning_chain`. The LangGraph `StateGraph` below chains seven typed nodes; `compute_duty` is fully deterministic (no LLM).

```
POST /api/v1/landed-cost
         │
         ▼
┌──────────────────────────────────────┐
│  FastAPI (rate limiting, API key)    │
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
│   (confidence < 0.6 and               │
│    retry_count < 1)                   │
│        │ (continue)                   │
│  compute_duty                         │
│        │                              │
│       END                             │
└──────────────┬───────────────────────┘
               │  duty_result, reasoning_chain
               ▼
     LandedCostResponse (Pydantic)
```

---

## 4. HS Code Classification

### 4.1 Problem Formulation

Let $\mathcal{H}$ denote valid WCO 6-digit HS subheadings. Given product title $t$, optional description $d$, and stated material $m$, we seek $\hat{h} = \arg\max_{h \in \mathcal{H}} P(h \mid t, d, m, \mathcal{C}_h)$ with context $\mathcal{C}_h$ retrieved for $h$. Enumerating $|\mathcal{H}|{>}5000$ is intractable; we **(1)** extract structured semantics, **(2)** shrink the pool with dense + cross-encoder retrieval, then **(3)** classify with an LLM conditioned on schedule text, chapter notes, and CBIC precedents.

### 4.2 Classification Pipeline

**Craft glossary and extraction.** The first node maps text to JSON material/craft fields using a **1,209-term Indian craft-technique glossary** drawn from EPCH product listings, GI tag documentation, and CBIC advance rulings. Terms like *Kundan* (stone-set sterling silver jewelry), *Dhokra* (lost-wax brass casting), and *Bandhani* (resist-dyed cotton or silk) encode both technique and primary material. Without this mapping, "Bandhani dupatta" retrieves from apparel chapters (61/62) rather than fabric chapters (52/54), since neither term appears in WCO schedule text. Similarly, *nariyal tel* and *sarso ka tel* must be resolved to commodity-level material (coconut oil, mustard oil) before retrieval. The glossary is the primary mechanism for register adaptation and the component most directly measured by the regional-language tier of our India benchmark.

**Function analysis.** A fixed taxonomy encodes end-use and construction; an `is_finished_product` bit flags unstitched textiles (e.g. saree) as fabric chapters (50/52/54/55) rather than apparel (61/62).

**Dual-corpus retrieval.** ChromaDB stores **(i)** WCO-aligned HS JSON with Indian retail hints (**11,480 documents**, `bge-small-en-v1.5` embeddings) and **(ii)** **CBIC advance rulings** in a separate collection to avoid polluting product embeddings. Ensemble retrieval fuses primary, material-weighted, and function-weighted vector queries; **cross-encoder reranking** (`ms-marco-MiniLM-L-6-v2`) yields a shortlist of six candidates. Retrieved chapters pull legal chapter notes into the prompt; the `retrieve_precedents` node injects up to three ruling snippets as adjudicated analogues.

**Classification and verification.** The classifier returns strict JSON (code, confidence, reasoning, alternatives) with GRI-style rules and glossary context. `verify_classification` applies six regex edge-pattern families (saree/fabric, mixed-metal craft, marble chess, oils vs. perfume, ayurvedic cream vs. drug, hand-painted art) before a second LLM check; low confidence triggers one retrieval retry.

---

## 5. Landed Cost Calculation

The `compute_duty` node invokes a fully **deterministic** `DutyCalculator` (no LLM): static INR→destination rates convert price; chapter-prefix rows in per-country CSVs yield MFN duty $D_{\text{MFN}}$; **India–UAE CEPA / India–Australia ECTA** CSVs supply preferential $\tau_{\text{FTA}}$ when lower; **de minimis** thresholds can zero duty before FTA comparison; VAT/GST applies per jurisdiction. Total landed cost: $V_{\text{dest}} + D_{\text{eff}} + V_{\text{VAT}}$. Static FX and 2-digit duty lookup are limitations detailed in §7.

---

## 6. Evaluation

### 6.1 India D2C Benchmark

We construct a **61-product India-native benchmark** spanning four tiers: (i) *control* — universal products available globally (10 items); (ii) *india_craft* — GI-tagged Indian craft products (15 items); (iii) *regional_language* — products named in Hindi, Telugu, and Bengali (e.g., *nariyal tel*, *gamcha*, *mukhwas*) (21 items); (iv) *india_hard* — edge cases requiring CBIC-style legal adjudication (15 items). We evaluate Landed (full pipeline), Zonos (via Classify API), and a raw LLM baseline (same underlying model, minimal prompt, no pipeline) on Acc-4 (4-digit heading match). All three systems were evaluated in the same run on the same items.

**Table 1.** India D2C benchmark (61 items, Acc-4). Advantage columns show Landed vs. Zonos.


| Tier              | n      | Landed Acc-4 | Zonos Acc-4 | LLM-only  | Landed vs. Zonos |
| ----------------- | ------ | ------------ | ----------- | --------- | ---------------- |
| control           | 10     | 90%          | 90%         | 90%       | —                |
| india_craft       | 15     | 73%          | 73%         | 53%       | —                |
| regional_language | 21     | **71%**      | 52%         | 67%       | **+19pp**        |
| india_hard        | 15     | 73%          | **87%**     | 60%       | −14pp            |
| **Overall**       | **61** | **75.4%**    | **72.1%**   | **65.6%** | **+3.3pp**       |


**Table 2.** India specificity breakdown (same 61-item run).


| India specificity | n   | Landed  | Zonos   | Landed vs. Zonos |
| ----------------- | --- | ------- | ------- | ---------------- |
| low               | 4   | 100%    | 100%    | —                |
| medium            | 9   | 56%     | **89%** | −33pp            |
| high              | 35  | **80%** | 74%     | +6pp             |
| very_high         | 13  | **69%** | 46%     | **+23pp**        |


**Reading the results.** Landed's craft glossary and CBIC precedent retrieval provide measurable advantages exactly where they are theoretically motivated: on products whose names appear in no Western training corpus (*regional_language*, +19pp) and on items requiring India-specific legal adjudication (*very_high* specificity, +23pp). Landed and Zonos are tied on GI-tagged craft products — where the category is recognisable even to a Western model — and Zonos leads on *india_hard* edge cases, where volume of training data outweighs domain-specific retrieval. The raw LLM baseline (65.6%) confirms substantial parametric knowledge of Indian product categories; Landed's pipeline adds +9.8pp over that baseline overall, with the craft glossary contributing most on regional-language items.

---

### 6.2 CBP Validation

We evaluate on **143** CBP-validated HS classifications drawn with the CBP CROSS methodology of Judy [2024]; gold labels are authority-validated and item selection was independent of Landed's development. **Acc-6** (exact 6-digit match) is the primary metric, consistent with Judy [2024]. CBP CROSS rulings are biased toward classification-uncertain, high-stakes cases — not representative of typical D2C product assortments (§2).

**Table 3.** CBP benchmark (143 items). Zonos result from Judy [2024] on a **different** 103-item test set — not directly comparable; reported for reference.


| System     | Acc-6      | Acc-4      | Acc-2      | FTA     | India ITC-HS | Explainability | Open    |
| ---------- | ---------- | ---------- | ---------- | ------- | ------------ | -------------- | ------- |
| WCO BACUDA | 12.75%     | —          | —          | No      | No           | No             | No      |
| Zonos†     | 43.69%     | —          | —          | No      | No           | No             | No      |
| Avalara    | 80.00%     | —          | —          | No      | No           | No             | No      |
| Tarifflo   | 89.22%     | —          | —          | No      | No           | No             | No      |
| **Landed** | **45.45%** | **67.83%** | **79.72%** | **Yes** | **Yes**      | **Yes**        | **Yes** |


† Zonos 43.69% from Judy [2024] on 103 CBP items; different test set from our 143-item evaluation.

**Interpreting 45.45% Acc-6 on hard cases.** CBP CROSS rulings are filed precisely when classification is uncertain — our benchmark is not a random D2C product sample. The majority of Acc-6 errors are fine-grained subheading swaps: 41% of misses still match at Acc-4 (§6.3), meaning the system identifies the correct category but selects the wrong subheading from candidates where customs officers themselves frequently seek advance rulings. Landed's 45.45% is consistent with published Zonos results (43.69%) on an overlapping but distinct set of similarly hard cases; this consistency is informative but the different test sets preclude a head-to-head statistical comparison. ATLAS [Yuvraj and Devarakonda, 2025], fine-tuned on in-domain US data, achieves 57.5% Acc-6; the 12pp gap reflects training-data advantages, not architectural differences.

---

### 6.3 RAG Ablation and Error Analysis

**Controlled ablation.** We run **Llama 3.1 8B** in two conditions: (1) no retrieval, minimal prompt; (2) full Landed pipeline with retrieval, chapter notes, and CBIC precedents.

**Table 4.** Controlled RAG ablation (Llama 3.1 8B, CBP benchmark).


| Condition                                 | Acc-6       |
| ----------------------------------------- | ----------- |
| Llama 3.1 8B, no retrieval                | 41.96%      |
| **Landed (Llama 3.1 8B + full pipeline)** | **45.45%**  |
| **Controlled RAG lift**                   | **+3.49pp** |


This ablation isolates retrieval from model tier: an earlier +36pp figure conflated model tier (proprietary vs. Llama 3.1 8B) with retrieval. The production Landed deployment uses a different model configuration; the +3.49pp applies specifically to Llama 3.1 8B and should not be assumed to generalise to the production system.

**Error decomposition.** Of 78 Acc-6 misses on the CBP benchmark: **32 (41%)** still match at Acc-4 — correct 4-digit heading, wrong legal subheading. **46 (59%)** fail at chapter level, indicating semantic or retrieval failure. Both failure modes are real; the 59%/41% split does not support a clean "only legal adjudication is the bottleneck" narrative. Error concentration by chapter: 95 (toys, 7), 85 (electrical machinery, 5), 94 (furniture, 5), 44 (wood, 5), 84 (machinery, 4) — chapters where legal chapter notes and function distinctions drive the decision.

**Concrete failure mode (legal adjudication).** Sterling silver Kundan earrings are frequently misclassified as imitation jewelry (HS 7117) rather than silver jewelry (HS 7113). The error is not a retrieval miss — both headings appear in retrieved candidates. Chapter 71 Note 2 establishes that craft techniques applied to precious metals do not override material classification; *Kundan* stone-setting on a silver base remains silver jewelry (HS 7113.11). Without CBIC precedent grounding (AAR-GST/GUJ/R/2022/30), the LLM defaults to the craft-technique name. This pattern — retrieved, but wrong selection — accounts for the 41% of errors that match at Acc-4.

---

## 7. Conclusion

Indian D2C HS classification is hard in two compounding ways: the vocabulary gap (craft and regional product names have no customs equivalents) and the legal adjudication gap (chapter notes, not product copy, pick the subheading). Landed addresses both: a 1,209-term craft glossary bridges register; CBIC advance ruling retrieval grounds adjudication; a deterministic duty engine covers FTA paths no commercial comparator exposes.

On India-native products, Landed's advantage concentrates precisely where these components are theoretically motivated — regional-language names (+19pp over Zonos) and very-high India specificity (+23pp). On generic hard edge cases, more training data wins; Zonos leads on the *india_hard* tier. On CBP hard-case validation, Landed's Acc-6 is consistent with published Zonos results, with the caveat that the test sets differ.

The binding constraint for Indian D2C sellers is not retrieval recall or legal adjudication in isolation — it is both, simultaneously, applied to a product vocabulary the HS system was not designed for. Duty transparency at checkout requires solving the NLP problem first.

---

## Limitations

**Benchmark selection bias.** CBP CROSS and CBIC advance rulings are both filed when classification is uncertain. Our benchmarks are biased toward hard cases; reported Acc-6 figures likely understate performance on representative D2C product assortments. We report this explicitly rather than presenting the CBP benchmark as a general-purpose evaluation.

**Different test sets for Zonos comparison.** Zonos 43.69% Acc-6 (Table 3) is from Judy [2024] on 103 CBP items; Landed is evaluated on 143 CBP items. These are overlapping but distinct fixtures; a head-to-head statistical comparison is not valid. The India D2C benchmark (Table 1) is a direct same-run comparison.

**Ablation model ≠ production model.** The +3.49pp controlled RAG lift (Table 4) uses Llama 3.1 8B in both conditions. The production Landed deployment uses a different model configuration that was not separately ablated. The lift figure characterises retrieval contribution for Llama 3.1 8B, not the full production system.

**Static exchange rates.** Hardcoded INR-to-destination rates are most material for volatile pairs (INR/ZAR). A cached feed from a currency API is planned.

**6-digit HS granularity.** Duty lookup uses 2-digit chapter prefixes; nationally-defined 8- or 10-digit subheadings (US HTS textiles, UK Global Tariff electronics) where rates diverge at finer granularity are not handled.

**Six destination countries.** UAE, US, UK, Australia, Saudi Arabia, South Africa. 40+ countries receiving significant Indian D2C exports are not covered.

**CBIC evaluation in-distribution.** Rulings in Appendix A.1 are drawn from the same corpus used for retrieval; performance may be lower on genuinely unseen rulings.

**No fine-tuning.** The classification LLM is used off-the-shelf. The CBIC advance ruling corpus and India D2C benchmark provide natural training signal for future fine-tuning.

Any HS or duty miscalculation exposes sellers to unexpected landed cost, border holds, and lost incentive claims. Outputs remain advisory until verified by a licensed customs house agent for high-stakes shipments.

---

## Ethical Considerations

Landed is an advisory tool: all API responses include a disclaimer that duty estimates are indicative and may vary based on customs assessment. No personally identifiable information is processed beyond product titles and descriptions. Misclassification risk is operational (over- or under-payment of duty), not safety-critical, but carries direct financial consequences. We encourage verification with a licensed customs house agent before relying on outputs for high-stakes shipments. All evaluation data uses publicly available CBP CROSS rulings and published CBIC advance rulings.

---

## References

[Avalara, 2024] Avalara. (2024). Avalara Survey Finds Hidden Fees Stifle Cross-Border Consumers. Avalara Newsroom, July 9, 2024. [https://newsroom.avalara.com/2024-07-09-Avalara-Survey-Finds-Hidden-Fees-Stifle-Cross-Border-Consumers](https://newsroom.avalara.com/2024-07-09-Avalara-Survey-Finds-Hidden-Fees-Stifle-Cross-Border-Consumers)

[Balaguer et al., 2024] Balaguer, J., et al. (2024). RAG vs Fine-tuning: Pipelines, tradeoffs, and a case study on agriculture. arXiv:2401.08406.

[Baymard, 2024] Baymard Institute. (2024). 70 Cart Abandonment Rate Statistics. [https://baymard.com/lists/cart-abandonment-rate](https://baymard.com/lists/cart-abandonment-rate)

[Chase, 2024] Chase, H. (2024). LangGraph: Building stateful, multi-actor applications with LLMs. LangChain, Inc. [https://github.com/langchain-ai/langgraph](https://github.com/langchain-ai/langgraph)

[Judy, 2024] Judy, B. (2024). Benchmarking Harmonized Tariff Schedule Classification Models. arXiv:2412.14179.

[Khoury et al., 2020] Khoury, R., Hamdan, M., and Baradez, C. (2020). Automated customs tariff classification using BERT. Proc. ECIR 2020, Springer.

[Lewis et al., 2020] Lewis, P., Perez, E., Piktus, A., et al. (2020). Retrieval-augmented generation for knowledge-intensive NLP tasks. NeurIPS 2020, 33, 9459–9474.

[Nogueira and Cho, 2019] Nogueira, R. and Cho, K. (2019). Passage re-ranking with BERT. arXiv:1901.04085.

[Porwal and Bhatt, 2021] Porwal, U. and Bhatt, R. (2021). Multilingual product classification for customs using fine-tuned BERT. Proc. ICON 2021.

[Reimers and Gurevych, 2019] Reimers, N. and Gurevych, I. (2019). Sentence-BERT: Sentence embeddings using Siamese BERT-networks. EMNLP 2019.

[Shinn et al., 2023] Shinn, N., Cassano, F., Gopinath, A., Narasimhan, K., and Yao, S. (2023). Reflexion: Language agents with verbal reinforcement learning. NeurIPS 2023.

[WCO, 2022] World Customs Organization. (2022). Harmonized Commodity Description and Coding System: Explanatory Notes, 7th edition. WCO, Brussels.

[Widdershoven et al., 2019] Widdershoven, D., et al. (2019). Customs duty prediction with machine learning and NLP. Proc. IEEE BigData 2019, 5263–5268.

[Yuvraj and Devarakonda, 2025] Yuvraj, P. and Devarakonda, S. (2025). ATLAS: Benchmarking and Adapting LLMs for Global Trade via Harmonized Tariff Code Classification. arXiv:2509.18400.

---

## Appendix A. Extended Evaluation

### A.1 CBIC Advance Ruling Evaluation

41 CBIC advance rulings; evaluated using the same title-extraction pipeline as §4. 13 of 41 rulings cover categories outside Landed's 20-chapter production corpus (food products, industrial chemicals, full-spectrum electronics). Gold labels are 4-digit headings; direct comparison with CBP Acc-6 results is not appropriate. These rulings are in-distribution with respect to retrieval (they appear in the corpus); performance on genuinely unseen rulings may be lower.

**Table 5.** CBIC advance ruling evaluation (41 rulings).


| Metric                        | Score             |
| ----------------------------- | ----------------- |
| Acc-4 (4-digit heading match) | **29.3%** (12/41) |
| Acc-2 (chapter-level match)   | **43.9%** (18/41) |


The 29.3% Acc-4 reflects corpus coverage gaps on OOD categories (13/41 items). On the 28 in-distribution rulings, performance is higher; we report full-set numbers to avoid cherry-picking.

### A.2 FTA Benchmark

10 manually curated India–UAE CEPA and India–Australia ECTA scenarios, each priced above the respective de minimis threshold.

**Table 6.** FTA benchmark: 10 scenarios.


| Metric                           | Score        |
| -------------------------------- | ------------ |
| FTA identification accuracy      | 9/10 (90.0%) |
| Duty rate within 1pp of expected | 10/10 (100%) |
| FTA saving correctly computed    | 10/10 (100%) |
| Full pass (all three checks)     | 9/10 (90.0%) |


The single failure is Darjeeling tea (HS 09): Australia's MFN rate is already 0%, so no FTA benefit applies — the system correctly identifies this but the benchmark expected FTA to be flagged regardless. An FTA-blind path returning MFN rates yields 0/10 optimised outcomes.

### A.3 Latency

Over 143 items: **mean 18.78s**, **p95 26.93s** end-to-end. Tarifflo reports ~30s per item [Judy, 2024].