#!/usr/bin/env python3
"""Ingest HS JSON corpora and CBIC rulings into ChromaDB (three collections)."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.config import get_settings
from src.rag.vector_store import (
    COLLECTION_CBIC,
    COLLECTION_FULL,
    COLLECTION_NAME,
    collection_document_count,
    get_client,
    ingest_cbic_rulings,
    ingest_hs_full_jsons,
    ingest_hs_jsons,
)


def main() -> None:
    settings = get_settings()
    hs_dir = settings.data_dir / "hs_codes"
    hs_full_dir = settings.data_dir / "hs_codes_full"
    cbic_dir = settings.data_dir / "cbic_rulings"

    if not hs_dir.is_dir():
        print(f"HS directory not found: {hs_dir}", file=sys.stderr)
        sys.exit(1)

    n_legacy = ingest_hs_jsons(hs_dir, settings.vector_store_path, reset=True)
    n_full = 0
    if hs_full_dir.is_dir():
        n_full = ingest_hs_full_jsons(hs_full_dir, settings.vector_store_path, reset=True)
    else:
        print(f"Full corpus dir missing (skip): {hs_full_dir}", file=sys.stderr)

    n_cbic = 0
    if cbic_dir.is_dir():
        n_cbic = ingest_cbic_rulings(cbic_dir, settings.vector_store_path, reset=True)
    else:
        print(f"CBIC rulings dir missing (skip): {cbic_dir}", file=sys.stderr)

    client = get_client(settings.vector_store_path)
    c_leg = collection_document_count(client, COLLECTION_NAME)
    c_full = collection_document_count(client, COLLECTION_FULL)
    c_cbic = collection_document_count(client, COLLECTION_CBIC)

    print(f"Ingest complete under {settings.vector_store_path}")
    print(f"  {COLLECTION_NAME}: {c_leg} documents (legacy)")
    print(f"  {COLLECTION_FULL}: {c_full} documents")
    print(f"  {COLLECTION_CBIC}: {c_cbic} documents")


if __name__ == "__main__":
    main()
