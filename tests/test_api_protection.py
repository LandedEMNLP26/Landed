"""API key enforcement and rate limiter (no full agent)."""

import pytest
from fastapi import HTTPException

from src.config import Settings
from src.http_middleware import enforce_optional_api_key
from src.rate_limit import LandedCostRateLimiter


def test_enforce_api_key_off_allows_missing():
    s = Settings(
        landed_require_api_key=False,
        landed_api_keys="secret",
    )
    enforce_optional_api_key(s, None)


def test_enforce_api_key_on_rejects_missing():
    s = Settings(
        landed_require_api_key=True,
        landed_api_keys="a,b",
    )
    with pytest.raises(HTTPException) as ei:
        enforce_optional_api_key(s, None)
    assert ei.value.status_code == 401


def test_enforce_api_key_on_accepts_token():
    s = Settings(landed_require_api_key=True, landed_api_keys="good , other")
    enforce_optional_api_key(s, "good")


def test_enforce_api_key_misconfigured_empty_keys():
    s = Settings(landed_require_api_key=True, landed_api_keys="  ")
    with pytest.raises(HTTPException) as ei:
        enforce_optional_api_key(s, "x")
    assert ei.value.status_code == 503


def test_rate_limiter_disabled():
    lim = LandedCostRateLimiter(0)
    for _ in range(100):
        lim.check("same")


def test_rate_limiter_blocks_burst():
    lim = LandedCostRateLimiter(3)
    lim.check("u1")
    lim.check("u1")
    lim.check("u1")
    with pytest.raises(HTTPException) as ei:
        lim.check("u1")
    assert ei.value.status_code == 429
