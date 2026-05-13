# Landed — Build Journal
## Engineering Decisions, Walls Hit, Architecture Evolution
*Living document — updated as the build progresses*
*Started: March 2026 | Author: Kartheek*

---

> This document records the honest story of building Landed.
> Not the polished version — the real one.
> Every technology choice has alternatives considered.
> Every wall hit has a diagnosis and a fix.
> Every architecture change has a reason.
> This is the interview story. Not the architecture diagram.

---

# HOW TO READ THIS DOCUMENT

Each chapter follows this structure:
- **What we were trying to do**
- **What options we had**
- **What we chose and why**
- **What we got wrong**
- **What we learned**

If you're reading this to prepare for an interview:
The "what we got wrong" sections are the most valuable.
Anyone can describe a system that works.
The signal is whether you understand why it failed
and what you changed.

---

# THE NARRATIVE ARC

```
Hypothesis (DDP problem)
    ↓
Market research (platform sweep)
    ↓
First build (6-node LangGraph pipeline)
    ↓
First eval shock (64%, net zero after changes)
    ↓
Overfitting diagnosis (we were gaming our own test)
    ↓
Corpus crisis (52 docs vs 17,000 tariff lines)
    ↓
Full corpus build (happening now)
    ↓
Real-world eval (CBIC rulings + Zauba — next)
    ↓
Production accuracy target (80%+ on real data)
```

---

# CHAPTER 1 — THE HYPOTHESIS
*What we believed before we built anything*

## The Problem We Saw

Indian D2C brands get surprised by customs bills because they
don't know their HS codes before they ship. They either:
- Ship DDU (Delivered Duty Unpaid): buyer gets a customs bill
  at the door, 30-40% abandon the parcel, seller loses product
  + shipping cost + customer
- Or pay a CHA (Customs House Agent) ₹500-2,000 per
  classification — uneconomical at D2C volumes

**The working hypothesis:** If we can classify products
correctly and calculate landed cost upfront, we can make
DDP the default for Indian exporters.

## The Market Research

We swept every major cross-border platform asking one question:
does this work for Indian product categories?

| Platform | DDP? | Indian Products? | Verdict |
|----------|------|-----------------|---------|
| Shopify Markets (Global-e) | Yes, 150+ countries | Generic, no India | Not for Indian exporters |
| Zonos | Yes, 200 countries | Trained on Western flows | Wrong training data |
| Avalara | Yes | Generic HS engine | No India FTA awareness |
| ShipGlobal.in | Basic estimate | Manual lookup | No AI |
| FedEx FOSS | Execution only | No intelligence | Logistics, not reasoning |

**Key finding:** DDP is solved globally. It is not solved
for Indian product categories. Zonos does 50,000
classifications per hour — but "block printed cotton kurta
with mirror work" is not in their training data.

**What we got right:** The gap is real. Indian product
categories (handloom, Ayurvedic, handicrafts, lac jewellery)
are genuinely underserved by every existing platform.

**What we underestimated:** How hard the classification
problem actually is. We thought: retrieval + LLM = solved.
Reality: data + retrieval + reasoning + eval, in that order.

---

# CHAPTER 2 — TECHNOLOGY CHOICES: THE FULL PICTURE
*Every tool we used, what the alternatives were, and why we chose what we chose*

---

## 2.1 — VECTOR DATABASE: Why ChromaDB

### What a vector database does
A vector database stores text as numbers (vectors) that
capture meaning. When you search, it finds the most
semantically similar stored vectors to your query.

Normal SQL database: exact keyword match
Vector database: meaning-based similarity match

"blue mirror kurta" finds "embroidered cotton women's
garment" even though no words match — because the
meanings are similar.

### The options we evaluated

| Option | Type | Cost | Runs where | Good for |
|--------|------|------|-----------|---------|
| **ChromaDB** | Open source | Free | Local / server | Dev + small prod |
| Pinecone | Managed cloud | $70+/month | Cloud only | Large scale |
| Weaviate | Open source | Free / paid cloud | Local or cloud | Enterprise |
| Qdrant | Open source | Free / paid cloud | Local or cloud | High performance |
| FAISS | Library (not DB) | Free | In-memory only | Research |
| pgvector | Postgres extension | Free | Postgres server | Existing Postgres stack |

### Why we chose ChromaDB

**For our stage:** ChromaDB is the right choice because:
1. **Zero cost** — runs entirely on your Mac, no API key,
   no cloud account, no monthly bill
2. **Persistent storage** — unlike FAISS which loses data
   on restart, ChromaDB saves to disk at `data/chroma_db/`
3. **Simple API** — add documents, query documents, done
4. **Easy migration** — when we scale to production,
   we switch to Qdrant or Pinecone with minimal code change

**Why not FAISS** (what our design doc originally said):
FAISS is a library, not a database. It lives in memory —
every time the server restarts, you rebuild the index from
scratch. For 17,000 documents this takes minutes. ChromaDB
persists to disk. Build once, query forever.

**Why not Pinecone:**
$70/month minimum before we have a single paying user.
ChromaDB does everything Pinecone does at this scale for free.

**Migration path:** ChromaDB → Qdrant at production scale.
Qdrant is faster and more production-ready but overkill now.

---

## 2.2 — EMBEDDING MODEL: Why BGE-small-en-v1.5

### What an embedding model does
Converts text into a vector (list of numbers) that
captures its meaning. Every document in ChromaDB is stored
as a vector. Every query is converted to a vector.
Similarity = closeness of vectors in mathematical space.

### The options we evaluated

| Model | Size | Cost | Quality | Speed |
|-------|------|------|---------|-------|
| **BAAI/bge-small-en-v1.5** | 33MB | Free, local | High for domain retrieval | Fast |
| sentence-transformers/all-MiniLM-L6-v2 | 80MB | Free, local | Good general purpose | Fast |
| text-embedding-ada-002 (OpenAI) | Cloud | $0.0001/1K tokens | High general | API call |
| text-embedding-3-small (OpenAI) | Cloud | $0.00002/1K tokens | High | API call |
| BAAI/bge-large-en-v1.5 | 1.3GB | Free, local | Higher than small | Slower |
| voyage-large-2 (Voyage AI) | Cloud | $0.00012/1K tokens | Very high | API call |

### Why we chose BGE-small-en-v1.5

**Starting model:** We started with `all-MiniLM-L6-v2`
because it was the ChromaDB default. It's a good
general-purpose model.

**Why we upgraded to BGE-small:**
BGE (Beijing General Embedding) models consistently
outperform MiniLM on domain-specific retrieval tasks
in academic benchmarks. For a technical corpus like
tariff schedules — where precise terminology matters —
BGE retrieves better candidates.

The tradeoff: BGE-small is 33MB vs MiniLM's 80MB —
actually smaller and faster while being more accurate
for this use case.

**Why not the OpenAI embedding models:**
Every query would cost money. At 200 Pro user queries/month
the cost is small — but during development and eval runs
(which hit the embedding model hundreds of times) this
adds up. Free local model for dev, potentially upgrade
to cloud model for production if quality gap justifies cost.

**Why not BGE-large:**
1.3GB model, significantly slower on CPU. The accuracy
improvement over BGE-small is marginal for our use case.
Not worth the latency cost.

**The rule:** Use the smallest model that achieves
acceptable retrieval quality. Bigger is not always better.

---

## 2.3 — RERANKER: Why Cross-Encoder

### The two-stage retrieval architecture

Retrieval has two stages:

**Stage 1 — Bi-encoder (fast, approximate):**
BGE-small converts query AND documents to vectors separately.
Similarity = dot product of vectors.
Can search 17,000 documents in milliseconds.
But: scores query and document independently —
misses fine-grained interaction between them.

**Stage 2 — Cross-encoder (slow, precise):**
Takes (query, document) as a PAIR and scores them together.
Much better at capturing subtle relevance signals.
But: cannot pre-compute — must run for each (query, doc)
pair at query time. Too slow for 17,000 documents.

**Solution:** Use bi-encoder to get top-20 fast,
then cross-encoder to rerank top-20 precisely → return top-5.

### The options we evaluated

| Model | Size | Cost | Quality |
|-------|------|------|---------|
| **cross-encoder/ms-marco-MiniLM-L-6-v2** | 67MB | Free, local | Good |
| cross-encoder/ms-marco-MiniLM-L-12-v2 | 133MB | Free, local | Better, slower |
| Cohere Rerank | Cloud | $1/1K searches | Very high |
| voyage-rerank-2 | Cloud | $0.05/1K searches | High |
| cross-encoder/ms-marco-electra-base | 435MB | Free, local | High, slow |

### Why we chose ms-marco-MiniLM-L-6-v2

**Free, runs on CPU, 67MB, ~200ms per reranking job.**

ms-marco is a Microsoft dataset of (query, document, relevance)
pairs from Bing search. Models trained on it are good at
judging "is this document relevant to this query?"

That's exactly what we need: "is this tariff heading
relevant to this product description?"

**Why not Cohere Rerank:**
$1 per 1,000 searches. At 200 Pro user queries/month
with 20 candidates per query = 4,000 reranking calls =
$4/user/month. Significant at scale. Free local model
gets us 80% of the quality for zero cost.

**The architecture this enables:**

```
ChromaDB (bi-encoder, BGE-small) → top 20 candidates
                ↓
Cross-encoder (ms-marco) → reranked top 5
                ↓
LLM classifier → final HS code
```

Each stage does what it's good at:
- ChromaDB: fast semantic search at scale
- Cross-encoder: precise relevance judgment on small set
- LLM: reasoning and classification

---

## 2.4 — LLM FOR CLASSIFICATION: Why Not Plain ML

### The question we had to answer

Why use a large language model for classification at all?
HS classification is ultimately a multi-class classification
problem — 17,000 possible classes. Can't we just train a
standard ML classifier?

### Option A — Traditional ML Classifier

**Approach:** Train a model (Random Forest, XGBoost, BERT
fine-tuned) on labelled (product description → HS code) pairs.

**Problems:**
1. We have no labelled training data. Zero. Building it
   is the goal, not the starting point.
2. 17,000 classes is an enormous output space. Most
   ML classifiers struggle beyond a few hundred classes.
3. Indian product descriptions are informal and varied.
   A trained classifier won't generalise to "nariyal tel
   cold pressed" if it was trained on "coconut oil."
4. HS classification requires reading Chapter Notes and
   applying legal reasoning — not pattern matching.

**Verdict:** Not viable without large labelled dataset.
Maybe viable in Phase 3 after we have 5,000+ corrections.

### Option B — Fine-tuned BERT/RoBERTa

**Approach:** Fine-tune a pre-trained transformer on our
specific classification task.

**Problems:**
1. Still needs labelled data we don't have.
2. Better than Option A for language understanding.
3. Still doesn't reason — it maps patterns to classes.
4. Getting it to explain its reasoning is hard.

**Verdict:** Good future path once we have the corpus.
Not useful now.

### Option C — LLM with RAG (what we built)

**Approach:** Give an LLM the retrieved tariff candidates
and ask it to reason through the classification.

**Why this works now:**
1. No labelled training data needed.
2. LLM already understands product categories, materials,
   end-uses from pre-training.
3. Can reason through Chapter Notes when provided.
4. Produces a reasoning string we can show the user.
5. Confidence score (even if poorly calibrated currently).
6. Handles edge cases through reasoning, not memorisation.

**The critical advantage:** Explainability.
When the system says "HS 6206 — Women's blouses, cotton,
classified here because Chapter 62 Note 1 excludes knitted
garments which go to Chapter 61, and this is woven" —
that's not a probability score. That's a reasoning chain
a customs officer can evaluate.

**Why this is the right architecture for now:**
We are in the data-scarce phase. LLM + RAG is the correct
approach when you have domain knowledge (in the LLM's
pre-training) but no labelled examples.

**The evolution path:**
```
Now:      LLM + RAG (no labelled data needed)
Phase 2:  LLM + RAG + CBIC precedents (adds precedent layer)
Phase 3:  Fine-tuned small model on 5,000 corrections
          (replaces LLM for high-confidence cases)
Phase 4:  Fine-tuned model handles 90% of queries,
          LLM handles ambiguous 10%
```

### Why Groq Llama-3.1-8b-instant (and not others)

| Model | Cost/query | Quality | Speed | Notes |
|-------|-----------|---------|-------|-------|
| **Groq Llama-3.1-8b** | ~$0 (free tier) | Moderate | Very fast | Current |
| Claude Haiku | ~$0.0004 | Good | Fast | Retry path |
| Claude Sonnet | ~$0.015 | High | Medium | Target for production |
| GPT-4o | ~$0.018 | High | Medium | Alternative |
| Gemini 1.5 Flash | ~$0.003 | Good | Fast | Cost-effective alternative |
| Ollama (local) | Free | Varies | Slow on CPU | No internet needed |

**Why Groq for now:**
- Free tier: 14,400 requests/day on Llama-3.1-8b
- Groq's LPU hardware makes Llama-3.1-8b inference
  3-5x faster than GPU inference
- Fast enough for development and eval iteration
- Sufficient quality when retrieval context is good

**The honest limitation:**
Llama-3.1-8b is an 8 billion parameter model. It pattern-matches
well but struggles with nuanced legal hierarchy reasoning.
HS classification is essentially legal reasoning — applying
the General Rules of Interpretation (GRI) in sequence.
A larger model reasons through this better.

**Evidence of the limitation:**
Confidence is 95% on almost every query — correct and wrong.
A well-calibrated model would express more uncertainty
on genuinely ambiguous products. 8B models tend to be
overconfident because they have less capacity to represent
uncertainty.

**The upgrade path:**
1. Fix corpus first (17,000 lines)
2. Measure how much accuracy improves from corpus alone
3. Then measure: same corpus + Claude Sonnet vs Llama-3.1-8b
4. The accuracy delta tells us if model upgrade is worth $0.015/query

**Why Claude Haiku on the retry path:**
When verify_classification fails, we want a better model
on the second attempt — not the same model that just failed.
Haiku is significantly better than Llama-3.1-8b at structured
reasoning tasks while costing only ~$0.0004 per call.
At 12% retry rate on 200 Pro queries = $0.0096/user/month.
Negligible cost, meaningful accuracy improvement on hard cases.

---

## 2.5 — ORCHESTRATION: Why LangGraph

### What we needed from an orchestration framework

- A pipeline where each step has a specific job
- State that persists across all steps
- Conditional routing (if confidence < 0.65, take different path)
- Retry loops (verify fails → go back to classify)
- Easy to debug (see exactly what happened at each node)

### The options

| Option | Mental model | Good for | Bad for |
|--------|-------------|---------|---------|
| **LangGraph** | State machine with graph | Complex routing, reliability | Simple linear chains |
| LangChain | Sequential chain | Simple pipelines | Complex routing |
| CrewAI | Team of agents with roles | Role-based collaboration | Precise control flow |
| AutoGen | Conversational agents | Multi-agent dialogue | Deterministic pipelines |
| Plain Python | None | Full control | No framework benefits |

### Why LangGraph

**The key insight:** We don't want the LLM to decide
what to do next. We want explicit routing logic that
the LLM cannot override.

LangGraph uses conditional edges — Python functions
that decide routing based on state. The LLM reasons
at nodes. The graph structure is fixed.

This means:
- "If confidence < 0.65, go to enrich" is code, not prompt
- "If verify fails and is_retry, escalate" is code, not prompt
- The pipeline is deterministic and testable

LangChain is for simple A→B→C chains. Our pipeline has
branches, loops, and conditional routing. LangGraph handles
this cleanly. LangChain would require hacky workarounds.

CrewAI is for systems where you want agents to collaborate
flexibly. We don't want flexibility — we want control.
A free-reasoning agent should never decide to skip the
duty calculation step.

**The tradeoff:** LangGraph has a steeper learning curve
than LangChain. The graph abstraction is unfamiliar initially.
Worth it for the control it provides.

---

# CHAPTER 3 — THE FIRST BUILD
*What was designed vs what was actually built*

## The Design (V1 — March 2026)

Our first design had 3 agents:
- Classifier Agent → FTA Agent → Cost Agent

Clean, simple, intuitive. Wrong.

**Why the design was naive:** We assumed the hard problem
was orchestration. It wasn't. The hard problem was getting
the right HS candidates into the classifier's context window.
Three agents on top of a weak retrieval layer is still a
weak system.

## What Was Actually Built (discovered via repo audit)

When we audited the codebase, we found a 6-node pipeline
that was more sophisticated than what we designed:

```
extract_materials
      ↓
analyze_function
      ↓
retrieve_hs_codes (ChromaDB)
      ↓
classify_product (LLM)
      ↓
verify_classification (LLM + regex)
      ↓
compute_duty (deterministic)
```

**Key insight the builder had figured out independently:**
Enrichment should happen BEFORE retrieval, not after failure.

Running material extraction and function analysis on every
query — not just low-confidence ones — produces significantly
better ChromaDB search results.

"blue mirror kurta festive XL" → ChromaDB
vs
"women's outer garment, upper body, festive/occasion wear,
woven cotton with mirror embroidery" → ChromaDB

The second query retrieves far better candidates.
The builder implemented this correctly from the start.

## The Design-Reality Gap

| Design doc said | Codebase actually had | Impact |
|----------------|----------------------|--------|
| FAISS | ChromaDB | Better (persists to disk) |
| Claude Sonnet | Groq Llama-3.1-8b | Lower cost, lower accuracy |
| 3 agents | 6 nodes | More sophisticated |
| 5 FTAs encoded | 2 FTAs (UAE CEPA, AU ECTA) | Less coverage than designed |
| Germany in countries | Saudi Arabia instead | Different corridor mix |

**The lesson:** In AI product development, systems evolve
through experimentation. The design document must be
updated FROM the codebase, not the other way around.
We had to do a full repo audit to understand what we
actually had vs what we thought we had.

---

# CHAPTER 4 — THE FIRST EVAL SHOCK
*When the numbers didn't move*

## Baseline: 64% (32/50)

Ran eval_accuracy.py against a 50-product synthetic fixture.

**What the 50 products are:**
Generated by `scripts/generate_eval_products.py` using an LLM
to create product descriptions from the ITC-HS catalog.
Products like "Pure Silk Banarasi Saree", "Kolhapuri Leather
Chappal", "Darjeeling First Flush Green Tea."
Clean descriptions. Synthetic. Not real seller input.

**First reaction:** 64% is a reasonable baseline.
Let's improve it with better architecture.

**What we should have asked:** Is this eval valid?
We didn't ask that question. We started fixing failures.

## Round 1 — 5 Architectural Changes

Changes made:
1. Replaced all-MiniLM-L6-v2 with BAAI/bge-small-en-v1.5
2. Added cross-encoder reranker (ms-marco-MiniLM-L-6-v2)
3. Rewrote classification prompt (function-first CoT)
4. Added Claude Haiku on retry path
5. Added SQLite query log + correction endpoint

**Result:** 32/50, 64%. Identical number.

**The pattern:** 5 failures fixed, 5 new failures introduced.

This is the most important signal we missed initially.
When you make significant changes and the accuracy number
doesn't move but the failure SET changes — you are not
improving the system. You are reshaping decision boundaries.
Classic overfitting signal.

## Round 2 — Targeted Prompt Rules

Added specific rules based on failure analysis:
- "Tea (green, black, oolong) = always 0902"
- "Dokra/lac/base metal craft jewellery = 7117"
- "Chapter 97 only for original one-of-a-kind art"
- "Wooden boxes/caskets = 4420 not 9403"

**Result:** Another iteration of 5 fixed, 5 broken.

## The Question We Finally Asked

After three runs with identical overall accuracy:
**Are we overfitting to a synthetic fixture?**

We brought in a second LLM (ChatGPT) for independent
assessment. Gave it the full problem statement, architecture,
eval results, and architecture document.

**The assessment:**
> "You are overfitting. Yes. Not slightly. Structurally."
> "Your eval is invalid."
> "Your corpus is the biggest bottleneck. Not the model."
> "You're trying to solve a data and retrieval problem
>  with prompt engineering."

---

# CHAPTER 5 — THE OVERFITTING DIAGNOSIS
*The most important pivot in the project*

## What Overfitting Means Here

Overfitting in ML usually means: trained too well on
training data, fails on new data.

Our version: we were adding prompt rules to fix specific
failures in our 50-product fixture. Those rules fire on
exact product patterns. Real sellers don't use those patterns.

**The test for legitimate rule vs fixture patch:**
> "Would a customs officer apply this rule to a new
>  product they've never seen before?"

| Rule | Legitimate? | Why |
|------|------------|-----|
| "Tea = 0902" | ✅ Yes | Applies to all tea globally |
| "Fixed vegetable oil = Chapter 15" | ✅ Yes | Chapter Note rule |
| "Dokra = 7117" | ✅ Yes | All base metal craft jewellery |
| "Chapter 97 = original art only" | ✅ Yes | Definition in HS nomenclature |
| "Walnut jewelry box = 4420" | ⚠️ Suspicious | Too specific to one product |

The suspicious ones fire on exact product patterns
in our fixture. A real seller typing "rosewood jewellery
casket export quality" might not trigger the rule.

## The Deeper Problem: Eval Invalidity

Our 50-product eval was testing:
> "Can the system map clean textbook descriptions?"

Our real requirement is:
> "Can it survive messy Indian seller input?"

Real sellers type:
- "nariyal tel cold pressed organic 500ml"
- "blue mirror work ladies suit export"
- "handmade brass pooja thali set"

Not "Kerala Organic Coconut Oil."

**The 50-product accuracy number is not real.**
It is measuring performance on a task that doesn't
represent the actual use case.

## The Correct Eval Design (Three Tiers)

| Tier | Source | Purpose | Size needed |
|------|--------|---------|------------|
| Gold | CBIC Advance Rulings | Correctness vs official rulings | 100+ |
| Real-world | Zauba/IndiaMART scrape | Robustness on real seller language | 200+ |
| Adversarial | Deliberately messy inputs | Stress test | 50+ |

**The locked test set principle:**
20% of eval data is locked — never used for tuning,
never seen during development. Only used for final measurement.

We violated this by tuning against our only test set.
This is why three rounds of changes produced no improvement
in the overall number — we were optimising for the test,
not for the task.

**Input variation testing:**
For each product, test multiple phrasings:
- Clean: "Pure Silk Banarasi Saree"
- Informal: "banarasi saree silk red wedding"
- Broken: "silk saree traditional export india"
- Very informal: "ladies silk wear banarasi"

If outputs differ significantly → system is unstable.

---

# CHAPTER 6 — THE CORPUS CRISIS
*The root cause we should have found in week one*

## The Discovery

ChromaDB had **52 documents**.
The full ITC-HS schedule has **17,000+ tariff lines**.

This means for hundreds of product types, the correct
HS code simply does not exist in our retrieval window.
The model is forced to pick from wrong candidates.

**The analogy:**
Asking someone to find a specific book when the library
only has 52 books — and the book you need is in a
17,000-book library that we never loaded.

## Why This Caused Specific Failures

**"Darjeeling First Flush Green Tea" → 0910 (spices)**

HS 0902 (tea) was not in our 52-document corpus.
The model searched, found 0910 (spices/other dried plants)
as the closest available option, and returned it with
95% confidence. The model wasn't wrong — it returned
the best answer from what it had. We gave it the wrong library.

After adding HS 0902 to the corpus:
First query returns 0902.20, 0902.10, 0902.30 in top 5. ✅

**"Kerala Organic Coconut Oil" → 3301 (essential oils)**

HS 1513 (coconut/palm/babassu oil) was not in our corpus.
The model found 3301 (essential oils, perfumes) as the
nearest available option. Same problem — missing chapter.

After adding Chapter 15 (vegetable oils):
First query returns 1513.19, 1513.11 at top. ✅

**These were not model failures. Not prompt failures.
They were pure corpus gaps. No amount of prompt engineering
fixes a retrieval window that doesn't contain the answer.**

## Why We Didn't Catch This Earlier

The 52-document corpus was in the codebase from before
we started iterating. We assumed it was a reasonable
starting point and never questioned it.

**The mistake:** We started tuning the system (prompts,
models, rerankers) before validating the foundation
(does the corpus contain the answers we need?).

**The rule going forward:** Before tuning any component
of an AI system, verify that the data layer contains
the information the system needs to answer correctly.

## The Fix: Full ITC-HS Corpus

**What we're building:**
- All 17,000+ tariff lines from USITC HTS Excel
- Chapter Notes embedded in each document chunk
- 220 CBIC Advance Rulings as a second retrieval collection

**Why Chapter Notes specifically:**

Chapter Notes are the legal text that governs which
products belong in which chapter. They override the
heading descriptions when there's a conflict.

Example — Coconut oil:
- Heading description in Chapter 33: "essential oils"
  sounds like it could include coconut oil
- Chapter Note 2 to Chapter 15: "fixed vegetable oils
  (coconut, palm, groundnut) are classified here"
- Chapter Note 2 to Chapter 33: "this chapter does not
  cover fixed oils"

The heading description is ambiguous.
The Chapter Note resolves it definitively.

Without Chapter Notes in the corpus, the model makes
plausible-but-wrong classifications on products where
the heading description is misleading.

## The CBIC Advance Rulings Layer

Even with the full 17,000-line corpus, some products
are genuinely ambiguous. Classification precedents resolve
real-world ambiguity that the tariff schedule alone doesn't.

CBIC (Central Board of Indirect Customs) publishes Advance
Rulings — real cases where Indian exporters asked customs
authorities "what is the HS code for my product?" and got
an official legally binding answer.

Adding these means the system can surface:
"A customs authority previously ruled on a similar product.
Here is what they decided and why."

That's how a CHA actually works — by precedent.

---

# CHAPTER 7 — BUILDING THE FULL CORPUS
*March 28, 2026 — in progress*

## What Is Happening Right Now

ChromaDB is being rebuilt from scratch with three collections:

**Collection 1 — hs_codes (legacy, 62 docs)**
The original small corpus. Kept for backward compatibility.
Will be deprecated once hs_codes_full is validated.

**Collection 2 — hs_codes_full (target: 17,000+)**
Full USITC HTS Excel ingested.
Each document: hs_code + description + chapter_notes +
search_text (combined for embedding).

**Collection 3 — cbic_rulings (220 synthetic initially)**
CBIC Advance Ruling structure loaded with synthetic data
for pipeline testing. Real rulings to be scraped next.

## What the Build Step Is Actually Doing

```
For each of 17,000 tariff lines in USITC HTS Excel:

  READ:
    hs_code:     "6206"
    description: "Women's blouses, shirts and shirt-blouses"
    chapter:     "62"

  BUILD search_text:
    "6206 Women's blouses shirts shirt-blouses woven
     Chapter 62 garments women's clothing export India
     kurta blouse top women's wear cotton silk"

  EMBED (BGE-small-en-v1.5):
    search_text → [0.23, -0.11, 0.87, 0.44, ... × 384 numbers]
    These 384 numbers capture the MEANING of the text.

  STORE in ChromaDB:
    {
      hs_code: "6206",
      vector: [384 numbers],
      text: "Women's blouses...",
      chapter_notes: "Note 1 to Chapter 62..."
    }

17,000 rows × (read + embed + store) = 10-20 minutes
This runs ONCE. Every query after uses stored vectors.
```

## What Happens at Query Time

```
User: "blue mirror kurta cotton women XL"

Step 1 — extract_materials node (LLM):
  "woven cotton fabric, embroidered with mirrors"

Step 2 — analyze_function node (LLM):
  "women's outer garment, upper body, festive occasion wear"

Step 3 — retrieve_hs_codes node:
  Query ChromaDB with enriched description
  BGE-small converts query → vector
  ChromaDB finds 20 nearest stored vectors
  Cross-encoder reranks 20 → top 5
  Returns: 6206, 6211, 6204, 6214, 6205

Step 4 — retrieve_precedents node (NEW):
  Query CBIC rulings for similar products
  Returns: 3 most relevant classification precedents

Step 5 — classify_product node (LLM):
  Input: top 5 candidates + chapter notes + precedents
  Reasoning: function first → material → notes → reject others
  Output: hs_code + confidence + reasoning

Step 6 — compute_duty node (deterministic, no LLM):
  duty_rate × CIF + VAT + MPF/HMF = landed cost
```

Before this build: Step 3 searched 52 documents.
After this build: Step 3 searches 17,000+ documents.

## The Two Canary Tests (Already Passing Pre-Eval)

Before running the full 50-product eval, Cursor tested
two specific failures:

**"Darjeeling First Flush Green Tea"**
Before: 0910 (spices) — 0902 (tea) not in corpus
After:  0902.20, 0902.10, 0902.30 in top 5 ✅

**"Kerala Organic Coconut Oil"**
Before: 3301 (essential oils) — 1513 not in corpus
After:  1513.19, 1513.11 at top ✅

These were pure data gaps. Fixed by adding the data.
Not by changing the model. Not by changing the prompt.

## Wall Hit: The DATA_DIR Typo

During this build, Cursor found `DATA_DIR=./datav` in .env
(extra 'v' — typo). The app was looking for a folder
that didn't exist. Corpus builds would have written to
the wrong location. Queries would have found an empty
vector store at runtime, failing silently.

**Fix:** Changed to `DATA_DIR=./data`

**Lesson:** Silent configuration bugs are the hardest
to debug in AI systems because failures look like
model problems. The model returns bad results →
you assume the model is wrong → you tune the model
→ nothing improves → you eventually discover the
corpus was never loaded. Always verify data paths
before tuning any component.

---

# CHAPTER 8 — WALLS HIT: COMPLETE LOG
*Every obstacle, in order, with fix and lesson*

## Wall 1 — .env editing confusion in nano
**Session:** March 28, 2026
**What happened:** Needed to add ANTHROPIC_API_KEY to .env.
Used nano (terminal text editor). "cat .env" command
accidentally got typed and saved as a line in the file.
python-dotenv parse error on every server start:
"could not parse statement starting at line 7"

**Fix:** Opened nano again, deleted the errant line,
re-saved with Ctrl+O → Enter → Ctrl+X.

**Better approach:**
```bash
echo "ANTHROPIC_API_KEY=sk-ant-..." >> .env
```
One line. No editor. No confusion.

## Wall 2 — Port 8000 already in use
**What happened:** Tried to start the server a second time.
"[Errno 48] error while attempting to bind on address
('127.0.0.1', 8000): address already in use"

**Fix:** Server was already running. No restart needed.
Open a second terminal for the eval.

**Better approach:**
```bash
python3 -m uvicorn src.main:app --host 127.0.0.1 --port 8000 &
```
The `&` runs the server in the background. One terminal
handles both server and eval.

## Wall 3 — uvicorn command not found
**What happened:** `uvicorn` as a direct command failed.

**Fix:** Use `python3 -m uvicorn` prefix.
The module is installed in the Python environment
but not in the system PATH as a standalone command.

## Wall 4 — Three eval runs, identical accuracy
**What happened:** After 5 significant changes + 1 round
of targeted prompt rules, accuracy stayed at exactly
32/50, 64%. Different failures each time but same number.

**Initial misdiagnosis:** We thought more prompt rules
would fix it.

**Actual diagnosis:** Corpus was the bottleneck.
52 documents. For many products the correct answer
simply was not in the retrieval window. Prompt engineering
cannot fix missing data.

**Fix:** Full 17,000-line corpus ingestion.

## Wall 5 — Eval validity (the one that cost the most time)
**What happened:** Three rounds of changes, no improvement.
We were tuning against a 50-product synthetic fixture —
essentially teaching the model the answers to our own test.

**The signal we missed:** "5 fixed, 5 broken" across
multiple iterations = redistribution of error, not learning.

**Fix:** New eval methodology:
- 3-tier eval (Gold/Real-world/Adversarial)
- Locked 20% test set never used for tuning
- Real-world descriptions from CBIC rulings and Zauba Corp
- Input variation testing per product

## Wall 6 — DATA_DIR typo (.datav vs .data)
**What happened:** .env had `DATA_DIR=./datav`. Corpus builds
would have written to a non-existent folder. Silent failure.

**Fix:** `DATA_DIR=./data`

**Lesson:** Check all path configurations point to
directories that actually exist before running any build.

---

# CHAPTER 9 — META-LESSONS
*What building Landed taught us about AI product development*

## Lesson 1 — Data problems cannot be solved with prompt engineering
The single most important lesson. We spent significant time
tuning prompts when the fundamental problem was that the
correct answer wasn't in our retrieval corpus.
Prompt engineering optimises a system. It cannot add
information that isn't there.

## Lesson 2 — Validate the foundation before tuning components
Before changing any LLM prompt, embedding model, or
retrieval strategy — verify that the data layer contains
the information needed to answer correctly.
Run: "Is the correct HS code for this product even
in our ChromaDB corpus?" before tuning anything.

## Lesson 3 — "5 fixed, 5 broken" is a stop signal
When changes don't move the overall accuracy number
but change which things fail, you are not improving
the system. Stop. Diagnose the root cause.
This pattern means you're optimising locally
(fixing the specific things you tested) rather than
improving globally (the general capability).

## Lesson 4 — Get a second opinion before over-indexing on your diagnosis
We brought in a second LLM to assess the system after
three rounds of no improvement. It identified the corpus
gap more sharply than we had. An outside perspective
with no attachment to what you've already built is
genuinely valuable — not just validation.

## Lesson 5 — Document what exists, not what you designed
The design document said FAISS, Claude Sonnet, 3 agents.
The codebase had ChromaDB, Groq Llama-3.1-8b, 6 nodes.
In AI development, systems evolve through experimentation.
The spec must be updated from the codebase, not the other way.

## Lesson 6 — The positioning must match the actual accuracy
At 64% on synthetic data (lower on real data), the product
is not a "classification engine." It is a "classification
assistant — advisory, verify with your CHA before filing."
That's not a weakness. It's commercially honest and
builds trust better than overclaiming.

## Lesson 7 — Silent configuration bugs look like model problems
DATA_DIR pointing to wrong folder → model returns bad
results → you assume the model is wrong → you tune the model.
Always verify infrastructure before debugging model behaviour.

---

# CHAPTER 8 — THE CONFIDENCE PARSER BUG
*March 28, 2026 — the regression that taught us to test incrementally*

## What Happened

After the corpus fix (52 → 11,476 documents), accuracy jumped
from 64% to 74%. Confirmed. Corpus was the bottleneck.

Then Cursor wired in the new nodes — retrieve_precedents,
chapter_notes_context injection into the prompt, updated
JSON output format with new fields (function_determination,
material_determination, chapter_notes_check, rejected_candidates).

Ran eval again. **56%. Down from 74%.**

Every single failure had **confidence: 35%**.
Including "Pure Silk Banarasi Saree" — 95% confident
in every previous run. Trivially easy product.

## The Diagnosis

A model doesn't suddenly become uncertain about silk sarees.
35% confidence on every product — easy and hard alike —
is not a model problem. It is a parsing bug.

**What actually happened:**
The new classification prompt output format added new fields:
```json
{
  "hs_code": "5007",
  "confidence": 0.95,
  "function_determination": "...",
  "material_determination": "...",
  "chapter_notes_check": "...",
  "rejected_candidates": [...],
  "reasoning": "..."
}
```

The confidence parser in nodes.py was written for the old
format. When it encountered the new fields it couldn't
parse correctly and fell back to a hardcoded default: 0.35.

**Why 35% specifically:**
0.35 was the fallback/default value in the parser when
JSON extraction failed. Not a meaningful confidence score —
just the value that gets returned when parsing breaks.

**The signal that made diagnosis fast:**
Uniform 35% across easy AND hard products.
If the model was genuinely uncertain, hard products
would show low confidence, easy ones would show high.
Uniform = parser returning a default, not model reasoning.

## The Fix

Update JSON parser in classify_product node to correctly
extract confidence from the new output format regardless
of what other fields are present.

## The Lesson: Test Each Change in Isolation

We made multiple changes simultaneously:
- New corpus (11,476 docs) ← this worked
- New prompt format (additional JSON fields) ← this broke parser
- New nodes (retrieve_precedents)
- New state fields (chapter_notes_context, precedents)

Because we combined everything, we had to diagnose which
change caused the regression. If we had run eval after
each individual change, the parser bug would have been
caught immediately when we changed the prompt format.

**The rule going forward:**
One change → eval → confirm → next change.
Slower. But each change's impact is measurable and
regressions are immediately attributable.

In AI systems this matters more than in traditional
software because changes interact in non-obvious ways.
Prompt change + new retrieval layer + new output format
combined can produce failures that none of the individual
changes would cause alone.

## Status
Cursor fixing the confidence parser now.
Expected: accuracy returns to 74%+ after fix,
with chapter notes and precedents adding on top.

---

# CHAPTER 9 — THE CBIC SCRAPER WALL
*March 29, 2026 — government databases are messier than expected*

## What We Were Building

The CBIC (Central Board of Indirect Customs) Advance Ruling
database is the best available ground truth for HS classification
of Indian export products. Each ruling contains a real product
description submitted by an Indian exporter and an officially
ruled HS code from customs authorities.

We built scripts/scrape_cbic_rulings.py and collected 119 files
into data/cbic_rulings_real/.

## The Wall

Before running the eval, we checked the first ruling:

```
ruling_id: "AAR_No.20_/AP/GST/2021dated__15.07.2021"
product_description: "electrification work for Andhra Pradesh
Eastern Power Distribution Company..."
```

This is not a customs classification ruling for an exported
physical product. It is a **GST service tax ruling** about
construction and electrification services.

CBIC publishes multiple types of advance rulings:
- GST rate rulings (what GST rate applies to a service?)
- GST classification rulings (is this goods or service?)
- Customs classification rulings (what HS code for this product?)
- Customs valuation rulings (what is the customs value?)

We needed only the third type. The scraper collected all types
because the CBIC database mixes them without clear categorisation.

## Why This Matters

Running eval against wrong-category rulings would have given
us a completely meaningless accuracy number. The system would
have been asked to classify "electrification work" as an HS code
— which is impossible and irrelevant.

We caught this by checking the first ruling preview before
running the full eval. This is why the "check single example
before running full pipeline" rule exists.

## The Diagnosis

The CBIC GST advance ruling portal (cbic-gst.gov.in) is primarily
for GST rulings, not customs classification. The scraper found
rulings here but most are GST service/rate determinations.

For customs classification rulings specifically, the right
source is the CBIC customs portal, not the GST portal:
- Wrong: cbic-gst.gov.in (GST rulings)
- Right: cbic.gov.in/customs (customs classification rulings)

Additionally, filtering signals for correct rulings:
- WRONG: "electrification", "works contract", "service",
         "GST rate", "exemption", "software", "manpower"
- RIGHT: chapter numbers (62, 71, 09), "HS code",
         "tariff heading", "classification", physical
         product descriptions

## The Fix

1. Filter existing 119 rulings — keep only physical export goods
2. If filtered set < 50, scrape from customs-specific URLs
3. Rebuild eval split from filtered rulings only
4. Check first 10 rulings manually before running eval

## The Lesson

**Government databases mix content categories without clear
labels.** Never assume all results from a government database
match your query. Always inspect a sample before processing
the full dataset.

This applies broadly in AI product development:
- Always inspect sample data before building a pipeline on it
- A wrong ground truth dataset is worse than no dataset
- Check before you eval — don't discover the problem
  after a 45-minute run

## Status
Cursor filtering existing rulings and rebuilding eval split.
Will report how many valid rulings remain.

---

# CHAPTER 14 — THE LANGUAGE REGISTER PROBLEM
*April 5, 2026*

## What we were trying to do

We needed **ground truth** at scale: real product text **with** correct HS codes, split by commercial segment (garments, jewellery, handicrafts, etc.), so we could trust accuracy numbers before shipping.

We ingested **Seair**-style export tables: “Bill of entry” **Item Description** plus **CTH / HS** as declared on shipments.

## What we discovered

**Formal trade declarations and Shopify product copy are different languages — not dialects, registers.**

- **Seair** (and similar customs-derived sources): short, port-facing lines — abbreviations, invoice references, duty-leaning phrasing (“articles of brass…”, “p/l ladies kurta…”). This is **formal trade register**.
- **Our product** reads **Shopify** carts: marketing titles, emoji-adjacent tone, incomplete specs, informal material claims. This is **informal D2C register**.

The **same physical good** can be described in ways that embed completely different cues for retrieval and for the LLM. A model tuned (implicitly) on informal listings will not get the same score on declaration text, and **vice versa**.

## What we measured

We built **clean v2 segment fixtures** (after filtering obvious Seair pollution) and ran Groq-only evals.

**Illustrative segment results on that formal Seair-heavy slice:**

- **Garments:** ~48.8% HS4 on clean v2 (many lines are inherently chapter-noisy: saree vs fabric vs made-up garment).
- **Handicraft:** ~32.0% HS4; a large block sits on **7419 vs 8306** for brass — a **genuine tariff judgment call**, not a single universal label.
- **Jewellery:** ~72.7% HS4 — relatively stable on that run.

**Crucially:** those percentages answer “how do we do on **declaration language**?” They do **not** answer “how do we do on **Shopify**?”

The numbers that **do** map to the product today sit on **informal** evals:

- **~62%** on informal / variant fixtures.
- **~76%** on the synthetic 50-product set (curated informal descriptions).

## What we got wrong (before this chapter)

We briefly treated **“more real HS rows from trade data”** as automatically closer to product truth. **Source register matters more than row count.** A thousand Seair lines in the **wrong register** mis-rank how ready we are for D2C.

## What we learned

1. **Seair** remains valuable for **tariff stress tests** and **precedent-adjacent** language — not as the **primary accuracy headline** for a Shopify-integrated product.
2. **Etsy** (once API access is approved) is a better public target for **informal listing + HS** pairs for international listings.
3. The **central thesis holds:** **Shopify cart → HS code → landed cost.** The eval stack must prioritize **the same register** as the cart.

## Status

- **Etsy API:** pending approval; then build informal ground truth.
- **Shopify-facing endpoint:** next canonical input path.
- **Beta cohort:** five Indian D2C brands for real-register validation.

---

# APPENDIX A — TECHNOLOGY DECISION SUMMARY

| Component | Chosen | Alternatives | Why chosen |
|-----------|--------|-------------|------------|
| Vector DB | ChromaDB | Pinecone, Qdrant, FAISS, pgvector | Free, local, persistent, simple |
| Embedding | BGE-small-en-v1.5 | MiniLM, OpenAI ada-002, BGE-large | Best quality/cost/speed for domain retrieval |
| Reranker | ms-marco-MiniLM-L-6-v2 | Cohere Rerank, ms-marco-electra | Free, local, good quality |
| LLM (standard) | Groq Llama-3.1-8b | GPT-4o, Claude Sonnet, Gemini | Free tier, fast, sufficient for dev |
| LLM (fallback) | Claude Haiku | GPT-4o-mini, Gemini Flash | Best quality/cost for retry path |
| Orchestration | LangGraph | LangChain, CrewAI, AutoGen | Deterministic routing, testable |
| API framework | FastAPI | Flask, Django | Modern, async, auto-docs |
| Classification approach | LLM + RAG | Fine-tuned ML classifier | No labelled data available |

---

# APPENDIX B — ARCHITECTURE VERSIONS

## V1 (designed, March 2026)
3 agents: Classifier → FTA → Cost
Vector store: FAISS (designed)
LLM: Claude Sonnet (designed)
Corpus: Not specified
FTAs: 5 (designed)

## V2 (built and discovered, March 2026)
6 nodes: extract → analyze → retrieve → classify → verify → duty
Vector store: ChromaDB with all-MiniLM-L6-v2
LLM: Groq Llama-3.1-8b + Claude Haiku on retry
Corpus: 52 documents (gap identified)
FTAs: 2 (UAE CEPA + AU ECTA)
Countries: US, UAE, UK, AU, SA

## V3 (in progress, March 2026)
New: Full 17,000-line corpus with Chapter Notes
New: retrieve_precedents node (CBIC Advance Rulings)
New: 3-tier eval with locked test set
New: Real-world descriptions from Zauba Corp
Fix: Verify node to be replaced
LLM upgrade path: Groq → Claude Sonnet when margins support

---

# APPENDIX C — INTERVIEW NARRATIVE

## The Version That Gets You Hired

"I built Landed to solve HS classification for Indian D2C
exporters — a problem global tools like Zonos haven't solved
because their training data is Western import flows.

The interesting part isn't what we designed. It's how the
architecture evolved when we hit walls.

We built a 6-node LangGraph pipeline — extract materials,
analyze function, retrieve from ChromaDB, classify with LLM,
verify, compute duty. Ran the first eval. 64% accuracy on
a 50-product test set.

We made 5 significant changes: better embedding model,
cross-encoder reranker, chain-of-thought prompt, Claude Haiku
fallback, query logging. Result: still 64%. Exactly 5 failures
fixed, 5 new failures introduced.

That pattern — net zero despite significant changes —
is the signal that you're reshaping decision boundaries,
not improving the system. We got a second LLM assessment.
Its diagnosis: we were trying to solve a data and retrieval
problem with prompt engineering.

The root cause: our ChromaDB corpus had 52 documents.
The full ITC-HS schedule has 17,000+ tariff lines. For many
products the correct HS code literally wasn't in our retrieval
window. 'Darjeeling First Flush Green Tea' returned the spices
heading (0910) because tea (0902) wasn't in the corpus.

The current build: full 17,000-line corpus ingestion with
Chapter Notes embedded in each document, plus a second
retrieval layer over CBIC Advance Rulings — real
classification precedents from Indian customs authorities.

The meta-lesson: in AI product development, data problems
cannot be solved with prompt engineering. I learned this
the hard way by spending a week on prompts before diagnosing
the corpus gap."

## Technology Questions You'll Get Asked

**"Why ChromaDB over Pinecone?"**
ChromaDB runs locally — zero cost during development.
Pinecone is $70+/month minimum. At our stage, we're not
paying for infrastructure we don't need. Migration to
Qdrant at production scale is straightforward.

**"Why not just fine-tune a classifier?"**
No labelled training data. We have zero examples of
(Indian product description → correct HS code) pairs.
LLM + RAG works without labelled data. Fine-tuning
is the Phase 3 plan once we have 5,000+ corrections
from real users.

**"Why Groq Llama-3.1-8b?"**
Free tier is 14,400 requests/day — effectively unlimited
for development. Groq's LPU hardware makes inference
3-5x faster than GPU. Sufficient quality when retrieval
context is good. Claude Haiku on retry for hard cases.
Claude Sonnet when we have paying users and can afford it.

**"What's the accuracy?"**
Honest answer: 64% on a synthetic 50-product eval,
which we now know is invalid. We're rebuilding with
a 17,000-line corpus and a real-world eval from CBIC
Advance Rulings. The target is 80%+ on real-world data.
Current positioning: advisory only, verify with CHA.

---

*Last updated: April 5, 2026*
*Next update: After Etsy API ground truth + Shopify input path*
