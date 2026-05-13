# Landed — Strategy, architecture & scale

*Living doc: capture product strategy and architecture decisions here (KPIs, scaling, fundraising narrative, future states). Update when assumptions change.*

---

## 1. Today: KPIs (latency & cost) — not “logo count”

These are the **signals that matter** before promising “how many users.” User count depends on how often each person triggers a quote.

| KPI | Plain meaning | What to expect now |
|-----|---------------|-------------------|
| **Time for one landed-cost quote** | One product → full answer (HS path + duty story) | Often **~10–30s** on a cloud LLM; can be longer on retries or slow networks. A **50-product eval** is **50 sequential API calls** — “several minutes” is normal, not a single user “session.” |
| **LLM calls per quote** | How many times we ask the model in one request | **Several** (multi-step LangGraph). More steps ⇒ more latency and token cost. |
| **Cost driver #1** | Variable cost per quote | **Tokens** (in + out) × provider price (e.g. Groq, OpenAI). Local Ollama ⇒ hardware/electricity instead. |
| **Cost driver #2** | Fixed-ish load on the box | **Chroma + embedding model** (RAM/CPU). Grows if you run more processes/replicas. |
| **Burst behavior** | What breaks first under spike | Usually **provider rate limits / throttling**, not “FastAPI is fundamentally serial only.” |
| **Tail latency** | Worst-case feel | Some quotes **much slower** than average — normal for AI + networks. Design UX and SLAs around **p95**, not only average. |

**One-line summary:** One quote is **slow and multi-step**; **cost scales with AI usage + hosting**, not with how many people signed up.

---

## 2. Medium term: same KPIs + rough concurrency

Still not a guarantee — depends on **LLM tier**, **instance size**, and **product behavior**. Use **“concurrent quotes”** (in-flight `POST /landed-cost`) not “registered users.”

| KPI | Medium term (decent hosting + appropriate LLM limits) |
|-----|--------------------------------------------------------|
| **Concurrent quotes** | On the order of **tens** on a **single** well-sized API stack if the provider allows it. **Hundreds** usually needs **multiple replicas** and/or **queues**. |
| **Latency** | Target **p50** band (e.g. “most quotes under X s”) via shorter prompts, caching, fewer round-trips; **p95/p99** will still spike sometimes. |
| **Cost** | More predictable with **metering**, **tiers**, and a priced LLM plan that matches peak **RPM/TPM**. |
| **Users vs quotes** | If each session does **one quote** and sessions don’t overlap ⇒ “users” ≈ concurrent quotes. If users spam quotes ⇒ **far fewer** supported users on the same stack. |

---

## 3. Freemium + three paid tiers (API requests)

Tiers are defined by **included landed-cost requests / month** (+ burst rules and overage).

| Tier | Audience | Example monthly quote allowance | Enforcement |
|------|-----------|----------------------------------|-------------|
| **Free** | Trial | **50–200** (example) | Strict rate limit per key/IP; optional slower queue |
| **Starter** | Small shops | **2k–10k** | Alerts at ~80% usage |
| **Pro** | Growing brands | **25k–100k** | Higher burst; optional priority queue |
| **Enterprise** | Volume / contracts | **Custom (100k+)** or fair-use unlimited | SLA, security review, optional dedicated capacity |

**Publish on pricing pages:** typical response-time band (not a hard real-time guarantee unless contracted), monthly allowance, burst cap, overage price per 1k quotes.

---

## 4. Architecture — today (logical)

```mermaid
flowchart LR
  subgraph client [Clients]
    Web[Demo / partners]
  end
  subgraph api [API tier]
    F[FastAPI]
  end
  subgraph brain [Reasoning tier today]
    G[LangGraph pipeline]
    LLM[LLM Groq or Ollama]
    V[Chroma + embeddings]
    D[Duty / FTA engine]
  end
  Web --> F
  F --> G
  G --> LLM
  G --> V
  G --> D
  G --> F
```

**Current limits (honest):** each quote = **multiple blocking LLM calls**; single deployable unit holds API + graph + vector DB; **provider quota** often limits you before raw web throughput.

---

## 5. Future state A — production-minded (typical 6–12 months)

**Goal:** predictable behavior under burst, per-customer limits, observable cost.

```mermaid
flowchart TB
  subgraph edge [Edge]
    LB[Load balancer]
    GW[API gateway / rate limits / API keys]
  end
  subgraph app [App tier]
    A1[API instance 1]
    A2[API instance 2]
  end
  subgraph data [Data]
    CH[Chroma or managed vector]
  end
  subgraph ai [AI]
    P[LLM provider]
  end
  LB --> GW --> A1
  GW --> A2
  A1 --> CH
  A2 --> CH
  A1 --> P
  A2 --> P
```

| Area | Change | Why |
|------|--------|-----|
| Deploy | 2+ API replicas behind LB | Load + rolling deploys |
| Product | API keys + per-tier rate limits | Protect quota; noisy-neighbor control |
| Observability | Latency p50/p95, errors, 429s, tokens/quote | Optimize and price |
| Optional | Short-lived cache for identical payloads | Lower $ and latency for repeats |

**Rough cost intuition:** infra often **low hundreds → low thousands USD/mo** at modest traffic; **LLM tokens still dominate** variable cost at scale.

---

## 6. Future state B — freemium + tiers that don’t break the bank

**Goal:** queue spikes; meter quotes; optional priority for paid.

```mermaid
flowchart LR
  C[Client] --> Q[Queue e.g. Redis / SQS]
  Q --> W[Workers]
  W --> LLM[LLM]
  W --> DB[(Result store)]
  C -->|poll / webhook| API[Status API]
  API --> DB
```

| Area | Change | Why |
|------|--------|-----|
| Pattern | Async jobs for heavy quotes (optional “fast” sync path) | Avoid long-held HTTP connections; smooth bursts |
| Billing | Meter `POST /landed-cost` (or “quote credits”) | Tiers = allowance + overage |
| Queue | Priority: paid > free or separate pools | Freemium waits more; Pro gets better tail latency |

---

## 7. Future state C — enterprise runway

**Goal:** isolation, SLAs, FinOps per tenant.

- Dedicated or namespaced vector data for large customers  
- **Model routing:** cheaper steps vs strong model on classification/verify only  
- Audit logs, retention, optional private networking  
- **Per-tenant cost** visibility for gross margin in diligence  

---

## 8. Levers: compute vs better LLM vs architecture

| Lever | What you get | When to prioritize |
|--------|--------------|-------------------|
| **More compute** (replicas, bigger instances) | Higher **concurrency**, uptime | Real traffic; hitting single-node limits |
| **Better LLMs** | Often **accuracy**, fewer user-visible mistakes | Trust and support load; pay once unit economics work |
| **Sharper architecture** | Lower **$/quote**, lower **latency**, clearer SLAs | Best ROI at volume: fewer rounds, caching, constrained decoding, async |

**Investor one-liner:** *We scale **capacity** with compute and **margin** with architecture; we scale **trust** with model quality and evaluation.*

---

## 9. Cost model for decks (unit economics)

- **$/1,000 quotes** ≈ (avg tokens in + out) × ($/M tokens) + (monthly infra allocated to API) / monthly quotes.  
- Show **three scenarios** (e.g. 10k / 100k / 1M quotes/mo) with a **range** for tokens/quote — avoid fake precision.

Do **not** promise exact concurrent users without load tests. **Do** commit to: **metering, tier caps, replicas/workers, and observability.**

---

## 10. Prioritized engineering roadmap (slide-ready)

**P0 — before serious paid usage**  
- **Request logs (partial):** per-request duration for `/api/*` via `landed.http` (see §13). Still add structured metrics / p95 dashboards when you pick a host.  
- **API keys + landed-cost rate limit (baseline):** optional env-based keys + in-process per-minute cap on `POST /api/v1/landed-cost` (see §13). **Tiered** limits still product work.  
- One load-test pass; document p95 under target concurrency  

**P1 — safe freemium**  
- Quote metering + monthly limits + overage  
- Async job path for long quotes **or** strict timeouts + clear product behavior  

**P2 — margin & quality**  
- Fewer LLM steps where safe; duplicate caching; tighten eval loop  
- Model routing by step  

**P3 — enterprise**  
- Tenant isolation, SLAs, security narrative, per-tenant FinOps  

---

## 11. Bottom line

The **current** stack is a valid MVP: **FastAPI + LangGraph + LLM + Chroma + duty rules**. It supports **early revenue** by adding **limits, replicas, observability, and metering**. The **step-change** for scale and margin is **async execution + fewer tokens per quote + selective stronger models** — evolution of the same pipeline, not necessarily a rewrite.

---

## 12. Related docs

- **Horizontal roadmap (live vs next, thresholds, cost/revenue framing):** `docs/roadmap_stages_horizontal.md`  
- Product / demo: `README.md`  
- Classification eval: `docs/eval_claude_brief.md`, `scripts/eval_accuracy.py`, `scripts/eval_large.py`  

---

## 13. Implemented controls (repo)

These map to **§10 P0** — they are **not** a full observability stack or multi-tenant billing, but they are real code paths you can turn on in production.

| Control | Env vars | Behavior |
|--------|-----------|----------|
| **HTTP timing log** | — | `RequestTimingMiddleware`: for each `/api/*` request, logs `METHOD path -> status in Nms` under logger **`landed.http`** (INFO). |
| **API key** | `LANDED_REQUIRE_API_KEY=true`, `LANDED_API_KEYS=key1,key2` | Required for **`POST /api/v1/landed-cost`** only. Clients send **`X-API-Key`** or **`Authorization: Bearer …`**. If required but the allowlist is empty → **503**. Demo/static/eval JSON routes stay unchanged. |
| **Rate limit** | `LANDED_RATE_LIMIT_LANDED_COST_PER_MINUTE=N` ( **`0` = off** ) | In-process sliding window per **client**: hashed API key if present, else first **X-Forwarded-For** hop or socket IP. **429** + `Retry-After`. **Not synchronized across replicas** — put the same cap at your load balancer or Redis when you scale horizontally. |
| **Eval scripts** | `LANDED_API_KEY` | `scripts/eval_accuracy.py` and `scripts/eval_large.py` attach **`X-API-Key`** when this env is set (so evals work with `LANDED_REQUIRE_API_KEY=1`). |

**Code:** `src/http_middleware.py`, `src/rate_limit.py`, `src/config.py`, `src/main.py`. **Example env:** `.env.example`.

**Next steps (still architecture work):** Redis or gateway rate limits for multi-instance; async job queue + metering table for freemium tiers; optional OpenTelemetry for p95 by route.

---

*Last consolidated from strategy & architecture discussion — keep this file updated as decisions land.*
