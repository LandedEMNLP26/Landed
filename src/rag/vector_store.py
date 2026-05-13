"""ChromaDB helpers: build collection and similarity search."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Optional

import numpy as np

COLLECTION_NAME = "hs_codes"
COLLECTION_FULL = "hs_codes_full"
COLLECTION_CBIC = "cbic_rulings"
# Must match at ingest and query time (rebuild index after changing).
EMBED_MODEL = "BAAI/bge-small-en-v1.5"
RERANKER_MODEL = "cross-encoder/ms-marco-MiniLM-L-6-v2"

_reranker: Any = None


def _get_reranker() -> Any:
    global _reranker
    if _reranker is None:
        from sentence_transformers import CrossEncoder

        _reranker = CrossEncoder(RERANKER_MODEL)
    return _reranker


def _embedding_fn():
    from chromadb.utils import embedding_functions

    return embedding_functions.SentenceTransformerEmbeddingFunction(
        model_name=EMBED_MODEL,
    )


def get_client(persist_dir: Path) -> Any:
    import chromadb

    persist_dir.mkdir(parents=True, exist_ok=True)
    try:
        from chromadb.config import Settings

        return chromadb.PersistentClient(
            path=str(persist_dir),
            settings=Settings(
                anonymized_telemetry=False,
            ),
        )
    except Exception:
        return chromadb.PersistentClient(path=str(persist_dir))


def get_collection(client: Any):
    return client.get_or_create_collection(
        name=COLLECTION_NAME,
        embedding_function=_embedding_fn(),
        metadata={"hnsw:space": "cosine"},
    )


def get_collection_full(client: Any):
    return client.get_or_create_collection(
        name=COLLECTION_FULL,
        embedding_function=_embedding_fn(),
        metadata={"hnsw:space": "cosine"},
    )


def get_collection_cbic(client: Any):
    return client.get_or_create_collection(
        name=COLLECTION_CBIC,
        embedding_function=_embedding_fn(),
        metadata={"hnsw:space": "cosine"},
    )


def collection_document_count(
    client: Any,
    name: str,
) -> int:
    try:
        col = client.get_collection(name)
        return int(col.count())
    except Exception:
        return 0


def build_documents_from_hs_dir(hs_dir: Path) -> tuple[list[str], list[dict[str, Any]], list[str]]:
    ids: list[str] = []
    documents: list[str] = []
    metadatas: list[dict[str, Any]] = []

    for path in sorted(hs_dir.glob("*.json")):
        with path.open(encoding="utf-8") as f:
            chapter = json.load(f)
        ch = str(chapter.get("chapter", ""))
        ch_title = chapter.get("chapter_title", "")
        for heading in chapter.get("headings", []):
            h_code = heading.get("hs_code", "")
            h_desc = heading.get("description", "")
            for sub in heading.get("subheadings", []):
                sc = sub.get("hs_code", "")
                sd = sub.get("description", "")
                notes = sub.get("explanatory_notes", "")
                cip = sub.get("common_indian_products", [])
                cn = sub.get("classification_notes", "")
                text_parts = [
                    f"Chapter {ch} {ch_title}",
                    f"Heading {h_code}: {h_desc}",
                    f"Subheading {sc}: {sd}",
                    notes,
                    "Common Indian D2C products: " + "; ".join(cip),
                    f"Classification notes: {cn}",
                ]
                doc = "\n".join(p for p in text_parts if p)
                doc_id = f"{ch}_{sc.replace('.', '_')}"
                ids.append(doc_id)
                documents.append(doc)
                metadatas.append(
                    {
                        "chapter": ch,
                        "hs_code": sc,
                        "heading": h_code,
                        "description": sd,
                        "source_file": path.name,
                    }
                )
    return ids, documents, metadatas


def ingest_hs_jsons(
    hs_dir: Path,
    persist_dir: Path,
    reset: bool = True,
) -> int:
    client = get_client(persist_dir)
    if reset:
        try:
            client.delete_collection(COLLECTION_NAME)
        except Exception:
            pass
    col = get_collection(client)
    ids, docs, meta = build_documents_from_hs_dir(hs_dir)
    if not docs:
        return 0
    batch = 64
    for i in range(0, len(docs), batch):
        col.add(
            ids=ids[i : i + batch],
            documents=docs[i : i + batch],
            metadatas=meta[i : i + batch],
        )
    return len(docs)


def build_documents_from_hs_full_chapter_file(
    path: Path,
    *,
    omit_indian_context: bool = False,
) -> tuple[list[str], list[str], list[dict[str, Any]]]:
    """One chapter_*.json → Chroma rows (memory-friendly building block)."""
    ids: list[str] = []
    documents: list[str] = []
    metadatas: list[dict[str, Any]] = []

    with path.open(encoding="utf-8") as f:
        chapter_blob = json.load(f)
    ch = str(chapter_blob.get("chapter", ""))
    for row in chapter_blob.get("documents", []) or []:
        hs_full = str(row.get("hs_code_full", "") or "").replace(" ", "")
        hs4 = str(row.get("hs_code", "") or "")
        if not hs_full and not hs4:
            continue
        safe = (hs_full or hs4).replace(".", "_").replace(" ", "")
        suffix = str(row.get("ingest_id") or "").strip()
        doc_id = f"full_{ch}_{safe}" + (f"_{suffix}" if suffix else "")
        if omit_indian_context:
            st = "\n".join(
                str(p).strip()
                for p in [
                    hs_full or hs4,
                    row.get("heading_description"),
                    row.get("subheading_description"),
                    row.get("chapter_notes"),
                ]
                if p
            ).strip()
        else:
            st = str(row.get("search_text", "") or "").strip()
            if not st:
                st = "\n".join(
                    p
                    for p in [
                        hs_full or hs4,
                        row.get("heading_description"),
                        row.get("subheading_description"),
                        row.get("chapter_notes"),
                        row.get("indian_context"),
                    ]
                    if p
                )
        documents.append(st)
        ids.append(doc_id)
        metadatas.append(
            {
                "chapter": str(row.get("chapter", ch)),
                "hs_code": hs_full or hs4,
                "heading": hs4,
                "description": str(row.get("subheading_description", "") or ""),
                "heading_description": str(row.get("heading_description", "") or ""),
                "source_file": path.name,
            }
        )
    return ids, documents, metadatas


def build_documents_from_hs_full_dir(
    hs_full_dir: Path,
    *,
    omit_indian_context: bool = False,
) -> tuple[list[str], list[str], list[dict[str, Any]]]:
    """Flatten chapter_*.json `documents` arrays into Chroma rows (embed `search_text`)."""
    ids: list[str] = []
    documents: list[str] = []
    metadatas: list[dict[str, Any]] = []

    for path in sorted(hs_full_dir.glob("chapter_*.json")):
        i, d, m = build_documents_from_hs_full_chapter_file(
            path,
            omit_indian_context=omit_indian_context,
        )
        ids.extend(i)
        documents.extend(d)
        metadatas.extend(m)
    return ids, documents, metadatas


def ingest_hs_full_jsons(
    hs_full_dir: Path,
    persist_dir: Path,
    *,
    reset: bool = True,
    batch_size: int = 64,
    stream_by_file: bool = False,
    omit_indian_context: bool = False,
) -> int:
    client = get_client(persist_dir)
    if reset:
        try:
            client.delete_collection(COLLECTION_FULL)
        except Exception:
            pass
    col = get_collection_full(client)
    batch = max(8, int(batch_size))

    if stream_by_file:
        total = 0
        for path in sorted(hs_full_dir.glob("chapter_*.json")):
            ids, docs, meta = build_documents_from_hs_full_chapter_file(
                path,
                omit_indian_context=omit_indian_context,
            )
            if not docs:
                continue
            for i in range(0, len(docs), batch):
                col.add(
                    ids=ids[i : i + batch],
                    documents=docs[i : i + batch],
                    metadatas=meta[i : i + batch],
                )
            total += len(docs)
        return total

    ids, docs, meta = build_documents_from_hs_full_dir(
        hs_full_dir,
        omit_indian_context=omit_indian_context,
    )
    if not docs:
        return 0
    for i in range(0, len(docs), batch):
        col.add(
            ids=ids[i : i + batch],
            documents=docs[i : i + batch],
            metadatas=meta[i : i + batch],
        )
    return len(docs)


def build_documents_from_cbic_dir(cbic_dir: Path) -> tuple[list[str], list[str], list[dict[str, Any]]]:
    ids: list[str] = []
    documents: list[str] = []
    metadatas: list[dict[str, Any]] = []

    skip = {"template.json"}
    for path in sorted(cbic_dir.glob("*.json")):
        if path.name in skip:
            continue
        with path.open(encoding="utf-8") as f:
            blob = json.load(f)
        if isinstance(blob, list):
            rows: list[Any] = blob
        elif isinstance(blob, dict) and isinstance(blob.get("rulings"), list):
            rows = blob["rulings"]
        elif isinstance(blob, dict):
            rows = [blob]
        else:
            continue
        for idx, row in enumerate(rows):
            if not isinstance(row, dict):
                continue
            rid = str(row.get("ruling_id", "") or "").strip() or f"{path.stem}_{idx}"
            desc = str(row.get("product_description", "") or "")
            clean = str(row.get("product_description_clean", "") or "")
            hs_r = str(row.get("hs_code_ruled", "") or "")
            reason = str(row.get("ruling_reasoning", "") or "")
            rdate = str(row.get("ruling_date", "") or "")
            st = str(row.get("search_text", "") or "").strip()
            if not st:
                st = "\n".join(
                    p for p in [desc, clean, hs_r, reason[:1500]] if p
                )
            alts = row.get("alternative_names")
            if isinstance(alts, list) and alts:
                st += "\n" + " ".join(str(x) for x in alts if x)
            dis = row.get("disambiguation")
            if dis:
                st += "\n" + (dis if isinstance(dis, str) else json.dumps(dis, ensure_ascii=False))
            doc_id = f"cbic_{rid.replace('/', '_').replace(' ', '_')[:120]}"
            ids.append(doc_id)
            documents.append(st)
            metadatas.append(
                {
                    "ruling_id": rid[:500],
                    "hs_code_ruled": hs_r[:80],
                    "ruling_date": rdate[:40],
                    "product_description": desc[:1200],
                    "ruling_reasoning": reason[:2000],
                    "source_file": path.name,
                }
            )
    return ids, documents, metadatas


def ingest_cbic_rulings(
    cbic_dir: Path,
    persist_dir: Path,
    *,
    reset: bool = True,
) -> int:
    if not cbic_dir.is_dir():
        return 0
    client = get_client(persist_dir)
    if reset:
        try:
            client.delete_collection(COLLECTION_CBIC)
        except Exception:
            pass
    col = get_collection_cbic(client)
    ids, docs, meta = build_documents_from_cbic_dir(cbic_dir)
    if not docs:
        return 0
    batch = 32
    for i in range(0, len(docs), batch):
        col.add(
            ids=ids[i : i + batch],
            documents=docs[i : i + batch],
            metadatas=meta[i : i + batch],
        )
    return len(docs)


def query_hs_codes(
    persist_dir: Path,
    query_text: str,
    k: int = 6,
    *,
    chroma_k: int = 20,
    rerank_query: str | None = None,
) -> list[dict[str, Any]]:
    """Retrieve `chroma_k` from Chroma, cross-encoder rerank, return top `k` candidates.

    `rerank_query` should be the enriched function-analysis description when available;
    falls back to `query_text`.
    """
    client = get_client(persist_dir)
    try:
        col = client.get_collection(COLLECTION_NAME)
    except Exception:
        return []

    n = col.count()
    if n == 0:
        return []

    pool = max(k, min(chroma_k, n))
    res = col.query(query_texts=[query_text], n_results=pool)
    ids = (res.get("ids") or [[]])[0]
    docs = (res.get("documents") or [[]])[0]
    metas = (res.get("metadatas") or [[]])[0]
    dists = (res.get("distances") or [[]])[0] if res.get("distances") else [None] * len(ids)

    candidates: list[dict[str, Any]] = []
    for i, doc_id in enumerate(ids):
        meta = metas[i] if i < len(metas) else {}
        candidates.append(
            {
                "id": doc_id,
                "hs_code": (meta or {}).get("hs_code", ""),
                "description": (meta or {}).get("description", ""),
                "document": docs[i] if i < len(docs) else "",
                "metadata": meta or {},
                "distance": dists[i] if i < len(dists) else None,
            }
        )

    if len(candidates) <= 1:
        return candidates[:k]

    rq = (rerank_query or query_text).strip() or query_text
    pairs = [(rq, (c.get("document") or "")[:2000]) for c in candidates]
    scores = _get_reranker().predict(pairs)
    order = np.argsort(np.asarray(scores))[::-1][:k]
    return [candidates[int(j)] for j in order]


def query_hs_codes_full(
    persist_dir: Path,
    query_text: str,
    *,
    n: int = 20,
    rerank_query: str | None = None,
    chapters: list[str] | None = None,
) -> list[dict[str, Any]]:
    """Retrieve `n` from the full corpus, rerank, return top 6.

    When ``chapters`` is set (two-digit strings like ``"62"``), restrict the vector
    pool to documents whose metadata ``chapter`` is in that list (Chroma ``$in``).
    """
    k = 6
    client = get_client(persist_dir)
    try:
        col = client.get_collection(COLLECTION_FULL)
    except Exception:
        return []

    count = int(col.count())
    if count == 0:
        return []

    pool = max(k, min(n, count))
    where: dict[str, Any] | None = None
    if chapters:
        ch_f = [c.strip() for c in chapters if c and str(c).strip()]
        if ch_f:
            where = {"chapter": {"$in": ch_f}}
    q_kw: dict[str, Any] = dict(query_texts=[query_text], n_results=pool)
    if where is not None:
        q_kw["where"] = where
    try:
        res = col.query(**q_kw)
    except Exception:
        if where is not None:
            res = col.query(query_texts=[query_text], n_results=pool)
        else:
            return []
    ids = (res.get("ids") or [[]])[0]
    docs = (res.get("documents") or [[]])[0]
    metas = (res.get("metadatas") or [[]])[0]
    dists = (res.get("distances") or [[]])[0] if res.get("distances") else [None] * len(ids)

    candidates: list[dict[str, Any]] = []
    for i, doc_id in enumerate(ids):
        meta = metas[i] if i < len(metas) else {}
        candidates.append(
            {
                "id": doc_id,
                "hs_code": (meta or {}).get("hs_code", ""),
                "description": (meta or {}).get("description", ""),
                "document": docs[i] if i < len(docs) else "",
                "metadata": meta or {},
                "distance": dists[i] if i < len(dists) else None,
            }
        )

    if not candidates:
        return []

    if len(candidates) <= 1:
        return candidates[:k]

    rq = (rerank_query or query_text).strip() or query_text
    pairs = [(rq, (c.get("document") or "")[:2000]) for c in candidates]
    scores = _get_reranker().predict(pairs)
    order = np.argsort(np.asarray(scores))[::-1][:k]
    return [candidates[int(j)] for j in order]


def _hs_dedupe_key(hs_code: str | None) -> str:
    d = "".join(c for c in str(hs_code or "") if c.isdigit())
    if len(d) >= 6:
        return d[:6]
    if len(d) >= 4:
        return d[:4]
    return d or ""


def _chroma_pool_raw(
    col: Any,
    query_text: str,
    n_results: int,
    where: dict[str, Any] | None,
) -> list[dict[str, Any]]:
    """Single Chroma query — no rerank. Returns rows with distance."""
    if not (query_text or "").strip():
        return []
    q_kw: dict[str, Any] = dict(query_texts=[query_text.strip()], n_results=n_results)
    if where is not None:
        q_kw["where"] = where
    try:
        res = col.query(**q_kw)
    except Exception:
        return []
    ids = (res.get("ids") or [[]])[0]
    docs = (res.get("documents") or [[]])[0]
    metas = (res.get("metadatas") or [[]])[0]
    dists = (res.get("distances") or [[]])[0] if res.get("distances") else [None] * len(ids)
    out: list[dict[str, Any]] = []
    for i, doc_id in enumerate(ids):
        meta = metas[i] if i < len(metas) else {}
        out.append(
            {
                "id": doc_id,
                "hs_code": (meta or {}).get("hs_code", ""),
                "description": (meta or {}).get("description", ""),
                "document": docs[i] if i < len(docs) else "",
                "metadata": meta or {},
                "distance": dists[i] if i < len(dists) else None,
            }
        )
    return out


def query_hs_codes_ensemble(
    persist_dir: Path,
    *,
    primary_text: str,
    material_text: str,
    function_text: str,
    chapters: list[str] | None = None,
    rerank_query: str | None = None,
    pool: int = 30,
    final_k: int = 6,
) -> list[dict[str, Any]]:
    """3-query ensemble: chapter-biased primary + unrestricted material + function; merge, boost primary, rerank."""
    client = get_client(persist_dir)
    try:
        col = client.get_collection(COLLECTION_FULL)
    except Exception:
        return []

    count = int(col.count())
    if count == 0:
        return []

    n_pool = max(1, min(pool, count))
    where: dict[str, Any] | None = None
    if chapters:
        ch_f = [c.strip() for c in chapters if c and str(c).strip()]
        if ch_f:
            where = {"chapter": {"$in": ch_f}}

    primary_rows: list[dict[str, Any]] = []
    if where is not None:
        primary_rows = _chroma_pool_raw(col, primary_text, n_pool, where)
        if len(primary_rows) < 3:
            primary_rows = _chroma_pool_raw(col, primary_text, n_pool, None)
    else:
        primary_rows = _chroma_pool_raw(col, primary_text, n_pool, None)

    mat_q = (material_text or "").strip() or (primary_text or "").strip()
    fn_q = (function_text or "").strip() or (primary_text or "").strip()
    material_rows = _chroma_pool_raw(col, mat_q, n_pool, None)
    function_rows = _chroma_pool_raw(col, fn_q, n_pool, None)

    tagged: list[dict[str, Any]] = []
    for c in primary_rows:
        tagged.append({**dict(c), "source": "primary"})
    for c in material_rows:
        tagged.append({**dict(c), "source": "material"})
    for c in function_rows:
        tagged.append({**dict(c), "source": "function"})

    if not tagged:
        return []

    # Dedupe by HS key: keep best Chroma distance; tie-break by source priority.
    pri_rank = {"primary": 3, "material": 2, "function": 1}
    best: dict[str, dict[str, Any]] = {}
    best_meta: dict[str, tuple[float, int]] = {}

    for c in tagged:
        key = _hs_dedupe_key(str(c.get("hs_code", "")))
        if not key:
            key = str(c.get("id", ""))
        dist = c.get("distance")
        try:
            dist_f = float(dist) if dist is not None else float("inf")
        except (TypeError, ValueError):
            dist_f = float("inf")
        src = str(c.get("source", "function"))
        pr = pri_rank.get(src, 0)
        if key not in best_meta:
            best[key] = dict(c)
            best_meta[key] = (dist_f, pr)
            continue
        old_d, old_p = best_meta[key]
        if dist_f < old_d or (dist_f == old_d and pr > old_p):
            best[key] = dict(c)
            best_meta[key] = (dist_f, pr)

    merged = list(best.values())
    if len(merged) <= 1:
        return merged[:final_k]

    rq = (rerank_query or primary_text or mat_q).strip()
    pairs = [(rq, (c.get("document") or "")[:2000]) for c in merged]
    scores = np.asarray(_get_reranker().predict(pairs), dtype=float)
    boost = np.array(
        [1.2 if str(c.get("source")) == "primary" else 1.0 for c in merged],
        dtype=float,
    )
    adj = scores * boost
    order = np.argsort(adj)[::-1][:final_k]
    out = []
    for j in order:
        row = dict(merged[int(j)])
        row.setdefault("source", "primary")
        out.append(row)
    return out


def _chapter_digits_from_hs(hs_code: str) -> str | None:
    d = "".join(c for c in str(hs_code) if c.isdigit())
    if not d:
        return None
    if len(d) >= 4:
        return d[:2]
    if len(d) == 3:
        return "0" + d[0]
    if len(d) == 2:
        return d
    return f"0{d}"


def chapter_from_hs_code(hs_code: str) -> str | None:
    """Two-digit chapter string (01–97) implied by an HS code string."""
    return _chapter_digits_from_hs(hs_code)


def _load_chapter_notes_map(data_dir: Path) -> dict[str, Any]:
    path = data_dir / "chapter_notes" / "chapter_notes.json"
    if not path.exists():
        return {}
    with path.open(encoding="utf-8") as f:
        return json.load(f)


def query_with_chapter_notes(
    data_dir: Path,
    hs_code: str,
    query: str | None = None,
) -> str:
    """Return formatted Chapter Notes text for the chapter implied by `hs_code`."""
    _ = query  # reserved for future lexical filtering
    ch = _chapter_digits_from_hs(hs_code)
    if not ch:
        return ""
    return format_chapter_notes_for_chapter(data_dir, ch)


def format_chapter_notes_for_chapter(data_dir: Path, chapter: str) -> str:
    notes_root = _load_chapter_notes_map(data_dir)
    key = f"chapter_{chapter}"
    block = notes_root.get(key)
    if not isinstance(block, dict):
        return ""
    lines: list[str] = [f"Chapter {int(chapter):02d} — legal notes summary:"]
    nlist = block.get("notes") or []
    if nlist:
        lines.append("Notes:")
        lines.extend(f"  - {x}" for x in nlist if x)
    excl = block.get("exclusions") or []
    if excl:
        lines.append("Exclusions:")
        lines.extend(f"  - {x}" for x in excl if x)
    dist = block.get("key_distinctions") or []
    if dist:
        lines.append("Key distinctions:")
        lines.extend(f"  - {x}" for x in dist if x)
    return "\n".join(lines).strip()


def format_chapter_notes_for_chapters(data_dir: Path, chapters: list[str]) -> str:
    parts: list[str] = []
    seen: set[str] = set()
    for raw in chapters:
        s = str(raw).strip()
        if not s:
            continue
        if s.isdigit():
            ch = f"{int(s):02d}"
        else:
            ch = s
        if ch in seen:
            continue
        seen.add(ch)
        block = format_chapter_notes_for_chapter(data_dir, ch)
        if block:
            parts.append(block)
    return "\n\n".join(parts)


def query_cbic_precedents(
    persist_dir: Path,
    query_text: str,
    *,
    k: int = 3,
    chroma_k: int = 12,
    rerank_query: str | None = None,
) -> list[dict[str, Any]]:
    client = get_client(persist_dir)
    try:
        col = client.get_collection(COLLECTION_CBIC)
    except Exception:
        return []

    n = int(col.count())
    if n == 0:
        return []

    pool = max(k, min(chroma_k, n))
    res = col.query(query_texts=[query_text], n_results=pool)
    ids = (res.get("ids") or [[]])[0]
    docs = (res.get("documents") or [[]])[0]
    metas = (res.get("metadatas") or [[]])[0]

    candidates: list[dict[str, Any]] = []
    for i, doc_id in enumerate(ids):
        meta = metas[i] if i < len(metas) else {}
        m = meta or {}
        candidates.append(
            {
                "id": doc_id,
                "ruling_id": m.get("ruling_id", ""),
                "product_description": m.get("product_description", ""),
                "hs_code_ruled": m.get("hs_code_ruled", ""),
                "ruling_reasoning": m.get("ruling_reasoning", ""),
                "ruling_date": m.get("ruling_date", ""),
                "document": docs[i] if i < len(docs) else "",
                "metadata": m,
            }
        )

    if len(candidates) <= 1:
        return candidates[:k]

    rq = (rerank_query or query_text).strip() or query_text
    pairs = [(rq, (c.get("document") or "")[:2000]) for c in candidates]
    scores = _get_reranker().predict(pairs)
    order = np.argsort(np.asarray(scores))[::-1][:k]
    return [candidates[int(j)] for j in order]
