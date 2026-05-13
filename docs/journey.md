# Landed — The Full Journey
## From Hypothesis to Agentic Architecture: Every Decision, Every Wall, Every Pivot

*Author: Kartheek*
*Started: March 2026 | Last updated: April 13, 2026*
*This is the real story. Not the polished version.*

---

> The purpose of this document is not to show what worked.
> It is to show why each decision was made, what broke,
> how we diagnosed it, and what we changed.
> Anyone can describe a system that runs.
> The signal is whether you can explain why it fails
> and what you did about it.

---

# TABLE OF CONTENTS

1. [The Problem — What We Saw at FedEx](#chapter-1)
2. [Why HS Codes Are Specifically Broken for Indian Exports](#chapter-2)
3. [The Architecture — How We Designed the System](#chapter-3)
4. [Every Technology Choice and Why](#chapter-4)
5. [The First Accuracy Crisis — 64% and What That Number Actually Meant](#chapter-5)
6. [The Corpus Crisis — 52 Documents vs 17,000 Tariff Lines](#chapter-6)
7. [The Railway Deploy — Six Fixes in One Day](#chapter-7)
8. [The AJVC Pitch — What We Said and What It Forced Us to Think About](#chapter-8)
9. [The Natural Language Problem — The Bug That Defined the Product](#chapter-9)
10. [The Confidence Calibration War — Four Attempts to Fix One Number](#chapter-10)
11. [The Product Moat Insight — From Tool to Insurance Layer](#chapter-11)
12. [The Expected Loss Framework — Why This Changes Everything](#chapter-12)
13. [What We Discarded and Why](#chapter-13)
14. [What We Embraced and Why](#chapter-14)
15. [Where We Are Today — System State as of April 13, 2026](#chapter-15)
16. [What Comes Next](#chapter-16)
17. [The Zonos Trap and the Oracle Question](#chapter-17)
18. [Hard Thinking: What Are We Actually Building?](#chapter-18)

---

<a name="chapter-1"></a>
# CHAPTER 1 — THE PROBLEM: WHAT WE SAW AT FEDEX

## The Decade Before This

I spent a decade in logistics. The last meaningful stretch was at FedEx Innovation Labs, where the job was to sit across the table from Indian D2C sellers on one side and a global logistics company on the other and figure out what was not working.

The answer was always the same. The sellers had world-class products. Customers in the US and UAE wanted to buy them. Shipments would go out. Then — somewhere between checkout and doorstep — something would break. A customs bill the buyer wasn't expecting. A parcel held at the border. A return that cost more in freight than the product was worth. A customer who never came back.

What FedEx could fix was the logistics execution. What nobody could fix was the intelligence layer in front of logistics: knowing, before you ship, exactly what will happen at the border and what it will cost the buyer.

## The Specific Problem: DDU vs DDP

When a cross-border parcel arrives at customs, one of two contractual terms applies:

**DDU — Delivered Duty Unpaid.** The parcel arrives. The buyer gets a surprise notification: "Pay ₹X before we release your order." Roughly 30-40% of buyers in this situation abandon the parcel. The seller loses the product, the shipping cost, and the customer relationship. In one session at FedEx Innovation Labs, a handicraft seller from Jaipur told me he had written off three returned shipments from the UK in a single month because the reverse logistics cost exceeded the product value.

**DDP — Delivered Duty Paid.** The seller calculates duty before shipping, charges the buyer upfront at checkout, pre-pays duty on their behalf. The buyer receives their order. No surprises. Brands that switch to DDP see 15-30% conversion lift. Not because their products improved. Because the anxiety at checkout disappeared.

## Why DDP Requires HS Codes

DDP requires knowing, with confidence, what duty will apply to your specific product in a specific destination country. That requires an HS code — the 6-to-10 digit tariff number that:
- Determines the import duty rate at destination
- Determines FTA eligibility (which preferential rate applies under India-UAE, India-Australia, etc.)
- Determines whether de minimis threshold exempts the shipment
- Determines what documentation is required (FSSAI, CE, FDA registration)

Getting it wrong means: wrong duty charged, wrong FTA rate claimed, shipment held, potential audit.

**The gap:** Every major platform (Zonos, Avalara, Shopify Markets) has solved DDP for Western brands selling Western products. None of them have solved it for Indian product categories. "Block printed cotton kurta with mirror work" is not in Zonos' training data. "Organic moringa powder with FSSAI certification" is not in Avalara's lookup tables.

This is the gap Landed is built to close.

---

<a name="chapter-2"></a>
# CHAPTER 2 — WHY HS CODES ARE SPECIFICALLY BROKEN FOR INDIAN EXPORTS

## The Five Structural Reasons

**Reason 1: The HS dictionary is in rigid English.**
The Indian tariff schedule (ITC-HS) is written in legal English: "Woven fabrics of cotton, containing 85% or more by weight of cotton, weighing not more than 200g/m²." A D2C seller types: "chikankari kurta set." These two things need to be matched. Nothing in the tariff system helps with that translation.

**Reason 2: Indian product categories use informal, regional, craft-specific language.**
"Nariyal tel" (Hindi for coconut oil). "Jantikalu" (Telugu for a fried chickpea snack). "Dokra figurine" (Chhattisgarh lost-wax brass casting). "Phulkari dupatta" (Punjab embroidery). None of these terms appear in any tariff database anywhere. A seller types what they sell. The system needs to know what that actually is.

**Reason 3: Indian craft items sit in genuinely ambiguous classification territory.**
A marble chess set could be: HS 9504 (games and sports articles) because it is a chess set, OR HS 6802 (worked stone articles) because the primary value is the marble craftsmanship, not the game function. Both are defensible. Indian customs authorities have ruled both ways on similar products. This ambiguity is real, not a technical failure.

**Reason 4: FTA eligibility is compound and shifting.**
India has active FTAs with UAE (CEPA), Australia (ECTA), and others coming. The preferential rate under an FTA depends on: the HS code, the country of destination, the rules of origin (how much value is added in India), and whether a Certificate of Origin is attached. No static lookup table handles this correctly. It requires reasoning.

**Reason 5: The cost of being wrong is asymmetric.**
A wrong HS code at checkout can mean: 0% duty claimed when 12% applies (₹600 undercharge on a ₹5,000 product), a shipment held at US CBP for compliance review, or an export document rejected by Indian customs. The consequences of errors are not uniform. Some wrong codes are harmless (adjacent headings, same duty rate). Others are catastrophic (food classified as cosmetics, precious metal classified as base metal).

## What This Means for the System

The system must do more than look up HS codes. It must:
1. Translate informal Indian product language to tariff-relevant concepts
2. Reason through classification rules like a trained customs professional
3. Quantify its own uncertainty honestly
4. Know when not to commit to a high-confidence answer

This is not a retrieval problem. It is a decision-under-uncertainty problem.

---

<a name="chapter-3"></a>
# CHAPTER 3 — THE ARCHITECTURE: HOW WE DESIGNED THE SYSTEM

## The Design Principle: E[L] = P(error) × Cost(error) + C_compute

Before we chose any technology, we defined the objective function.

The system is not trying to minimise API cost. It is not trying to maximise speed. It is trying to minimise **expected loss**:

```
E[L] = P(error) × Cost(error) + C_compute
```

Where:
- **P(error)** = probability of classifying the product incorrectly
- **Cost(error)** = the commercial consequence of that wrong classification
  (wrong duty charged, shipment delayed, customer refund, seller fine)
- **C_compute** = the cost of the computation (tokens, latency, API costs)

This creates a trade-off surface:
- When Cost(error) is high (high-value shipment, ambiguous product): spend more compute, use better model, run more verification
- When Cost(error) is low (low-value item, obvious category): simpler pipeline, cheaper model, faster response

**The practical implication:** Multi-step reasoning with verification is not over-engineering. For an Indian exporter shipping a ₹15,000 piece of marble jewellery to the UAE, the cost of a wrong HS code is potentially the entire order value. The extra 3 seconds of pipeline reasoning is worth it.

## The Six-Node Pipeline

The system is structured as a directed graph (using LangGraph) with six nodes that run in sequence, with one conditional retry loop:

```
extract_materials
        ↓
analyze_function
        ↓
web_search_enrichment  ← [added April 13, 2026]
        ↓
retrieve_hs_codes ←────────────────────┐
        ↓                              │ (retry once if
retrieve_precedents                    │  confidence < 0.6)
        ↓                              │
classify_product                       │
        ↓                              │
verify_classification ─────────────────┘
        ↓
compute_duty
        ↓
      END
```

**Why this structure, not three agents or a single LLM call?**

A single LLM call fails because: the LLM doesn't have the tariff database in its context window, and a 17,000-entry tariff database cannot fit in a context window.

Three broad agents fail because: the hard problem is not orchestration, it is getting the right candidates into the context window before the classifier sees them.

The six-node structure forces each step to do exactly one thing:

| Node | Job | Why separate |
|------|-----|-------------|
| extract_materials | Identify what the product is made of | Material drives chapter selection |
| analyze_function | Identify what the product is used for | Function overrides material in classification |
| web_search_enrichment | Resolve unknown product names to known concepts | Corpus is English-only; regional names need translation |
| retrieve_hs_codes | Find the top-5 tariff candidates | Retrieval quality gates everything downstream |
| retrieve_precedents | Find real CBIC rulings on similar products | Precedents are hard evidence, override pure reasoning |
| classify_product | Apply GRI rules to candidates | LLM reasoning with full context |
| verify_classification | Check for common errors | Second pass catches classification traps |
| compute_duty | Deterministic duty + FTA calculation | No LLM needed; pure rules |

**The critical design choice: function before material.**

The classification prompt enforces: determine what the product IS USED FOR before considering what it is MADE OF. This mirrors the General Rules of Interpretation (GRI) used by customs authorities worldwide.

A comb is always HS 9615 — whether it is made of wood, plastic, or ivory. A bag is always HS 4202 — whether it is made of cotton, leather, or jute. A chess set is usually HS 9504 — unless the marble craftsmanship is the primary value, in which case it might be HS 6802.

Encoding this rule structurally (not just as a prompt instruction) was the key accuracy improvement in the first build.

---

<a name="chapter-4"></a>
# CHAPTER 4 — EVERY TECHNOLOGY CHOICE AND WHY

## Vector Database: ChromaDB

**What a vector database does:** Instead of exact keyword matching, it stores text as mathematical vectors that capture meaning. "Embroidered cotton kurta" and "chikankari fabric garment" become vectors that are close together in mathematical space, even though no words match.

**Options evaluated:** Pinecone, Weaviate, Qdrant, FAISS, pgvector, ChromaDB.

**Why ChromaDB:** Zero cost, persistent to disk (FAISS loses data on restart), simple API, easy migration to Qdrant at scale. At our stage, paying $70/month for Pinecone before having a single paying user is not rational.

**Why not FAISS** (our original design): FAISS lives in memory. Every server restart requires rebuilding the index from 17,000 documents — takes minutes. ChromaDB persists the index to `data/chroma_db/`. Build once, query forever.

## Embedding Model: BAAI/bge-small-en-v1.5

**What an embedding model does:** Converts text to vectors. Every document in ChromaDB is stored as a vector. Every query is converted to a vector. Similarity = closeness of vectors.

**Options evaluated:** OpenAI text-embedding-ada-002, MiniLM-L6-v2, BGE-small, BGE-large, Voyage.

**Why BGE-small:** 33MB, free, runs locally, consistently outperforms MiniLM on domain-specific retrieval (academic benchmarks). Actually smaller than MiniLM while being more accurate for technical text.

**Why not OpenAI embeddings:** Every query would cost money. During development and eval (hundreds of embedding calls per run), this adds up fast. Free local model for development; potential cloud upgrade if quality gap justifies it in production.

**The discovered limitation:** BGE-small is trained on English text. Regional Indian product names ("nariyal tel", "nalgonda gegulu", "jantikalu") produce high cosine distances even when the product is common. This limitation drove the need for `web_search_enrichment` and the confidence cap.

## Two-Stage Retrieval: Bi-encoder + Cross-encoder

**The architecture:**
```
BGE-small (bi-encoder) → top 20 candidates in milliseconds
        ↓
ms-marco cross-encoder → reranked top 5 with precise scoring
        ↓
LLM classifier with top-5 context
```

**Why two stages:** A bi-encoder converts query and documents to vectors separately and computes similarity as dot product. Fast — can search 17,000 documents in <50ms. But misses fine-grained interactions between query terms and document content.

A cross-encoder takes the (query, document) pair together and scores them jointly. Much more accurate — but cannot pre-compute. Running it on 17,000 documents at query time would be too slow.

Solution: bi-encoder gets top-20 fast, cross-encoder re-ranks top-20 precisely. Best of both.

**The discovered problem with this architecture:** The reranker changes the order of results. But it does NOT change the cosine distances stored per result. The result at position 0 after reranking is NOT the one with the lowest (best) cosine distance — it is the one the cross-encoder judged most relevant. This distinction matters for confidence calibration. (See Chapter 10 for how this caused weeks of confusion.)

## Orchestration: LangGraph

**Why not plain LangChain:** LangChain is for A→B→C sequential chains. Our pipeline needs conditional routing and retry loops. LangGraph provides explicit, code-defined routing that the LLM cannot override.

**The key principle:** LLMs reason at nodes. The graph structure controls flow. This is not "agents deciding what to do." This is engineers controlling what agents are allowed to do.

**Why not CrewAI/AutoGen:** We want deterministic, testable pipelines. Free-form agent collaboration is the wrong paradigm when the failure mode is "skipped the duty calculation step."

## LLM Strategy: Groq Llama-3.1-8b → Haiku (fallback) → Sonnet (target)

**Current:** Groq Llama-3.1-8b-instant for all steps except the retry path.
- ~$0 (free tier, 14,400 req/day)
- Fast (Groq's LPU hardware, 3-5x faster than GPU)
- Sufficient when retrieval context is good

**Retry path:** Anthropic Haiku.
- ~$0.0004/call
- Meaningfully better at structured reasoning than 8B models
- When Groq fails once, Haiku gets the second attempt

**Production target:** Anthropic Sonnet on the classification step.
- ~$0.015/call
- Correctly identifies regional Indian product names (cultural knowledge in training data)
- Better calibrated uncertainty (doesn't always return 0.95 confidence)

**The decision logic:** Groq Llama-3.1-8b is the economy-class flight. It gets you there most of the time. But it doesn't know what "nalgonda gegulu" is, and when it doesn't know, it guesses confidently. Sonnet would correctly say "this is a traditional Telangana snack made from chickpea flour." That knowledge difference matters for exactly the products where Indian exporters need help most.

**When to make the switch:** After measuring how much of the accuracy gap is corpus-quality vs model-quality. The corpus improvement came first (17,000 lines). The model upgrade comes when we can measure its isolated contribution.

---

<a name="chapter-5"></a>
# CHAPTER 5 — THE FIRST ACCURACY CRISIS

## The 64% Number

After building the pipeline, we ran the first proper evaluation: 50 products with known ground-truth HS codes, scored on exact 4-digit chapter match.

Result: **64% accuracy.**

This sounded reasonable. It was not. Here is why the number was misleading:

## The Overfitting Problem

The eval set was built from the same source as the training corpus. We were testing the system on products it had effectively already seen in a different form. This is the ML equivalent of memorising exam questions.

When we ran the same pipeline on **informal product descriptions** — the kind a D2C seller actually types into a Shopify product page — accuracy dropped to ~45%.

**"ladies stretchable top export piece"** — this is how a Surat textile exporter actually describes a garment. Not "women's blouse, cotton, woven, not embroidered." The pipeline did not know how to bridge this gap.

## The Root Cause: 52 Documents vs 17,000 Tariff Lines

The original corpus had 52 HS code documents. The full Indian tariff schedule has approximately 17,000 tariff lines. We were classifying against 0.3% of the relevant search space.

When a query returns no good match (because the right answer isn't in the corpus), the LLM has two options:
1. Return low confidence and ask for clarification
2. Hallucinate a plausible-sounding answer with high confidence

Groq Llama-3.1-8b consistently chose option 2.

**The fix:** Build the full corpus. Scripts in `scripts/build_full_corpus.py` and `scripts/build_indian_export_hs_codes.py` reconstructed the corpus from the official ITC-HS tariff schedule, enriched with:
- Indian craft terminology (kundan, meenakari, chikankari, bidri, etc.)
- Common D2C product names per HS heading
- Chapter notes in structured JSON
- Classification disambiguation notes

Result: 11,480 documents in ChromaDB. Accuracy on informal descriptions improved meaningfully.

**What this taught us:** In an AI system, retrieval quality gates everything. A better model on a worse corpus loses to a simpler model on a better corpus. Fix the data before fixing the model.

---

<a name="chapter-6"></a>
# CHAPTER 6 — THE CBIC PRECEDENT LAYER

## What CBIC Rulings Are

CBIC (Central Board of Indirect Taxes and Customs) issues Advance Rulings — formal decisions by customs authorities on how specific products should be classified. These are not opinions. They are legal precedents.

When CBIC rules that a "marble chess set" should be classified as HS 6802 (worked stone articles) rather than HS 9504 (games) because the marble craftsmanship is the primary commercial value — that ruling overrides any LLM reasoning.

## The Wall We Hit

Building the CBIC precedent corpus required scraping rulings from the CBIC website. The rulings are inconsistently formatted PDFs. The product descriptions in the rulings use legal language that doesn't match how D2C sellers describe their products.

The technical challenge: connecting "marble chess set sold on Etsy for $150" to the CBIC ruling on "articles of natural stone — decorative chess pieces, classified under heading 6802 as worked stone" requires bridging an informal description to legal language.

**The solution:** A second ChromaDB collection (`cbic_rulings`) embedded with search text built from: the product description in the ruling + the HS code ruled + the key reasoning. The `retrieve_precedents` node searches this collection and passes up to 3 relevant rulings as additional context to the classifier.

**The honest limitation:** The CBIC ruling corpus is incomplete. We have the structure and the ingestion pipeline. The volume of rulings grows as more become available.

---

<a name="chapter-7"></a>
# CHAPTER 7 — THE RAILWAY DEPLOY: SIX FIXES IN ONE DAY

## What Railway Is

Railway is a platform-as-a-service (like Heroku) that runs Python applications on ephemeral containers. "Ephemeral" means: every time the container restarts, the disk is wiped. Any data you stored to disk is gone.

This matters because ChromaDB persists its index to disk. On Railway, that disk disappears on every restart.

## The Six Problems

The Railway deploy required six separate fixes in sequence:

**Fix 1 — Python version.** Railway's Python runtime specifier requires `3.11.0` not `3.11`. A small format difference that caused the build to fail silently.

**Fix 2 — requirements.txt.** Railway does not use `pyproject.toml` by default. Required generating a flat `requirements.txt` with every dependency pinned.

**Fix 3 — Corpus rebuild on cold start.** On every Railway restart, ChromaDB is empty. The fix: on startup, check if the corpus has < 1,000 documents. If so, rebuild from the JSON files in `data/hs_codes_full/`. This runs as an async background task so the health endpoint responds immediately while the corpus builds.

**Fix 4 — Lazy imports.** PyTorch and sentence-transformers are large libraries. Importing them at module load time made the server take 90+ seconds to start, failing Railway's health check timeout. Fix: lazy imports — `from src.rag.vector_store import ...` inside functions, not at the top of files.

**Fix 5 — Health endpoint.** Railway requires a `/health` endpoint that responds within seconds. The original `/ping` route had no HEAD method. Added dedicated `/health` and `/api/v1/health` routes that return immediately without touching ChromaDB or the LLM.

**Fix 6 — PORT environment variable.** Railway injects the port as `$PORT`. The server was hardcoded to port 8080. Changed `Procfile` to: `web: uvicorn src.main:app --host 0.0.0.0 --port $PORT`.

## The Pattern These Fixes Reveal

Each fix was a gap between "works on my Mac" and "works on ephemeral cloud infrastructure." The pattern:
- Local: persistent disk, long startup time acceptable, single process, no health checks
- Production: ephemeral disk, fast startup required, health checks mandatory, PORT is dynamic

This is not a Landed-specific lesson. This is the standard gap between local development and cloud deployment.

---

<a name="chapter-8"></a>
# CHAPTER 8 — THE AJVC PITCH: WHAT WE SAID AND WHAT IT FORCED US TO THINK

## The Pitch in One Paragraph

Landed is the intelligence layer for Indian cross-border commerce. We start with landed cost at checkout — converting an Indian seller's informal product description into an HS code, calculating duties under applicable FTAs, and presenting a buyer-facing landed cost with confidence. The product directly impacts checkout conversion. Brands that move to DDP see 15-30% lift. We start here and expand into agentic international returns — the multi-variable decision of whether to return, redirect, re-fulfil, or consolidate — which no platform currently handles intelligently.

## The Video Pitch Moment That Defined the Product

In the video pitch (submitted April 2026), Karthik says:

> *"HSN code dictionary is in a rigid language. It doesn't have a natural language. Probably HSN code might not know a nariyal ka tel or jantikalu, a food from Telangana."*

This sentence — said in the pitch to an investor — turned out to be an exact description of a bug that was live in the system at the time. "Nalgonda gegulu" (a traditional Telangana chickpea flour snack) was being classified as imitation jewellery HS 7117 with **0.95 confidence.**

The pitch accurately diagnosed the problem. The system had not yet solved it.

## What AJVC Was Evaluating

Reading the pitch questionnaire, the evaluation criteria for a pre-revenue technical founder were clear:
- Is the problem real and specific? (Yes — 30+ whiteboard sessions with D2C exporters)
- Is the founder domain-credible? (Yes — decade at FedEx, lived the problem)
- Is the founding team technically credible? (IIT Bombay, 15 years together, CTO with data science background)
- Is the market thesis tight? (Indian digitally-born exports ₹4.7B → ₹22B by 2030)
- Is the wedge measurable? (Yes — DDP conversion lift is directly attributable)

**The key concept we articulated in the application:**

> *"I learnt that it makes sense to design AI systems as an optimisation problem over expected loss rather than as a pure API cost: minimise E[L] = P(error) × Cost(error) + C_compute. When Cost(error) is high, the optimal solution shifts toward multi-step reasoning, retrieval, and verification despite higher compute."*

This framing — which describes exactly why Landed uses a 6-node pipeline instead of a single LLM call — turned out to be the right lens for every subsequent technical decision, including the confidence calibration work.

---

<a name="chapter-9"></a>
# CHAPTER 9 — THE NATURAL LANGUAGE PROBLEM: THE BUG THAT DEFINED THE PRODUCT

## The Bug

**Input:** `{"product_title": "nalgonda gegulu", "price_inr": 200, "destination_country": "US"}`

**Output:** `HS: 7117.90 | Confidence: 0.95 | Label: High confidence — Safe to ship`

**Actual correct classification:** Chapter 19 or 21 — food preparations (chickpea flour snack from Telangana).

The system classified a traditional snack as imitation jewellery with maximum confidence.

## The Root Cause Chain

**Step 1 — extract_materials ran first.**
Groq Llama-3.1-8b was given "nalgonda gegulu" with no description. It had never seen this term in training. It guessed: `primary_material: "copper", craft_technique: null`.

**Step 2 — analyze_function ran.**
Given the "copper" material context, it guessed: `primary_function: "decorative_display", category: "statue"`.

**Step 3 — retrieve_hs_codes ran.**
The enriched query now contained: "nalgonda gegulu copper decorative_display statue". This pulled the vector search toward decorative metal articles. Top results: HS 8306 (base metal ornaments), HS 7117 (imitation jewellery). Cosine distances: 0.36-0.37 — below any threshold that would signal poor retrieval.

**Step 4 — classify_product ran.**
Given copper material context + decorative function analysis + top candidates from metal/jewellery chapters, the LLM confidently classified as HS 7117.

**Step 5 — verify_classification ran.**
Verification confirmed the classification (no edge case rules triggered, no chapter note violations). Final confidence: 0.95.

## Why This Is Systemic

"Nalgonda gegulu" is not a one-off edge case. The same failure mode applies to:
- **Pootharekulu** (rice starch sweet from Andhra Pradesh) → classified as something else
- **Jantikalu** (fried rice flour snack, Telangana) → mentioned in the AJVC pitch video
- **Dhokra figurine** (correctly classified as HS 8306 — this was handled correctly)
- Any product name in Telugu, Tamil, Kannada, Marathi that the 8B model has limited knowledge of

The structural vulnerability: when the LLM doesn't know what a product is, it doesn't say "I don't know." It pattern-matches the unfamiliar name to the closest thing it has seen in training, then expresses that guess with high confidence. This is the overconfidence failure mode of small language models.

## The Broader Product Implication

This bug exposed a gap between what the system was designed to do (classify products correctly) and what the product actually needed to do (never confidently mislead a seller).

The system failing silently with 0.95 confidence is worse than the system saying "I don't know — please provide more detail." A seller who sees "High confidence — Safe to ship" on a wrong HS code will ship using that code. They will get fined. They will never use Landed again.

**The design implication:** In any system where the cost of a wrong answer is high, confidence scores are as important as accuracy scores. A wrong answer with 0.5 confidence is better than a wrong answer with 0.95 confidence. At least at 0.5, the seller knows to verify.

---

<a name="chapter-10"></a>
# CHAPTER 10 — THE CONFIDENCE CALIBRATION WAR: FOUR ATTEMPTS

## What We Were Trying to Do

Make the system express genuine uncertainty when it doesn't know what a product is. Specifically: "nalgonda gegulu" should return low confidence (≤0.5), forcing the seller to verify. "Block print kurta" should return high confidence (≥0.85), because the system genuinely knows this product well.

## Attempt 1 — Web Search Enrichment Node

**Idea:** Before retrieval, call DuckDuckGo's Instant Answer API to get a plain-English description of the product. If DDG says "nalgonda gegulu is a traditional fried chickpea flour snack from Nalgonda district, Telangana" — prepend that to the product description. The downstream LLM now has the right context.

**Implementation:** New `web_search_enrichment` node inserted between `analyze_function` and `retrieve_hs_codes`. Calls `https://api.duckduckgo.com/?q={title}+India&format=json`.

**What happened:** DuckDuckGo's Instant Answer API returns results only for Wikipedia-backed topics. "Nalgonda gegulu", "pootharekulu", "jantikalu" — none have Wikipedia pages. API returns empty JSON.

**Verdict:** The node runs, finds nothing, gracefully degrades. It stays in the pipeline because it DOES work for more mainstream products (like "coconut oil" or "block print fabric"). But it cannot solve the niche regional name problem by itself.

**What we kept:** The node is still in the pipeline and enriches product descriptions when DDG has data. Failing gracefully is better than not trying.

## Attempt 2 — Simple Retrieval Distance Cap (threshold: 0.8)

**Idea:** In `verify_classification`, check the cosine distance of the top retrieved chunk. ChromaDB uses cosine distance (0 = identical, 2 = opposite). If the best match has distance > 0.8, the corpus has no close match. Cap final_confidence at 0.5.

**What happened:** The best retrieval distance for "nalgonda gegulu" was 0.368 — comfortably below 0.8. The cap never fired.

**Diagnosis:** 0.8 was calibrated for a different problem. A cosine distance of 0.37 means 63% cosine similarity — which sounds like "moderate match." But for a highly specific domain like tariff classification, 0.37 is actually very weak. A genuinely good match would be < 0.25.

**Verdict:** Wrong threshold. Approach is correct, number is wrong.

## Attempt 3 — Lowered Threshold (0.45 → 0.38)

**Idea:** Lower the threshold progressively until the cap fires on "nalgonda gegulu."

**What happened:** Even at threshold 0.38, the cap didn't fire. The best distance in the retrieved results was 0.368.

**Diagnosis:** This was a deeper architectural problem. The cosine distances in `retrieved_codes` are from the ENRICHED query (product title + LLM's wrong guesses about material and function). The LLM had already guessed "copper statue" → the enriched query pulled metal article results → those results have lower distances (better apparent match) than a title-only query would produce.

Specifically: when we queried "nalgonda gegulu" directly (title only), the best cosine distance was **0.463**. When the enriched query "nalgonda gegulu copper decorative statue" was used, the best distance was **0.368**. The LLM's wrong guess had contaminated the distance signal.

The `retrieved_codes` distances were a biased measure of retrieval quality — biased toward whatever the LLM had already incorrectly assumed.

**Verdict:** Wrong signal. Need an uncontaminated distance measurement.

## Attempt 4 — Title-Only Baseline Distance (final fix, April 13, 2026)

**Idea:** Run a separate, clean query using ONLY the product title (no LLM enrichment). Store the best cosine distance from this clean query as `retrieval_min_distance` in state. Use THIS number for the confidence cap.

**Calibration run:**

| Product | Title-only best distance | Should cap? |
|---------|--------------------------|-------------|
| nalgonda gegulu | 0.463 | Yes — unknown regional name |
| pootharekulu | 0.459 | Yes — unknown regional name |
| block print kurta | 0.327 | No — known product |
| nariyal tel | 0.461 | No — but LLM knows it's food |
| dhokra figurine | 0.366 | No — known craft product |

**The threshold:** 0.42, with one exception.

**The exception:** If `function_analysis.primary_function` is `consumable_food` or `consumable_cosmetic`, don't apply the cap even if title distance is high. Rationale: "nariyal tel" (Hindi for coconut oil) has high title distance because the corpus is English-only. But Groq Llama-3.1-8b knows that "nariyal tel" = coconut oil, and correctly identifies it as food. The LLM's semantic knowledge bridges the language gap. Capping "nariyal tel" would give low confidence on a correct classification — hurting rather than helping the seller.

**Test results after final fix:**

| Product | Expected | Got | Result |
|---------|----------|-----|--------|
| nalgonda gegulu | LOW conf | ✅ LOW (0.50) | Correct |
| pootharekulu | LOW conf | ❌ HIGH (0.95) | Incorrect — LLM says food, no cap |
| block print kurta | HIGH conf | ✅ HIGH (0.95) | Correct |
| nariyal tel | HIGH conf | ✅ HIGH (0.95) | Correct |
| dhokra figurine | HIGH conf | ✅ HIGH (0.95) | Correct |

**4/5 passing.** The remaining failure (pootharekulu) is a different class of error: the LLM correctly identifies it as food (true positive on category) but gets the specific subheading wrong. This is "right chapter, wrong heading" — a much less dangerous error than "snack classified as jewellery."

**What this iteration taught us:**

The confidence signal cannot be derived from the same query that produced the classification. The enriched query is contaminated by the LLM's assumptions. To measure retrieval quality honestly, you need a signal that exists independent of the LLM's reasoning — which is what the title-only distance provides.

---

<a name="chapter-11"></a>
# CHAPTER 11 — THE PRODUCT MOAT INSIGHT: FROM TOOL TO INSURANCE LAYER

## The Correction Loop Problem

During the debugging session, a critical product flaw surfaced:

The system logs wrong classifications to `query_log.db`. Sellers can submit corrections via `POST /api/v1/correct`. The idea: sellers correct wrong codes → the corpus improves → accuracy improves over time. Flywheel.

The problem: **sellers don't know HS codes.** That's why they're using Landed. If a D2C founder in Jaipur doesn't know that "block print kurta" should be HS 6211.42 and not HS 6211.43, they cannot correct the system. The correction loop only works if sellers are customs experts — which they aren't.

This is not a small problem. It means the data flywheel we assumed would self-improve the system doesn't actually close.

## The Real Feedback Loop: Customs Outcomes

There is one source of ground truth that doesn't require sellers to know HS codes: **what actually happens at customs.**

When a shipment is held because the HS code triggered a compliance flag — that's a ground-truth signal. When a buyer receives an unexpected customs bill because the seller's duty estimate was wrong — that's a signal. When an importer pays a fine because the HS code was disputed — that's a signal.

These signals only exist if Landed is embedded in the shipping flow. A standalone classifier that sellers use before they ship has no access to outcomes. A system embedded in the checkout → shipment → customs clearance loop sees everything.

**This changes the product architecture.** Landed cannot be a standalone tool. It must be an embedded intelligence layer inside the workflows where shipping actually happens.

## The Insurance Model

If Landed is embedded in the shipping flow and takes responsibility for the HS code — not just suggesting one but guaranteeing it — the business model changes fundamentally:

**Tool model:** Seller pays ₹X/month for best-effort classification. If it's wrong, seller's problem.

**Insurance model:** Landed charges ₹Y per shipment. Landed guarantees the HS code. If customs disputes the code and applies a higher duty rate, Landed absorbs the delta.

This is a dramatically different value proposition. For a seller who ships 500 international orders per month, the question is not "what does this tool cost" but "what is my expected customs risk per shipment, and what is it worth to me to zero that out."

The insurance model requires:
1. Accuracy high enough that expected loss per shipment is below the fee
2. Outcome tracking to measure actual error rates by product category
3. Pricing that covers expected loss + operating costs + margin

## Why This Is Defensible

Zonos cannot offer an Indian export guarantee. They don't have the corpus, they don't have the FTA encoding, they don't have the Indian customs precedent database. Building it takes years, not months.

Every shipment where Landed's code is correct is a data point that improves the model. Every correction (even from a CHA reviewing a flagged shipment) is a ground-truth label. The corpus improves in ways that global players cannot replicate because the data is specific to Indian export categories.

The moat is not the algorithm. The moat is the dataset that the algorithm runs on — and that dataset only exists if you have volume through the system.

---

<a name="chapter-12"></a>
# CHAPTER 12 — THE EXPECTED LOSS FRAMEWORK IN PRACTICE

## The Formula

```
E[L] = P(error) × Cost(error) + C_compute
```

This is not an abstract concept. It is the decision rule for every system design choice.

## Applied to the LLM Tier Decision

**Option A: Groq Llama-3.1-8b for all queries**
- C_compute: ~₹0 (free tier)
- P(error on regional Indian products): ~20-30%
- Cost(error): ₹200 average duty delta on a ₹5,000 product
- E[L per query] ≈ 0.25 × 200 = **₹50**

**Option B: Sonnet for all queries**
- C_compute: ~₹1.25/query
- P(error): ~5% (Sonnet correctly identifies regional names)
- E[L per query] ≈ 0.05 × 200 + 1.25 = **₹11.25**

Option B has lower expected loss even though it costs more in compute. The insurance model makes this math explicit — you're not spending ₹1.25 on compute, you're saving ₹38.75 in expected error cost.

## Applied to the Confidence Cap Decision

Before the confidence cap, the system would output HS 7117 (jewellery) for "nalgonda gegulu" with 0.95 confidence. The seller would ship. At US customs, duty rate for HS 7117 might be significantly different from Ch. 19 food preparations.

**With the confidence cap at LOW (0.50):**
- Seller sees "Uncertain — Please verify before shipping"
- Seller calls their CHA or pauses the shipment
- Wrong code never reaches customs
- Cost of error = ₹0 + cost of delay

**Without the cap:**
- Seller ships using wrong code
- Customs charges correct duty (potentially higher)
- Seller absorbs the difference
- Customer relationship damaged

The confidence cap converts a P(error)=0.25 HIGH-confidence answer into a P(error)=0.50 LOW-confidence answer. The error probability didn't change — the system's communication of that probability did. This alone reduces downstream commercial damage.

## Applied to Compute Spending

The pipeline adds latency at every node. The `web_search_enrichment` node adds ~500ms (DDG API call). The title-only retrieval check in `verify_classification` adds ~200ms.

Is this worth it?

Using the formula:
- Expected improvement in accuracy from web enrichment: small (DDG returns nothing for niche queries)
- Expected improvement from title-only distance cap: significant (prevents HIGH confidence on unknown products)
- Cost of the extra 700ms in latency: minor (10 second total pipeline, 7% overhead)

For the web enrichment: marginal benefit, low cost, keep it for the cases where it does work.
For the title-only distance: meaningful benefit, low cost, keep it permanently.

The framework turns "is this worth adding?" from an intuition question into a calculation.

---

<a name="chapter-13"></a>
# CHAPTER 13 — WHAT WE DISCARDED AND WHY

## Discarded: Simple Cosine Distance Cap on Retrieved Results

**What it was:** Cap confidence if the top retrieved result's cosine distance > threshold.

**Why it seemed right:** Cosine distance is a natural measure of how well the corpus matches the query. High distance = poor match = low confidence.

**Why it failed:** The `retrieved_codes` distances are from the ENRICHED query (containing LLM's assumptions about material and function). The LLM's wrong guess ("copper statue") makes the search find copper/metal articles with low distances — appearing to be good matches when they are not. The distance signal was contaminated by the same LLM failure it was supposed to detect.

**What replaced it:** Title-only query distance, run independently in `retrieve_hs_codes`, stored as `retrieval_min_distance` in state.

## Discarded: DDG Instant Answer API as Primary Resolver

**What it was:** Calling DuckDuckGo's Instant Answer API to get plain-English product descriptions for Indian regional names.

**Why it seemed right:** If we can tell the system "nalgonda gegulu is a Telangana chickpea flour snack" before retrieval, the whole downstream pipeline works correctly.

**Why it failed:** The DDG Instant Answer API (not search, instant answers) only returns results for Wikipedia-backed topics. Most Indian regional snack names, craft items, and informal trade names don't have Wikipedia pages. The API returned empty JSON for every regional name we tested.

**What replaced it:** The approach is architecturally correct — we need product identity resolution before retrieval. The implementation needs a better data source. The `web_search_enrichment` node stays in the pipeline but is not the primary fix.

## Discarded: Seller Correction as Primary Data Flywheel

**What it was:** Log wrong classifications to SQLite, let sellers submit corrections via `POST /api/v1/correct`, use those corrections to improve the corpus.

**Why it seemed right:** User-generated corrections are a classic data flywheel. The more users, the better the data, the better the product, the more users.

**Why it fails for this specific product:** Sellers don't know HS codes. They can't correct what they can't verify. The feedback loop requires the seller to have knowledge that Landed is supposed to provide — circular dependency.

**What replaces it:** Customs outcome tracking. Real ground truth comes from what actually happens when a shipment reaches customs — held, cleared, duty disputed, passed. This requires being embedded in the shipping workflow, not being a standalone tool.

---

<a name="chapter-14"></a>
# CHAPTER 14 — WHAT WE EMBRACED AND WHY

## Embraced: The Insurance Model

**What it is:** Landed charges per shipment and takes on liability for the HS code. If the code is wrong and customs applies a higher duty, Landed covers the delta.

**Why this is right:**
1. Sellers don't want a tool. They want a guarantee. "Best effort" doesn't help a seller who is deciding whether to price their product at DDP.
2. The insurance model creates real feedback: you only know if you're right when the shipment clears customs. Embedded insurance means you're always looking at outcomes.
3. The model is defensible: Zonos cannot offer Indian export insurance because they don't have the corpus or the customs precedent data. Building that takes time. Time is moat.

## Embraced: The Title-Only Distance as Uncontaminated Signal

**What it is:** A clean retrieval query using only the product title, independent of the LLM's analysis, stored as `retrieval_min_distance` in `AgentState`.

**Why this is right:**
The LLM's function analysis and material extraction are valuable when correct. But when they are wrong (because the LLM doesn't know the product), they contaminate every downstream signal — including the retrieval quality measure. An independent title-only signal exists outside the LLM's influence. It can detect the LLM's failure mode even when the LLM doesn't know it's failing.

## Embraced: Function-Before-Material Classification

**What it is:** The classification prompt enforces: determine use before material. Only after knowing what a product is used for does material determine the subheading.

**Why this is right:**
This is not a prompt preference. This is how the General Rules of Interpretation (GRI) work. GRI Rule 1: classify by heading description. GRI Rule 3(b): classify by essential character when components present. Essential character is usually determined by use (function), not by material composition.

A comb is HS 9615 regardless of material. A bag is HS 4202 regardless of textile. A chess set is usually HS 9504, unless the craftwork is the primary commercial value.

Encoding this into the prompt structure — not just mentioning it — was a material accuracy improvement.

## Embraced: The Trusted Functions Exception

**What it is:** For `consumable_food` and `consumable_cosmetic` function categories, bypass the confidence cap even if the title-only distance is high.

**Why this is right:**
Hindi and regional language names for food and cosmetics are semantically well-understood by even small LLMs. "Nariyal tel" = coconut oil. "Amla ka tel" = amla hair oil. "Haldi doodh" = turmeric milk. The LLM doesn't need the corpus to know what these are — it knows from pre-training.

The corpus is an English-language technical document. Regional names for food have high English-corpus distance. But the LLM's cultural/linguistic knowledge bridges that gap. The confidence cap should not override correct LLM knowledge with a spurious distance metric.

---

<a name="chapter-15"></a>
# CHAPTER 15 — SYSTEM STATE AS OF APRIL 13, 2026

## What Is Built and Working

**Pipeline:**
- 7-node LangGraph graph (extract → analyze → web_search → retrieve → precedents → classify → verify → compute)
- Conditional retry loop (verify fails → retrieve again with wider query → classify with Haiku)
- Deterministic duty + FTA computation for US, UAE, UK, AU, SA, ZA

**Corpus:**
- 11,480 HS code documents in ChromaDB (full ITC-HS tariff schedule)
- CBIC advance rulings corpus (ingestion pipeline built, volume growing)
- Chapter notes for all relevant chapters
- Edge case JSON (common classification errors with regex triggers)

**Confidence calibration:**
- Title-only `retrieval_min_distance` computed at retrieval
- Cap at 0.42 for non-consumable categories
- Trusted function exception for food/cosmetics

**API:**
- `POST /api/v1/landed-cost` — main classification + duty endpoint
- `POST /api/v1/classify-url` — scrapes product URL, runs pipeline
- `POST /api/v1/correct` — logs seller corrections
- `GET /api/v1/supported-countries` — supported destinations
- Health endpoints for Railway

**Infrastructure:**
- Deployed on Railway (ephemeral container)
- Corpus warmup on cold start (async background)
- Rate limiting and optional API key auth
- SQLite query log for session tracking

## Known Accuracy Gaps

1. **Pootharekulu class:** Products the LLM correctly identifies as food (bypassing cap) but gets wrong at subheading level. "Right chapter, wrong heading."
2. **Composite products:** A brass figurine with stone inlay — is it HS 8306 (base metal) or HS 6802 (stone)? Depends on relative value. Requires product-level weight/value data we don't have.
3. **Textile fine classification:** Cotton vs polyester subheadings require exact material percentage. "Cotton kurta" without percentage stated defaults to highest-confidence heading, may be wrong.
4. **Groq 8B overconfidence:** Llama-3.1-8b consistently returns 0.90-0.95 confidence on all queries, whether correct or wrong. The confidence score from the LLM is not a calibrated probability — it is a stylistic tendency of the model.

## Accuracy Benchmark (as of April 13, 2026)

| Category | Accuracy (4-digit chapter) | Notes |
|----------|---------------------------|-------|
| Common garments (kurta, saree, dupatta) | ~85% | Well-represented in corpus |
| Common food/spices | ~80% | LLM semantic knowledge helps |
| Handicrafts (dhokra, bidri, lacquerware) | ~70% | Material determines chapter, corpus coverage varies |
| Regional food names (telugu, bengali snacks) | ~40% | Low corpus match, small LLM gap |
| Composite/mixed products | ~55% | Inherently ambiguous, retry path helps |

---

<a name="chapter-16"></a>
# CHAPTER 16 — WHAT COMES NEXT

## Immediate: Product Identity Resolver Node

**What:** A new node between `web_search_enrichment` and `retrieve_hs_codes`. The LLM is asked:

> "What is this product? In plain English, describe what it is, what it is used for, and what it is made of. If you don't know, say 'unknown'. Do not guess."

If the LLM returns "unknown" → confidence capped immediately, no retrieval needed.
If the LLM returns a confident identity ("this is a traditional Telangana chickpea flour snack") → that description replaces the product title in all subsequent queries.

**Why this fixes the problem:** The current pipeline uses the LLM's material and function analysis as context for retrieval. Those analyses are wrong when the product name is unknown. The identity resolver makes the "I don't know" case explicit and surfaces it before it contaminates downstream steps.

## Near-Term: Sonnet on the Uncertain Path

**What:** When `retrieval_min_distance > 0.42` (unknown product) AND the identity resolver returns a real identity, escalate the classification step to Sonnet instead of Haiku.

**Why:** Sonnet has better cultural and multilingual knowledge. It would correctly identify "nalgonda gegulu" as a snack. Groq Llama-3.1-8b does not. Using Sonnet only on the uncertain path (not for all queries) keeps the compute cost bounded.

**The E[L] calculation:**
- Sonnet cost: ~₹1.25/query
- Expected improvement on unknown products: P(error) drops from ~30% to ~5%
- Expected duty delta on wrong code: ₹200 average
- E[L savings per uncertain query] = 0.25 × 200 - 0.05 × 200 = ₹40
- Net benefit per uncertain query = 40 - 1.25 = **₹38.75**

For uncertain queries, Sonnet pays for itself 30x over in reduced error cost.

## Medium-Term: Outcome Tracking

**What:** Log the actual customs outcome for each shipment — cleared, held, duty adjusted, disputed — linked to the `session_id` and HS code used.

**Why:** This is the only real ground truth. Seller corrections require customs expertise sellers don't have. Outcome tracking captures the truth automatically.

**What this enables:**
- Accuracy measurement by product category (not just by self-assessment)
- Calibration of E[L] formula with real error rates
- Insurance pricing based on real actuarial data
- Automatic identification of systematic errors (HS codes that consistently get disputed)

## Long-Term: Fine-Tuned Classification Model

**What:** Once we have 5,000+ outcome-verified (product → correct HS code) pairs, fine-tune a small classification model specifically on Indian export products.

**Why:** A fine-tuned model on high-quality domain-specific data will outperform a general LLM on this specific task. The 17,000-class classification problem that was impossible with ML in Phase 1 (no training data) becomes tractable in Phase 3 (5,000+ verified examples).

**The evolution:**
```
Phase 1 (now):     LLM + RAG (no labelled data, using pre-training knowledge)
Phase 2 (6 months): LLM + RAG + outcome data (calibrated confidence)
Phase 3 (12 months): Fine-tuned small model handles 85% of queries,
                     LLM handles ambiguous 15%
Phase 4 (18 months): Fine-tuned model is the Indian export HS corpus.
                     No competitor can replicate it without years of volume.
```

---

<a name="chapter-17"></a>
# CHAPTER 17 — THE ZONOS TRAP AND THE ORACLE QUESTION (April 16, 2026)

## What We Were Planning

After the benchmark results showed Landed beating Zonos on Indian products (75.4% vs 72.1% overall, 71.4% vs 52.4% on regional-language names), the natural next step seemed obvious: use Zonos as a fallback oracle on low-confidence queries. When Landed's confidence is below 0.6, call Zonos. If they agree, ship with boosted confidence. If they disagree, flag for review.

This seemed rational. Zonos has infrastructure, it's already benchmarked, it handles US-origin queries well. Plug it in.

## The Wall: Why Zonos Cannot Be a Production Component

We stress-tested this idea and it fails on multiple dimensions:

**ToS violation.** Most commercial classification APIs — Zonos included — prohibit using their API as a component inside a competing product. We are building a direct competitor. If Zonos detects systematic classification queries with no checkout context from their own platform, they will flag it. The remedies available to them: reprice us to a hostile tier, revoke the API key, or block us entirely. Any of these kills a production dependency overnight.

**Competitor infrastructure dependency.** Even setting aside ToS — building a product where a competitor controls your uptime is a structural weakness. Zonos has no incentive to keep us alive.

**Cost.** Zonos charges approximately $0.15/classification. For uncertain queries (roughly 25% of volume), this adds $0.0375 per total classification. At scale that is a meaningful cost line controlled entirely by a competitor.

**Cultural knowledge.** Zonos is worse than us on the exact queries where we'd be calling it — Indian regional products. We'd be falling back to a worse system on our hardest cases.

## The Reframe: A Second Independent LLM

The right oracle is a second LLM call — specifically Claude Sonnet or GPT-4o — on uncertain queries. The architecture becomes:

```
Landed RAG pipeline → LOW confidence (retrieval_min_distance > 0.42)
      ↓
Second LLM call (Sonnet/GPT-4o) — independent classification, no RAG context
      ↓
Agree?    → boosted confidence, return
Disagree? → arbitration call with both outputs as context
```

Why this works where Zonos does not:
- OpenAI and Anthropic will never block us — we are paying customers, not competitors
- GPT-4o and Sonnet have better Indian cultural knowledge than Zonos (training data breadth)
- Cost ~$0.005/call vs ~$0.15 — 30× cheaper
- Not dependent on a competitor's infrastructure

## Pushing Back: What's Special About a Second LLM?

We challenged this architecture directly: *LLMs hallucinate. Both LLMs can hallucinate the same wrong answer. What is actually special about a second LLM call?*

This is the right question. The honest answer is: **a second LLM is not the moat.**

What a second LLM call gives you is **independence**. Two models trained on different architectures and data distributions are unlikely to hallucinate the *same wrong answer* for the same input. If Llama-3.1-8b hallucinates "copper statue" for "nalgonda gegulu" — Sonnet, with broader cultural training, is likely to return "traditional Telangana chickpea snack." The **disagreement is the signal**. You are not trusting either model to be right. You are detecting when the system's knowledge is uncertain by observing whether two independent signals disagree.

When they agree: confidence increases (not guaranteed, but meaningfully more likely than one model alone).
When they disagree: flag for review, hold the guarantee, return LOW confidence.

Think of it as two independent doctors reviewing a case. Agreement does not mean diagnosis is correct. Disagreement is a definitive signal to get a third opinion.

**But the fundamental limitation holds:** if both models have the same training data gap — neither has ever seen "nalgonda gegulu" — they will likely hallucinate the same wrong category with high confidence. Agreement between two hallucinating models is not ground truth.

## What the Actual Moat Is

The second LLM oracle is a **bridge mechanism for the current phase**. It reduces P(error) on uncertain queries from ~30% to ~5% specifically because Sonnet has better Indian cultural knowledge than the 8B model. That is not a defensible advantage — Anthropic can raise prices, change API terms, or deprecate the model.

The defensible advantage compounds over three phases:

```
Phase 1 (now):       Indian-specific corpus (11,480 docs) + CBIC precedents
                     → This structured, searchable knowledge base does not 
                       exist anywhere else. No competitor built it.

Phase 2 (6 months):  Outcome data from real shipments
                     → Every cleared/held/disputed customs result is a label.
                       Competitors cannot buy or scrape this data.
                       It only exists if you are embedded in actual shipping flows.

Phase 3 (12 months): Fine-tuned small model trained on 5,000+ outcome-verified
                     (Indian product description → HS-4 code) pairs
                     → This model cannot be replicated without the volume that 
                       created the training data. Building it required being 
                       a working product first.
```

The second LLM is a stopgap that buys accuracy while Phase 2 data accumulates. Once you have 5,000 outcome-verified examples, you fine-tune a DistilBERT or BGE-small classification head over ~500 common Indian export HS-4 codes. That discriminative classifier — trained on real customs outcomes for Indian products — will outperform any general LLM fallback on this specific task.

**The decision on the paper:** The second LLM oracle is an implementation detail of the verify step. In the paper, it is described as "independent verification call for uncertainty detection" — not prominently featured as an architectural contribution. The paper's contributions remain: the benchmark, the RAG pipeline with identity resolver, and the calibrated confidence signal enabling the insurance model. Zonos appears only in Section 6 as an external benchmark, never as a pipeline component.

---

What we are building is not technically novel. RAG systems, LangGraph pipelines, cross-encoder reranking — none of this is new research. The novelty is the application:

1. The Indian tariff corpus, enriched with craft terminology and regional trade language, does not exist anywhere else.
2. The CBIC precedent database, embedded and searchable, does not exist anywhere else.
3. The E[L] framework applied specifically to Indian export classification — P(wrong HS) × Cost(wrong duty) — has not been operationalised anywhere else.
4. When we embed into shipping workflows and collect outcome data, the improving model will be defensible in a way that a generic AI classifier is not.

The moat is not the six-node pipeline. The moat is the dataset the pipeline improves on every time a shipment is processed.

Every AJVC question about why this is hard to copy has the same answer: because getting the data requires volume, and getting the volume requires a product that works, and building the product required understanding that the problem was never just retrieval — it was reliable decision-making under uncertainty for Indian products in a language and cultural context that every existing global solution has chosen to ignore.

That is the gap. That is why Landed exists.

---

---

<a name="chapter-18"></a>
# CHAPTER 18 — HARD THINKING: WHAT ARE WE ACTUALLY BUILDING? (April 16, 2026)

*This chapter is a strategy memo written during a break in active development. It is not a description of what is built. It is a rigorous examination of the full problem, the full vision, and the strategic questions that need to be answered before the next phase of building.*

---

## The Real Problem Statement

HS classification is not the product. It is the entry point.

The real problem is this: **Indian D2C brands are losing money on every international shipment where the buyer doesn't know the final landed cost before they confirm the order.** The mechanism is DDU — Delivered Duty Unpaid — where the parcel arrives and the buyer gets a surprise customs bill. ~35% abandon. The seller loses the product, the freight, and the customer.

HS classification is what you need to *solve* DDU. But the seller's job-to-be-done is not "give me an HS code." It is: "let me ship internationally without the risk of a bad outcome." That job-to-be-done extends far beyond classification:

1. **Before shipping:** Know the correct HS code with enough confidence to offer DDP at checkout
2. **At shipping:** Generate correct export documents (shipping bill, EDF declaration)
3. **In transit:** Know if a shipment is likely to be held at customs before it is held
4. **At customs:** If held, diagnose why and prescribe the cheapest resolution
5. **On return:** If rejected, decide whether to return, re-route, re-classify, or write off

Today we solve step 1 at 75% accuracy. Steps 2-5 are entirely unaddressed by any automated system for Indian exporters. This is the full vision Kartheek described as "agentic returns" — and it is a genuinely large problem.

---

## The Oracle Question — First Principles

We have been asking: *Zonos or second LLM?* This is the wrong question.

The right question is: **what is the actual source of ground truth for HS classification?**

There are only three real sources:

**Source 1: Legal rulings.** CBIC advance rulings, US CBP rulings, EU BTI (Binding Tariff Information). These are definitive. When CBIC has ruled on "marble chess set" → HS 6802, that ruling is not an opinion. It is ground truth. No LLM, no Zonos, no oracle can override it.

**Source 2: Customs outcomes.** What actually happens when a shipment is declared with a given HS code and passes through customs. Cleared without dispute = validated. Duty adjusted = wrong code. Held for inspection = probable wrong code. This is real-world ground truth, available only to systems embedded in the shipping flow.

**Source 3: Expert judgment.** A trained customs house agent (CHA) with domain knowledge of Indian export classification. This is human ground truth, expensive and slow, but reliable. A CHA reviewing a classification and confirming or correcting it is a high-quality label.

**What Zonos is:** A commercial system that has processed many classifications and trained a model on those outcomes. It is a proxy for source 2 (outcomes). But it is a proxy trained on *Western products for US import* — not Indian exports. Its ground truth is wrong for our domain.

**What a second LLM is:** A proxy for breadth of training data and reasoning capability. It is not a source of ground truth at all. It is a more capable reasoning engine that can apply general knowledge to a specific classification problem.

**The architecture that emerges from first principles:**

```
Query arrives
    ↓
CBIC/CBP ruling database — exact match?
    → YES: return ruling code with HIGH confidence (legal ground truth)
    → NO: continue
    ↓
Landed RAG pipeline → classification + confidence
    ↓
HIGH confidence (≥0.85)?
    → YES: return (corpus + LLM reasoning agrees, we own the accuracy)
    → NO: continue
    ↓
Independent LLM (Sonnet) — does it agree?
    → AGREE: boost confidence, return
    → DISAGREE: continue
    ↓
Route to human CHA for review
    → CHA confirms/corrects → return result + store as training label
```

The second LLM is not the terminal fallback. The terminal fallback for genuinely ambiguous cases — the ones that matter commercially — is a human CHA. This is not a weakness in the architecture. It is a feature:

1. Most queries (75%+) never reach the CHA
2. The CHA's corrections are the highest-quality training labels you can get
3. "Expert review available" is a product differentiator, not a cost center — it is what justifies the guarantee

**What this means for the guarantee model:** Landed can offer a guarantee on HIGH-confidence classifications because the expected error rate is low and the corpus is verifiable. For LOW-confidence classifications, Landed offers "expert review within 24 hours" — a CHA reviews the product and confirms the code. The fee covers the CHA's time. The seller gets certainty. The outcome becomes a training label.

This is a flywheel:
- More expert reviews → more training labels → better model → fewer expert reviews needed
- At scale, expert reviews become rare and highly targeted at genuinely ambiguous products

---

## The Moat — Stated Precisely

The moat is not the algorithm. It is not the RAG pipeline. It is not the LLM fallback. These are all replicable.

The moat has three layers that compound:

**Layer 1 — Indian corpus (now).**
11,480 documents of ITC-HS tariff codes enriched with Indian craft terminology, regional trade language, and CBIC precedents. This took months to build. It does not exist as a structured, searchable resource anywhere else. Anyone building a competing product has to build this from scratch, and they cannot get it from a dataset — they have to build it by knowing what Indian products are.

**Layer 2 — Outcome data (6-12 months).**
Every shipment that flows through Landed and gets a customs outcome (cleared, held, duty adjusted) is a labeled training example. This data does not exist anywhere. It cannot be purchased or scraped. It accrues only to systems embedded in the shipping workflow. By the time a competitor decides to build Indian export classification seriously, Landed will have 10,000+ labeled outcomes they cannot replicate.

**Layer 3 — Network effects in the guarantee model (12+ months).**
When Landed guarantees an HS code on a shipment and a customs dispute occurs, Landed absorbs the cost but also captures the definitive ground truth label (what the correct code was, from the customs ruling). Over time:
- Error rates by product category are known precisely
- Insurance pricing becomes actuarially calibrated (not estimated)
- Competitors have no pricing data — they're guessing; Landed is calculating
- The guarantee becomes cheaper per shipment as accuracy improves, creating a price floor competitors cannot match without the same data

---

## The Agentic Returns Vision — What It Actually Means

"Agentic returns" was mentioned in the AJVC pitch. Here is what it means in concrete terms.

Today, when an international shipment is rejected at customs or returned by the buyer, the Indian seller faces a binary choice: pay for return freight (often more than the product value) or abandon the parcel. Neither is good. The decision requires knowing:

1. What is the residual value of the product at destination?
2. What are the re-routing options (consolidation warehouse, third-country buyer)?
3. What was the root cause of rejection (wrong HS code, prohibited item, missing documentation)?
4. Can the root cause be fixed and the parcel re-attempted?
5. What is the expected outcome probability of each option given the specific country + product + HS code?

No current system makes this decision. Sellers make it manually with incomplete information. The losses are enormous — Indian D2C brands collectively write off hundreds of millions of rupees annually in failed international shipments.

**What an agentic returns system does:**

```
Shipment rejected/returned event received
    ↓
Diagnose: Why was it rejected?
    - Wrong HS code → re-classify, re-attempt
    - Missing FSSAI/CE documentation → generate documentation, re-attempt
    - Prohibited item → inform seller, initiate return
    - Buyer abandoned → assess re-routing options
    ↓
Generate option set with expected value calculation:
    Option A: Return to India — cost ₹X, recovery ₹Y
    Option B: Re-route to [country] warehouse — cost ₹X, expected resale ₹Y
    Option C: Re-attempt with corrected HS code — cost ₹X, P(clearance) = Z%
    Option D: Abandon — loss = product value
    ↓
Recommend or auto-execute highest expected-value option
    ↓
Log outcome as training data
```

**Why this is only possible if you already have HS classification right:**
- If you classified the HS code wrong in the first place, you can't diagnose "wrong HS code" as the rejection reason
- If you don't have the Indian product corpus, you can't re-classify correctly after rejection
- If you don't have FTA knowledge, you can't assess re-routing options by country

The classification product is the prerequisite for the agentic returns product. This is why you start here.

**Why this is a large business:**
Zonos does classification. Nobody does agentic returns. The seller's pain at the returns stage (lost product + lost freight + lost customer) is larger than the pain at the classification stage (wrong duty estimate). The willingness to pay is higher. The market is defensible because it requires three things simultaneously: classification accuracy, real-time customs intelligence, and logistics network access — none of which a pure software company can build alone, and none of which a logistics company has bothered to build intelligently.

Landed's position: own the intelligence layer, partner with logistics networks (Shiprocket, DHL, FedEx) for execution. The intelligence is the moat; the logistics is a distribution channel.

---

## The Questions That Need Answers Before the Next Build Phase

**Q1: On the oracle — empirical test pending.**
Does Sonnet beat Zonos on the uncertain subset of our benchmark? If yes, we never need Zonos. If no, we need to understand *why* (which product categories does Zonos win on, and is that because of training data or a different classification methodology?) before we decide.

**Q2: What is the first integration that creates outcome data?**
The moat requires being embedded in the shipping flow. Shiprocket is the highest-leverage first integration (40% of Indian D2C shipping). But integration requires business development, not just code. Who at Shiprocket/Clickpost do we talk to, and what do we offer them to get embedded in their manifest creation flow?

**Q3: What is the CHA network?**
For the expert review fallback to work, we need access to licensed CHAs willing to review classifications within 24 hours. Are these individuals we hire, or can we partner with an existing CHA aggregator? The CBIC has a registry of ~10,000 licensed CHAs. The question is whether this is a contractor model or a platform model.

**Q4: The paper vs the product.**
The paper establishes credibility and benchmarks us against Zonos. But publishing the benchmark and methodology also tells competitors what to build. How much of the method do we publish vs keep proprietary? The answer is probably: publish everything about the benchmark (IndiaHS-61), publish the pipeline architecture at a high level, do not publish the corpus contents or the confidence calibration thresholds. The corpus is the moat; the method is the advertisement.

**Q5: Regulatory positioning.**
Landed is taking liability for HS code accuracy. In India, providing customs classification advice formally requires a CHA license. At what transaction volume does this become a regulatory risk? The answer is probably "not now, but think about the license question before Series A." Structuring as "AI-assisted classification with human CHA review for uncertain cases" likely provides coverage — because the CHA is in the loop for every non-obvious case.

---

*These are the questions that determine what gets built next. The oracle comparison test (running now in Cursor) answers Q1. The rest require business decisions, not code.*

---

*Document maintained by Kartheek | Landed.AI | April 2026*
*Git history: see `git log --oneline` in the landed/ repository for commit-level detail*
