"""FTA preferential rate lookup from static CSV files."""

from __future__ import annotations

import csv
from pathlib import Path
from typing import Optional

from src.duty.currency import normalize_country_code


class FTALookup:
    """Load India FTA schedules keyed by destination country."""

    def __init__(self, data_dir: Path) -> None:
        self._schedules: dict[str, list[dict[str, str]]] = {}
        fta_dir = data_dir / "fta_rates"
        mappings = [
            ("AE", "india_uae_cepa.csv", "India-UAE CEPA"),
            ("AU", "india_australia_ecta.csv", "India-Australia ECTA"),
        ]
        for iso, filename, display in mappings:
            path = fta_dir / filename
            rows: list[dict[str, str]] = []
            if path.exists():
                with path.open(newline="", encoding="utf-8") as f:
                    for row in csv.DictReader(f):
                        row["_fta_name"] = display
                        rows.append(row)
            self._schedules[iso] = rows

    def lookup(
        self, country_code: str, hs_code: str
    ) -> Optional[dict]:
        """
        Return dict with preferential_rate_pct, rules_of_origin, requires_coo, fta_name
        if chapter prefix matches; else None.
        """
        code = normalize_country_code(country_code)
        rows = self._schedules.get(code)
        if not rows:
            return None
        prefix = self._hs_prefix(hs_code)
        for row in rows:
            row_prefix = (row.get("hs_prefix") or "").strip()
            if row_prefix == prefix:
                try:
                    rate = float(row.get("preferential_rate_pct", "0") or 0)
                except ValueError:
                    rate = 0.0
                return {
                    "preferential_rate_pct": rate,
                    "rules_of_origin": row.get("rules_of_origin", ""),
                    "requires_coo": str(row.get("requires_coo", "")).lower() in ("true", "1", "yes"),
                    "fta_name": row.get("_fta_name", "FTA"),
                }
        return None

    @staticmethod
    def _hs_prefix(hs_code: str) -> str:
        cleaned = hs_code.replace(".", "").replace(" ", "")
        if len(cleaned) >= 2:
            return cleaned[:2]
        return cleaned.ljust(2, "0")
