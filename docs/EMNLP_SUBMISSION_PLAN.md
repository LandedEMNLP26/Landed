# EMNLP_SUBMISSION_PLAN.md
## Submission checklist and plan for EMNLP 2026

---

## DEADLINE

**June 16, 2026** (abstract deadline may be earlier — check softconf/openreview)

---

## TRACK — RESOLVED: INDUSTRY TRACK

**EMNLP 2026 Industry Track. Final. Do not re-litigate.**

Industry Track CFP explicitly accepts:
- Negative results and deployment lessons
- Systems not at SOTA
- Honest cross-jurisdiction failure analysis

This is our lane. The "Main Track" note in older memory files is superseded by this decision.

---

## PAPER REQUIREMENTS

Check current EMNLP 2026 CFP for exact limits. Typical:
- Long paper: 8 pages + unlimited references
- Short paper: 4 pages + unlimited references
- System/demo paper: 4-6 pages (varies)

**Target: Long paper (8 pages)**

---

## PRE-SUBMISSION CHECKLIST

### Must-do before submission
- [x] ~~Decide: Main Track vs Industry Track~~ → **Industry Track. Final.**
- [x] Re-run glossary ablation — complete (2026-05-11 03:47–03:51 UTC, clean runs)
- [x] Bootstrap CIs — complete (all 6 conditions verified)
- [x] Rewrite paper — complete (paper_draft_v3.md, 2026-05-11)
- [x] LaTeX conversion — complete (paper_draft.tex, tectonic-compiled to paper_draft.pdf, 2026-05-11)
  - Stand-in: article + twocolumn + geometry (no ACL .sty in repo — swap in acl_natbib when submitting)
  - booktabs, table* transfer matrix, pgfplots Figure 1, plainnat bib
- [x] Bootstrap CIs — complete
- [x] Anonymized — [anonymous repository] in place
- [ ] Swap stand-in documentclass for official EMNLP 2026 acl_natbib.sty before submission
- [ ] Check page count against 8-page limit with real ACL style
- [ ] Verify all bib keys resolve with acl_natbib.bst

### Round 2 experiments — do before June 1 (from peer feedback 2026-05-11)
- [ ] Recall@k analysis across all 3 benchmarks — scripts/compute_recall_at_k.py (Cursor task)
- [ ] Bootstrap oracle comparison (paired bootstrap, 10k resamples) — scripts/bootstrap_oracle.py (Cursor task)
- [ ] Error taxonomy on India D2C failures (~15 items) — data/eval/error_taxonomy_india_d2c.json (Cursor task)
- [ ] Add "oracle < RAG ≠ standard domain shift" paragraph to §7 Analysis
- [ ] Fix "production-deployed" → "production-ready" inconsistency (§1 vs §9)
- [ ] Add "to our knowledge" hedge on no-ACL-paper claim
- [ ] Fix ATLAS author names: Pritish Yuvraj, Siva Devarakonda
- [ ] Add LangGraph cite (§3) and WCO Explanatory Notes cite (§1)
- [ ] Make Limitations + Ethical Considerations unnumbered sections
- [ ] Trim abstract to ~150 words
- [ ] Promote design principles to standalone §7.1 subsection

### Nice-to-have (don't block submission)
- [ ] GPT-4o zero-shot baseline (~$2, ~1 hour)
- [ ] Acc-6 recompute on all benchmarks
- [ ] Figure 1 updated (degradation curve instead of old architecture)

### Skip entirely
- [ ] ATLAS fine-tuned on India D2C (Runpod) — too much setup, not needed
- [ ] DGFT corpus ablation — stub, not implemented
- [ ] EU TARIC / multilingual — future work

---

## PAPER STRUCTURE (target)

```
1. Introduction (1.5 pages)
   - HS classification problem + business stakes
   - Geographic calibration gap thesis
   - Contributions: (1) transfer matrix finding, (2) Landed system, (3) India benchmark

2. Background + Related Work (0.75 pages)
   - Prior NLP tariff work (Khoury, Widdershoven, ATLAS)
   - RAG literature (Lewis, Balaguer)
   - Note: first *ACL paper on HS classification

3. System Architecture (1 page)
   - LangGraph pipeline diagram
   - Dual-corpus RAG (WCO + CBIC)
   - Craft glossary

4. HS Classification Pipeline (0.75 pages)
   - Problem formulation
   - Retrieval + reranking
   - Verification + retry

5. Duty Engine (0.5 pages)
   - FTA paths (UAE CEPA, AU ECTA)
   - De minimis thresholds

6. Evaluation (2.5 pages)
   - Benchmarks: India D2C (61), India CBP (53), China CBP (387)
   - Table 2: Transfer matrix (RAG vs no-RAG × 3 fixtures)
   - Table 3: Corpus ablations (–CBIC, –glossary)
   - Table 4: Significance tests (McNemar + bootstrap CIs)
   - Error taxonomy: 82.8% retrieval failure, 17.2% reasoning failure

7. Analysis (0.5 pages)
   - RAG-benefit-by-origin pattern
   - Corpus-origin alignment as the lever
   - Design principles

8. Limitations + Future Work (0.25 pages)
   - Small n, single LLM, no Acc-6 (or: Acc-6 added)
   - DGFT not implemented
   - Multi-jurisdiction future

9. Conclusion (0.25 pages)
   - Name the phenomenon: geographic calibration gap
   - Design principle: corpus-local, ruling-grounded, chapter-first
```

---

## KEY NUMBERS TO PUT IN EVERY SECTION

Commit these to memory. Do not let any wrong numbers slip through:

| Fact | Number |
|---|---|
| India D2C (Landed RAG) | 75.4% Acc-4, 61 items |
| India CBP (Landed RAG) | 45.3% Acc-4, 53 items |
| China CBP (Landed RAG) | 32.6% Acc-4, 387 items |
| India D2C no-RAG | 31.1% Acc-4 |
| India CBP no-RAG | 22.6% Acc-4 |
| China CBP no-RAG | 15.2% Acc-4 |
| RAG benefit India D2C | +44.3pp (p < 0.001) |
| RAG benefit India CBP | +22.6pp (p = 0.012) |
| Retrieval failure share | 82.8% of India CBP failures |
| Glossary ablation D2C | +3.3pp (within noise, 2 items) |
| CBIC ablation D2C | 0pp change |

---

## TIMELINE (37 days from 2026-05-10)

| Date | Milestone |
|---|---|
| 2026-05-11 | Paper rewrite complete (v1) |
| 2026-05-14 | Bootstrap CIs + GPT-4o baseline (optional) |
| 2026-05-18 | LaTeX conversion in Cursor |
| 2026-05-21 | Overleaf upload, internal review |
| 2026-06-01 | Second draft, figures finalized |
| 2026-06-10 | Final review, submission ready |
| 2026-06-16 | **SUBMIT** |
