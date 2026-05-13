# Landed — Build Journal
## Walls Hit, Pivots Made, Architecture Evolved
*Living document — updated as the build progresses*
*Started: March 2026*

---

> This document records the honest story of building Landed —
> not the polished version, but the real one. Every wall hit,
> every wrong assumption, every "we thought X but discovered Y."
> This is the interview story. Not the architecture diagram.

---

# THE NARRATIVE ARC (so far)

```
Hypothesis → Market research → First build → Eval shock →
Architecture gaps exposed → Corpus crisis → Rethinking from scratch
```

---

# CHAPTER 1 — THE HYPOTHESIS
*What we believed before we built anything*

## The Starting Belief

Indian D2C brands get surprised by customs bills because they don't
know their HS codes. If we could classify products correctly and
calculate landed cost, we could make DDP the default for Indian
exporters.

Simple problem. Obvious solution. Or so we thought.

## The Market Research Finding

We swept every major cross-border platform — Shopify Markets,
Zonos, Avalara, ShipGlobal, FedEx FOSS, Easyship — asking one
question: does this work for Indian product categories?

**What we found:** DDP is a solved problem globally. It is not
solved for Indian product categories. Zonos does 50,000
classifications per hour — but trained on Western import flows.
"Block printed cotton kurta with mirror work" is not in their
training data. Neither is "Dhokra brass horse figurine" or
"Kumkumadi Ayurvedic face cream."

**The gap:** Not DDP capability. Indian product intelligence.

## The Thesis That Emerged

> Landed is the intelligence layer that sits between an Indian
> seller's product catalog and the international buyer's checkout
> — making DDP the default, not the exception.

**What we got right:** The problem is real. The gap is real.
Indian product categories are genuinely underserved.

**What we underestimated:** How hard the classification problem
actually is. We thought it was a retrieval + LLM problem.
It turned out to be a data + retrieval + reasoning + eval problem,
in that order of importance.

---

# CHAPTER 2 — THE FIRST BUILD
*What we built and what the architecture looked like*

## Initial Architecture (V1 — designed, not yet built)

Our first design had 3 agents:
- Classifier Agent
- FTA Agent
- Cost Agent

Simple, clean, intuitive. Wrong.

**Why it was wrong:** We assumed the hard problem was the
orchestration. It wasn't. The hard problem was getting the
right HS candidates into the classifier's context window in
the first place.

## What Was Actually Built (discovered via repo audit)

When we audited the actual codebase, we found something better
than what we designed — a 6-node LangGraph pipeline:

```
extract_materials → analyze_function → retrieve_hs_codes →
classify_product → verify_classification → compute_duty
```

**Key insight from the audit:** The builder had already figured
out that enrichment needs to happen BEFORE retrieval, not after
failure. Running material extraction and function analysis on
every query — not just low-confidence ones — produces
significantly better ChromaDB search results.

**What we documented vs what existed:**
- V1 doc said: FAISS. Codebase used: ChromaDB.
- V1 doc said: Claude Sonnet. Codebase used: Groq Llama-3.1-8b.
- V1 doc said: 3 agents. Codebase had: 6 nodes.
- V1 doc said: 5 FTAs. Codebase had: 2 FTAs.
- V1 doc said: Germany in country list. Codebase had: Saudi Arabia.

**Lesson:** Document what exists, not what you designed.
The gap between design doc and codebase is a real problem
in AI product development — more so than in traditional software
because AI systems evolve through experimentation, not
specification.

---

# CHAPTER 3 — THE FIRST EVAL SHOCK
*When we ran the numbers and reality hit*

## Baseline: 64% (32/50), Eval Run 1

We ran eval_accuracy.py against a 50-product synthetic fixture.

**Result:** 32/50, 64% on 4-digit HS match.

**First reaction:** Not bad for a first run. Let's improve it.

**What we should have asked first:** Is this eval valid?

We didn't ask that question. We started fixing failures.

## The Improvement Attempts

**Round 1 — 5 architectural changes:**
- Better embedding model (BGE-small-en-v1.5)
- Cross-encoder reranker (ms-marco-MiniLM-L-6-v2)
- Chain-of-thought classification prompt (function-first)
- Claude Haiku on retry path
- Query log + correction endpoint

**Result:** 32/50, 64%. Same number.

**Pattern:** 5 fixed, 5 newly broken. Net zero.

**What this told us:** We were reshaping decision boundaries,
not improving the underlying system. Classic overfitting signal.

**Round 2 — Targeted prompt rules:**
Added specific rules based on failure analysis:
- "Tea = always 0902"
- "Dokra/lac = 7117 imitation jewellery"
- "Chapter 97 only for original one-of-a-kind art"
- "Wooden boxes = 4420 not 9403"

**Result:** Pending — but the question had already been raised:
are we teaching the model the answers to our own test?

---

# CHAPTER 4 — THE OVERFITTING REALISATION
*The most important pivot in the project*

## The Uncomfortable Question

After three eval runs with no improvement, we asked:
**Are we overfitting to a synthetic fixture?**

We brought in a second LLM (ChatGPT) for an independent
assessment. We gave it the full problem statement, architecture,
eval results, and v4 document.

## What the Second Opinion Said

> "You are overfitting. Yes. Not slightly. Structurally."

> "Your eval is invalid."

> "Your corpus is the biggest bottleneck. Not the model."

> "You're trying to solve a data and retrieval problem
>  with prompt engineering."

**The brutal truth table:**

| What we thought the problem was | What it actually was |
|--------------------------------|---------------------|
| Reasoning quality | Missing knowledge |
| Prompt engineering | Corpus completeness |
| Model capability | Data gap |
| Architecture | Eval validity |

## The Specific Diagnosis

**Corpus crisis:** ChromaDB had 52 documents. Full ITC-HS
schedule has 17,000+ tariff lines. For many products, the
correct HS code literally did not exist in our retrieval window.
The model was forced to pick from wrong candidates.

This is like asking someone to find a specific book in a
library that only has 52 books, when the book you need is
in a library of 17,000.

**Eval invalidity:** 50 synthetic products with clean
descriptions. Not representative of real Indian seller input.
We were testing "can the system map ideal textbook descriptions"
not "can it survive messy Indian seller input."

Real sellers type:
- "nariyal tel cold pressed organic 500ml"
- "blue mirror work ladies suit export quality"
- "handmade brass pooja thali set with diya"

Not "Kerala Organic Coconut Oil."

**The overfitting signal we missed:** "5 fixed, 5 broken"
across multiple prompt iterations is the textbook pattern of
decision boundary reshaping, not learning. We should have
recognised this after Round 1. We didn't until Round 3.

## The Rules That Were Legitimate vs Fixture Patches

**Legitimate domain rules** (customs officers apply these
to any product):
- Tea (green, black, white, oolong) = Chapter 09, heading 0902
- Fixed vegetable oils (coconut, palm, groundnut) = Chapter 15
- Essential oils = Chapter 33
- Imitation jewellery (base metal, lac, dokra) = 7117
- Original hand-made art (one-of-a-kind) = Chapter 97

**Suspicious fixture patches** (too specific to our 50 products):
- "Walnut jewelry box = 4420 not 9403" — why walnut specifically?
- "Bidri vase = 8306" — legitimate but arose from one failure
- Rules that fire on exact product names rather than categories

**The test for distinguishing them:**
> "Would a customs officer apply this rule to a new unseen
>  product they've never seen before?"
> If NO → it's overfitting.

---

# CHAPTER 5 — THE ARCHITECTURE RETHINK
*What we decided to build differently*

## The Two Fundamental Gaps

**Gap 1 — Corpus completeness:**
52 documents → 17,000 tariff lines.
With Chapter Notes embedded in each chunk.
Chapter Notes are the legal text that governs classification —
more important than heading descriptions for edge cases.

Example: Coconut oil fails because the model doesn't have
Chapter Note 2 to Chapter 15 in context, which says fixed
vegetable oils belong in Chapter 15, not Chapter 33.

**Gap 2 — Precedent layer:**
HS classification is precedent-driven, not just
description-matching. CBIC (Central Board of Indirect Customs)
publishes Advance Rulings — real cases where exporters asked
"what is the HS code for my product?" and got an official answer.

Adding these as a second retrieval collection means the system
can surface: "A customs authority previously ruled on a similar
product. Here is what they decided and why."

That's not pattern matching. That's how customs officers
actually work.

## The New Architecture (V2 Pipeline)

```
extract_materials
      ↓
analyze_function
      ↓
retrieve_hs_codes (from 17,000-line full corpus + Chapter Notes)
      ↓
retrieve_precedents (from CBIC Advance Rulings collection) ← NEW
      ↓
classify_product (with candidates + chapter notes + precedents)
      ↓
verify_classification (needs replacement — same model verifying
                       itself adds no new information)
      ↓
compute_duty (deterministic, no LLM)
```

## The Eval Rethink

**Old eval:** 50 synthetic products, clean descriptions,
tune against failures → invalid

**New eval design (3-tier):**

| Tier | Source | Purpose | Size |
|------|--------|---------|------|
| Gold | CBIC Advance Rulings | Correctness | 100+ |
| Real-world | Zauba Corp / IndiaMART scrape | Robustness | 200+ |
| Adversarial | Deliberately messy inputs | Stress test | 50+ |

**The locked test set principle:**
20% of the eval set is locked — never used for tuning,
never seen during development. Only used for final measurement.
This is standard ML practice. We violated it by tuning against
our only test set.

**Input variation testing:**
For each product, test multiple description phrasings:
- Clean: "Pure Silk Banarasi Saree"
- Informal: "banarasi saree silk red"
- Broken: "silk saree banarasi traditional export"
- Very informal: "ladies silk traditional wear india"

If outputs differ significantly → system is unstable.
Stability across phrasings is a product requirement, not
just an accuracy requirement.

## The Positioning Rethink

**Before:** Positioned as "HS classification engine"

**After:** "AI-assisted classification with confidence
+ escalation + human fallback"

**The commercial accuracy thresholds:**
- Checkout estimate (display only): 80-85% acceptable
  BUT must show uncertainty range, not false precision
- Advisory to seller (pre-filing): 90%+ required
- Customs filing (legal document): 95%+ required,
  realistically needs human CHA review

**Current honest positioning:**
> "Advisory only. Verify with your CHA before filing."
> Until we cross 90% on real-world eval data.

---

# CHAPTER 6 — WALLS HIT (RUNNING LOG)
*Every specific obstacle, in order*

## Wall 1 — The .env nano confusion
**What happened:** Adding the Anthropic API key required
editing .env in nano. The terminal editor was unfamiliar,
"cat .env" accidentally got saved as a line in the file,
causing python-dotenv parse errors on every server start.

**Fix:** Deleted the errant line, re-saved.

**Lesson:** For future: use `echo "KEY=value" >> .env`
instead of nano. One line, no editor confusion.

## Wall 2 — Port 8000 already in use
**What happened:** Tried to start the server twice.
Second start failed with "address already in use."

**Fix:** The server was already running. No restart needed —
just run eval in a new terminal.

**Better pattern going forward:**
Use `&` to run server in background:
`python3 -m uvicorn src.main:app --host 127.0.0.1 --port 8000 &`
Then run eval in same terminal. No two-terminal confusion.

## Wall 3 — uvicorn not found
**What happened:** `uvicorn` command not found as a direct
command. Needed `python3 -m uvicorn` prefix.

**Fix:** `python3 -m uvicorn src.main:app --host 127.0.0.1 --port 8000`

## Wall 4 — The net-zero accuracy problem
**What happened:** After 5 significant architectural changes
(better embeddings, cross-encoder reranker, CoT prompt,
Claude Haiku fallback, query logging) — accuracy stayed at
exactly 32/50, 64%. 5 failures fixed, 5 new failures introduced.

**Initial misdiagnosis:** We thought more prompt rules would fix it.

**Actual diagnosis:** We were reshaping decision boundaries,
not improving the system. The corpus was the bottleneck —
52 documents vs 17,000 tariff lines. No amount of prompt
engineering fixes a retrieval window that doesn't contain
the correct answer.

**Fix:** Full corpus ingestion — 17,000 lines with Chapter Notes.

## Wall 5 — The eval validity problem
**What happened:** We ran three eval iterations against the
same 50-product synthetic fixture, tuning the prompt based
on failures. A second LLM assessment identified this as
structural overfitting.

**The signal we missed:** "5 fixed, 5 broken" is the
redistribution of error, not improvement. We should have
recognised this after Round 1.

**Fix:** New eval methodology — 3-tier eval, locked test set,
real-world descriptions from CBIC rulings and Zauba Corp.

## Wall 6 — The corpus size blindspot
**What happened:** We assumed 52 documents was a reasonable
starting corpus. We didn't question it until the second LLM
assessment explicitly called it out.

**The actual problem:** For products like "Darjeeling First
Flush Green Tea" (0902) vs spices (0910) — the system was
misclassifying because heading 0902 may not have existed
in our 52-document corpus. The model defaulted to 0910
(spices) which was in the corpus.

**Fix:** Full ITC-HS ingestion. All 17,000 lines. Non-negotiable.

---

# CHAPTER 7 — WHAT WE LEARNED ABOUT AI PRODUCT DEVELOPMENT
*The meta-lessons, not just the technical ones*

## Lesson 1 — Document what exists, not what you designed
The gap between our design docs (V1, V2, V3) and the actual
codebase was significant — different vector store, different
LLM, different agent count, different countries. In AI product
development, systems evolve through experimentation. The design
document must be updated from the codebase, not the other way
around.

## Lesson 2 — Eval validity is more important than eval performance
We spent significant effort improving from 64% to... 64%.
We should have spent that effort asking "is this eval valid?"
first. An invalid eval that shows 90% accuracy is worse than
a valid eval that shows 60% — because you build on top of
false confidence.

## Lesson 3 — "5 fixed, 5 broken" is a stop signal
When you make changes and the overall accuracy doesn't move
but the failure set changes, you are not improving the system.
You are overfitting. Stop. Diagnose the root cause.

## Lesson 4 — Data problems cannot be solved with prompt engineering
This is the most important lesson. We tried to solve a corpus
completeness problem (52 documents) with prompt rules
("tea = 0902 always"). The rules fire on pattern matches.
A real seller who types "masala chai powder" gets a different
result than one who types "spiced tea blend." The rule doesn't
generalise. More data generalises.

## Lesson 5 — Get a second opinion before over-indexing on your own diagnosis
We brought in a second LLM to assess the system. It agreed
with most of our diagnosis but was sharper on the corpus gap
and the eval invalidity than we were. An outside perspective
that has no attachment to what you've already built is valuable.

## Lesson 6 — The product positioning must match actual accuracy
We were building toward "HS classification engine" while
running at 64% accuracy on a synthetic eval. That's not a
classification engine — that's a classification assistant.
The positioning must be honest: "advisory, verify with CHA."
That's not a weakness — it's a commercially honest position
that builds trust.

## Lesson 7 — The corpus IS the moat, but only if it's complete
Our thesis that the query correction log builds a proprietary
dataset is correct — but only if the base classification is
accurate enough that corrections are meaningful. A system
that's wrong 36% of the time on synthetic data will be wrong
more often on real data. The corrections won't be moat-building
— they'll be damage control.

---

# APPENDIX — ARCHITECTURE VERSIONS

## V1 (designed, March 2026)
3 agents: Classifier → FTA → Cost
Vector store: FAISS (designed), ChromaDB (built)
LLM: Claude Sonnet (designed), Groq Llama-3.1-8b (built)
Corpus: Not specified (built as 52 documents)
FTAs: 5 (designed), 2 (built)
Countries: US, UAE, UK, AU, DE (designed)
           US, UAE, UK, AU, SA (built)

## V2 (built, March 2026)
6 nodes: extract → analyze → retrieve → classify → verify → duty
Vector store: ChromaDB with BAAI/bge-small-en-v1.5
LLM: Groq Llama-3.1-8b + Claude Haiku on retry
Corpus: 52 documents (gap identified)
Reranker: cross-encoder/ms-marco-MiniLM-L-6-v2 (added)
Query log: SQLite (added)

## V3 (in progress, March 2026)
Target: Full 17,000-line corpus with Chapter Notes
New node: retrieve_precedents (CBIC Advance Rulings)
New eval: 3-tier, locked test set, real-world descriptions
Verify node: to be replaced with rule-based contradiction detection
Corpus: 17,000+ lines (building)
Precedents: CBIC Advance Rulings (building)

---

# INTERVIEW NARRATIVE (THE HONEST VERSION)

When asked: "Tell me about Landed and what you learned building it."

**The version that gets you hired:**

"I built Landed to solve HS classification for Indian D2C exporters —
a problem that global tools like Zonos haven't solved because their
training data is Western import flows. The interesting part isn't
the architecture we designed — it's how the architecture evolved
when we hit walls.

We built a 6-node LangGraph pipeline and ran our first eval.
64% accuracy. We made 5 significant changes — better embeddings,
cross-encoder reranker, chain-of-thought prompt, Claude Haiku
fallback. Result: still 64%. Exactly 5 failures fixed, 5 new
failures introduced.

That pattern — net zero despite significant changes — is the
signal that you're not improving the system, you're overfitting
to your test set. We got a second LLM assessment that confirmed
it: we were trying to solve a data and retrieval problem with
prompt engineering.

The root cause: our ChromaDB corpus had 52 documents. The full
ITC-HS schedule has 17,000 tariff lines. For many products the
correct HS code literally wasn't in our retrieval window. The
model was forced to pick from wrong candidates.

So the current build is fixing the actual problem: full corpus
ingestion — all 17,000 lines with Chapter Notes embedded — plus
a second retrieval layer over CBIC Advance Rulings, which are
real classification precedents from Indian customs authorities.

The meta-lesson: in AI product development, data problems cannot
be solved with prompt engineering. I learned this the hard way
by spending a week on prompts before diagnosing the corpus gap."

---

*This document is updated after every significant build event,
wall hit, or architectural change. Last updated: March 2026.*
