"""DutyCalculator deterministic tests."""

from pathlib import Path

import pytest

from src.duty.calculator import DutyCalculator

DATA = Path(__file__).resolve().parents[1] / "data"


def test_mfn_uae_jewelry():
    calc = DutyCalculator(DATA)
    r = calc.compute(4500.0, "AE", "7113.11")
    assert r["currency"] == "AED"
    assert r["product_value_dest"] > 0
    assert r["mfn_duty_rate_pct"] == 5.0
    assert r["duty_amount"] >= 0
    assert r["total_landed_cost"] >= r["product_value_dest"]


def test_fta_uae_prefers_zero_when_available():
    calc = DutyCalculator(DATA)
    r = calc.compute(4500.0, "AE", "7113.11")
    fta = r.get("fta_savings") or {}
    if fta.get("preferential_rate") is not None:
        assert r["duty_amount"] == 0.0 or r["effective_duty_rate_pct"] == 0.0


def test_de_minimis_ae():
    calc = DutyCalculator(DATA)
    r = calc.compute(50.0, "AE", "7113.11")
    if r["product_value_dest"] <= 1000:
        assert r["de_minimis_applied"] is True
        assert r["duty_amount"] == 0.0
