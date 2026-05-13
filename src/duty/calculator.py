"""MFN duty, de minimis, VAT, and FTA savings (deterministic)."""

from __future__ import annotations

import csv
import json
from pathlib import Path
from typing import Any, Optional

from src.duty.currency import get_currency_for_country, inr_to_destination, normalize_country_code
from src.duty.fta import FTALookup


class DutyCalculator:
    def __init__(self, data_dir: Path) -> None:
        self.data_dir = Path(data_dir)
        self._mfn: dict[str, dict[str, float]] = {}
        self._load_mfn_tables()
        self._de_minimis = self._load_json(self.data_dir / "de_minimis.json", {})
        self._vat = self._load_json(self.data_dir / "vat_rates.json", {})
        self.fta = FTALookup(self.data_dir)

    def _load_json(self, path: Path, default: Any) -> Any:
        if not path.exists():
            return default
        with path.open(encoding="utf-8") as f:
            return json.load(f)

    def _load_mfn_tables(self) -> None:
        duty_dir = self.data_dir / "duty_rates"
        if not duty_dir.exists():
            return
        for path in duty_dir.glob("*.csv"):
            parts = path.stem.split("_", 1)
            if len(parts) < 2:
                continue
            iso = parts[0].upper()
            rows: dict[str, float] = {}
            with path.open(newline="", encoding="utf-8") as f:
                for row in csv.DictReader(f):
                    prefix = (row.get("hs_prefix") or "").strip()
                    try:
                        pct = float(row.get("duty_rate_pct") or 0)
                    except ValueError:
                        pct = 0.0
                    rows[prefix] = pct
            self._mfn[iso] = rows

    def mfn_rate(self, country_code: str, hs_code: str) -> float:
        iso = normalize_country_code(country_code)
        table = self._mfn.get(iso, {})
        prefix = self._hs_prefix(hs_code)
        if prefix in table:
            return table[prefix]
        if len(prefix) >= 2 and prefix[:2] in table:
            return table[prefix[:2]]
        return table.get("default", 5.0)

    @staticmethod
    def _hs_prefix(hs_code: str) -> str:
        cleaned = hs_code.replace(".", "").replace(" ", "")
        if len(cleaned) >= 2:
            return cleaned[:2]
        return cleaned.ljust(2, "0")

    def compute(
        self,
        price_inr: float,
        destination_country: str,
        hs_code: str,
    ) -> dict[str, Any]:
        code = normalize_country_code(destination_country)
        currency = get_currency_for_country(code)
        value_dest, fx_rate = inr_to_destination(price_inr, currency)

        mfn_pct = self.mfn_rate(code, hs_code)
        fta_info = self.fta.lookup(code, hs_code)
        preferential_pct: Optional[float] = (
            float(fta_info["preferential_rate_pct"]) if fta_info else None
        )
        applied_tariff_pct = (
            preferential_pct if preferential_pct is not None else mfn_pct
        )

        dm = self._de_minimis.get(code, {})
        threshold = float(dm.get("threshold", 0) or 0)
        applies = (dm.get("applies_to") or "").lower()

        de_minimis_applied = False
        duty_mfn_amount = round(value_dest * mfn_pct / 100.0, 2)
        duty_effective_amount = round(value_dest * applied_tariff_pct / 100.0, 2)

        if threshold > 0 and value_dest <= threshold:
            if applies == "duty_and_tax":
                de_minimis_applied = True
                duty_mfn_amount = 0.0
                duty_effective_amount = 0.0
                applied_tariff_pct = 0.0
            elif applies == "duty_only":
                de_minimis_applied = True
                duty_mfn_amount = 0.0
                duty_effective_amount = 0.0
                applied_tariff_pct = 0.0

        duty_type = "MFN"
        if fta_info and preferential_pct is not None and preferential_pct < mfn_pct:
            duty_type = "FTA" if not de_minimis_applied else "MFN"
        if fta_info and preferential_pct is not None and not de_minimis_applied:
            duty_type = "FTA" if preferential_pct < mfn_pct else "MFN"

        vat_cfg = self._vat.get(code, {"rate": 0.0, "name": "VAT", "on_duty": True})
        vat_rate = float(vat_cfg.get("rate", 0) or 0)
        vat_name = str(vat_cfg.get("name", "VAT"))
        on_duty = bool(vat_cfg.get("on_duty", True))

        if de_minimis_applied and applies == "duty_and_tax":
            vat_amount = 0.0
        else:
            vat_base = value_dest + (duty_effective_amount if on_duty else 0.0)
            vat_amount = round(vat_base * vat_rate / 100.0, 2)

        total = round(value_dest + duty_effective_amount + vat_amount, 2)

        duty_without_fta = (
            0.0 if de_minimis_applied else round(value_dest * mfn_pct / 100.0, 2)
        )
        duty_with_fta = duty_effective_amount
        if fta_info and preferential_pct is not None:
            duty_with_fta = round(value_dest * preferential_pct / 100.0, 2)
            if de_minimis_applied:
                duty_with_fta = 0.0
        savings = round(max(0.0, duty_without_fta - duty_with_fta), 2)

        fta_applicable = bool(
            fta_info
            and preferential_pct is not None
            and not de_minimis_applied
            and preferential_pct < mfn_pct
        )
        fx = float(fx_rate) if fx_rate else 0.0
        std_inr = round(duty_without_fta / fx, 2) if fx > 0 else None
        pref_inr = round(duty_with_fta / fx, 2) if fx > 0 else None

        fta_block: dict[str, Any] = {
            "fta_applicable": fta_applicable,
            "fta_name": fta_info["fta_name"] if fta_info else None,
            "fta_rate": preferential_pct,
            "standard_duty_rate_pct": mfn_pct,
            "preferential_rate": preferential_pct,
            "standard_duty_inr": std_inr,
            "preferential_duty_inr": pref_inr,
            "duty_with_fta": duty_with_fta if fta_info else None,
            "duty_without_fta": duty_without_fta,
            "savings_per_order": savings if fta_info and not de_minimis_applied else None,
            "requires_coo": fta_info["requires_coo"] if fta_info else None,
            "rules_of_origin": fta_info["rules_of_origin"] if fta_info else None,
        }
        if de_minimis_applied and fta_info:
            fta_block["savings_per_order"] = None
        if not fta_applicable:
            fta_block["fta_rate"] = None
            fta_block["preferential_duty_inr"] = None

        display_effective_rate = (
            0.0 if de_minimis_applied else float(applied_tariff_pct)
        )

        return {
            "product_value_inr": round(price_inr, 2),
            "product_value_dest": value_dest,
            "currency": currency,
            "exchange_rate": fx_rate,
            "mfn_duty_rate_pct": mfn_pct,
            "effective_duty_rate_pct": display_effective_rate,
            "duty_type": duty_type,
            "duty_amount": duty_effective_amount,
            "vat_name": vat_name,
            "vat_rate_pct": vat_rate,
            "vat_amount": vat_amount,
            "total_landed_cost": total,
            "de_minimis_applied": de_minimis_applied,
            "fta_savings": fta_block,
        }
