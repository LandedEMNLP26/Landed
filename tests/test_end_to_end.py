"""FastAPI endpoint tests (in-process, graph mocked for CI stability)."""

from pathlib import Path
from unittest.mock import MagicMock

from fastapi.testclient import TestClient

from src.duty.calculator import DutyCalculator
from src.main import app

DATA = Path(__file__).resolve().parents[1] / "data"


def test_health():
    with TestClient(app) as client:
        r = client.get("/api/v1/health")
    assert r.status_code == 200
    assert r.json().get("status") == "ok"


def test_supported_countries():
    with TestClient(app) as client:
        r = client.get("/api/v1/supported-countries")
    assert r.status_code == 200
    codes = [c["code"] for c in r.json().get("countries", [])]
    assert "AE" in codes
    assert "US" in codes


def test_eval_results_large_missing_file_returns_error_message():
    from src import main as main_mod

    orig = main_mod.EVAL_RESULTS_LARGE_JSON
    try:
        tmp = Path(__file__).resolve().parent / "_tmp_missing_large_eval.json"
        if tmp.exists():
            tmp.unlink()
        main_mod.EVAL_RESULTS_LARGE_JSON = tmp
        with TestClient(app) as client:
            r = client.get("/api/v1/eval-results-large")
        assert r.status_code == 200
        body = r.json()
        assert "error" in body
        assert "eval_large" in body["error"]
    finally:
        main_mod.EVAL_RESULTS_LARGE_JSON = orig


def test_landed_cost_returns_shape():
    calc = DutyCalculator(DATA)

    def _invoke(state):
        duty = calc.compute(
            float(state["price_inr"]), state["destination_country"], "0910.30"
        )
        return {
            **state,
            "classification": {
                "hs_code": "0910.30",
                "hs_description": "Turmeric (curcuma)",
                "confidence": 0.9,
                "reasoning": "Test stub.",
                "key_factors": ["spice"],
                "alternatives": [],
            },
            "verification": {
                "final_confidence": 0.9,
                "confidence_label": "High — suitable for pricing decisions",
                "buyer_friendly_explanation": "This is kitchen spice turmeric powder.",
            },
            "duty_result": duty,
            "reasoning_chain": [{"step": "duty_computation", "summary": "stub"}],
            "ambiguous_classification": False,
        }

    mock_g = MagicMock()
    mock_g.invoke.side_effect = _invoke

    with TestClient(app) as client:
        app.state.graph = mock_g
        payload = {
            "product_title": "Organic Turmeric Powder",
            "product_description": "100% organic turmeric from Erode",
            "material": "Turmeric",
            "weight_grams": 500,
            "price_inr": 450,
            "destination_country": "AE",
        }
        r = client.post("/api/v1/landed-cost", json=payload)
    assert r.status_code == 200, r.text
    data = r.json()
    assert data.get("hs_code")
    assert isinstance(data["reasoning_chain"], list)
    assert data.get("breakdown", {}).get("total_landed_cost") is not None
    assert data.get("simple_explanation")
