# Product thesis

## Leg 1 — what shipped

Landed Leg 1 is a **single HTTP API** plus a **one-page demo** that:

1. **Reasons** in multiple LLM steps (materials → function → HS retrieval → classification → verification with regex-backed edge cases).
2. **Explains** every step in a `reasoning_chain` returned to the client.
3. **Computes** duties, VAT-style tax, de minimis, and **FTA** savings from **static CSV/JSON** (no paid tariff APIs).

The goal is **transparent total landed price** for Indian D2C brands before checkout, with accuracy bounded by model + corpus quality (see README accuracy note).

## Where this goes next

| Phase | Focus |
|-------|--------|
| **Leg 2** | Post-purchase: tracking exceptions, returns policy agent, exception routing. |
| **Leg 3** | Shopify embed, carrier quotes, commercial invoice / packing list generation. |
| **Leg 4** | Partner APIs: logistics OS (Shiprocket, ClickPost, GoKwik-style) consume the same classification + duty core. |
| **Leg 5** | Agentic commerce protocols (UCP/ACP) as buyers and agents negotiate **terms + landed price** in-band. |

## Principles

- **Deterministic money**: duties and tax math must be replayable and testable; LLM output never invents rates.
- **Counsel in the loop**: HS JSON and duty tables are **draft** until reviewed for your lanes and counsel.
- **Caching in production**: normalize product text + HS + duty version as the cache key; reduce LLM and embedding spend.
