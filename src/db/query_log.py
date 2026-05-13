"""SQLite query log for landed-cost runs (stdlib sqlite3 only)."""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import Any


DDL = """
CREATE TABLE IF NOT EXISTS query_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id TEXT,
    query TEXT NOT NULL,
    product_desc TEXT,
    destination_country TEXT,
    cif_value REAL,
    hs_code_returned TEXT,
    confidence REAL,
    is_retry BOOLEAN DEFAULT FALSE,
    fta_applicable BOOLEAN,
    total_landed_usd REAL,
    correction_submitted BOOLEAN DEFAULT FALSE,
    corrected_hs_code TEXT,
    model_used TEXT,
    latency_ms INTEGER,
    timestamp TEXT DEFAULT (datetime('now'))
);
"""


def init_db(db_path: Path) -> None:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(db_path))
    try:
        conn.execute(DDL)
        conn.commit()
    finally:
        conn.close()


def log_query(
    db_path: Path,
    session_id: str,
    query: str,
    result_dict: dict[str, Any],
    model_used: str,
    latency_ms: int,
) -> None:
    """Persist one landed-cost outcome. `result_dict` should mirror AgentState-like keys."""
    clf = result_dict.get("classification") or {}
    duty = result_dict.get("duty_result") or {}
    fta = duty.get("fta_savings") or {}
    ver = result_dict.get("verification") or {}

    fta_ok = bool(fta.get("fta_name"))
    total = duty.get("total_landed_cost")
    try:
        total_f = float(total) if total is not None else None
    except (TypeError, ValueError):
        total_f = None

    conf = float(ver.get("final_confidence", clf.get("confidence", 0)) or 0)

    conn = sqlite3.connect(str(db_path))
    try:
        conn.execute(
            """
            INSERT INTO query_log (
                session_id, query, product_desc, destination_country, cif_value,
                hs_code_returned, confidence, is_retry, fta_applicable, total_landed_usd,
                correction_submitted, corrected_hs_code, model_used, latency_ms
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                session_id,
                query,
                result_dict.get("product_description"),
                result_dict.get("destination_country"),
                result_dict.get("price_inr"),
                str(clf.get("hs_code", "")),
                conf,
                1 if result_dict.get("is_retry") else 0,
                1 if fta_ok else 0,
                total_f,
                0,
                None,
                model_used,
                latency_ms,
            ),
        )
        conn.commit()
    finally:
        conn.close()


def submit_correction(db_path: Path, session_id: str, corrected_hs_code: str) -> None:
    conn = sqlite3.connect(str(db_path))
    try:
        conn.execute(
            """
            UPDATE query_log
            SET correction_submitted = 1,
                corrected_hs_code = ?
            WHERE id = (
                SELECT id FROM query_log WHERE session_id = ? ORDER BY id DESC LIMIT 1
            )
            """,
            (corrected_hs_code, session_id),
        )
        conn.commit()
    finally:
        conn.close()


def fetch_recent(db_path: Path, limit: int = 50) -> list[dict[str, Any]]:
    conn = sqlite3.connect(str(db_path))
    conn.row_factory = sqlite3.Row
    try:
        cur = conn.execute(
            "SELECT * FROM query_log ORDER BY id DESC LIMIT ?",
            (limit,),
        )
        rows = cur.fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()
