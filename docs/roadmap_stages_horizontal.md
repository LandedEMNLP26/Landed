# Landed — Horizontal roadmap: live now → Stage 2 → beyond

*One page: what is **running today**, what is **queued next**, **why there is a gap** (it is rarely “can’t code it”), **thresholds to move stages**, and **cost / revenue as ranges** you should replace with your own model.*

---

## 1. Horizontal picture (left → right)

```mermaid
flowchart LR
  subgraph s1 [Stage 1 — LIVE NOW]
    A[FastAPI + LangGraph]
    B[LLM + Chroma HS RAG]
    C[Duty / VAT / FTA math]
    D[Demo + eval harness]
    E[Optional API key + per-route rate limit]
  end
  subgraph gap [Why not everything at once]
    G[Prove unit economics]
    H[Pick host + limits]
    I[Billing + metering product]
  end
  subgraph s2 [Stage 2 — NEXT]
    J[Monthly quote caps per tier]
    K[Usage persistence + overage]
    L[Multi-replica rate limit]
    M[Dashboards p95 + errors]
  end
  subgraph s3 [Stage 3 — LATER]
    N[Async quote jobs]
    O[Enterprise isolation SLA]
  end
  s1 --> gap --> s2 --> s3
```

**How to read it:**  
**Stage 1** is shippable product **today**. **Stage 2** is not “harder code for its own sake” — it is what you turn on **after** you know who pays, how many quotes they need, and what your LLM+infra bill looks like. **Stage 3** is when spikes and contracts force **queues** and **isolation**.

---

## 2. Stage table (status, wait, threshold, cost, revenue)

| Stage | What is **running / real** now | What you **wait for** before leaning in | **Threshold to move to next stage** | **Cost (rough bands)** | **Revenue (illustrative — plug your numbers)** |
|-------|--------------------------------|----------------------------------------|-------------------------------------|-------------------------|--------------------------------------------------|
| **1 — MVP + edge protection** | Single API `landed-cost`; multi-step reasoning; static duty data; demo; eval scripts; **optional** API key + **per-minute** landed-cost limit; request time logs (`landed.http`). | **Proof**, not compiler limits: first paid or committed pilots; clarity on **host** (Fly, Render, AWS, etc.); rough **$/quote** from token logs. | Move to **2** when **any** of: (a) **≥1 paying design partner** or signed LOI for API, **or** (b) you commit to **freemium launch** with a written **monthly quote cap** per tier, **or** (c) load test shows you **need** multi-instance (p95 or error budget breached). | **Variable:** LLM tokens × quotes × provider price. **Fixed:** 1 small–medium VM + storage (**~$50–500/mo** early, highly host-dependent). | **0** (builder-only) → **pilot fees** (**$500–5k/mo** one-off or retainer is common for B2B APIs) *— replace with your pipeline.* |
| **2 — Productized API business** | Everything in 1 **plus**: **metered** usage (DB or analytics), **monthly** included quotes per tier, **overage** or upgrade path; rate limits **aligned** across replicas (gateway / Redis); basic **dashboards** (p95, 429s, cost/quote). | Choosing **price list** (free tier size, Starter/Pro gates); **payment** (Stripe, invoices); **support** level per tier. | Move to **3** when: **enterprise** asks for **SLA**, **VPC / data residency**, or you routinely hit **long tail latency** / **queue buildup** on sync API. | **Stage 1 +** DB + observability stack + maybe queue (**~$200–2k/mo** until volume grows). LLM still often **largest** line. | **MRR from tiers:** e.g. *N* customers × *average monthly subscription* + *overage*. Example structure only: Free (0) + Starter (**$49–199/mo**) + Pro (**$299–999/mo**) — **do not** treat as a forecast without your ICP. |
| **3 — Scale + enterprise** | Async jobs, webhooks, optional **dedicated** capacity; stronger **isolation** and **audit** story. | Legal/counsel on **classification disclaimers**; security review (SOC2 path if needed). | N/A (iterate inside 3). | **People + premium infra** dominate; model as **% of revenue** or **$ per 100k quotes**. | **Enterprise contracts** (annual, minimums). Top line tied to **committed quote volume** or **seats**, not DAU. |

---

## 3. “Why wait?” — if it is all implementable

You **can** start typing Stage 2 code on day one. The **wait** is usually:

1. **Economics:** If you open a generous free tier **before** you know tokens/quote, you can burn budget with no learning.  
2. **Product:** Tier boundaries (**how many quotes**, **burst**) need a **customer** or **ICP**, not only a engineer’s guess.  
3. **Ops:** Multi-replica **rate limits** need **Redis or a gateway** — quick to add once you **choose** a host and HA story.  
4. **Trust:** **Eval + pilot feedback** reduce the chance you scale the **wrong** classification behavior.

So: **thresholds are business and measurement triggers**, not “Python isn’t ready.”

---

## 4. Mini cost & revenue model (copy into your sheet)

**Cost per month (order-of-magnitude):**

\[
\text{LLM spend} \approx \frac{\text{quotes/mo}}{1000} \times (\text{avg k-tokens in+out per quote}) \times (\text{\$/1M tokens})
\]

\[
\text{Infra} \approx \text{VM(s)} + \text{DB} + \text{logs} \quad (\text{often smaller than LLM until you are efficient})
\]

**Revenue (simple mental model):**

\[
\text{MRR} \approx \sum_{\text{tiers}} (\text{customers in tier} \times \text{subscription}) + \text{overage}
\]

Use **three scenarios** in a deck: **10k / 100k / 1M quotes/mo** — with **low / mid / high** token assumptions. **Do not** put one decimal in an investor doc without a load test and a month of logs.

---

## 5. Related docs

- Strategy & scale narrative: [`docs/strategy_architecture_and_scale.md`](strategy_architecture_and_scale.md)  
- Product legs (Shopify, partners, etc.): [`docs/PRODUCT_THESIS.md`](PRODUCT_THESIS.md)

*Update this file when you set real tier prices, first paying customer, or measured $/quote.*
