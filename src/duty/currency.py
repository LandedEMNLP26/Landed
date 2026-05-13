"""Hardcoded FX rates (INR → destination) and country → currency mapping."""

from __future__ import annotations

# Rates: multiply INR by rate to get destination currency (indicative / static)
INR_TO_DEST_RATES: dict[str, float] = {
    "AED": 0.0442,
    "USD": 0.0120,
    "GBP": 0.0095,
    "AUD": 0.0185,
    "SAR": 0.0450,
    "ZAR": 0.2100,
}

COUNTRY_TO_CURRENCY: dict[str, str] = {
    "AE": "AED",
    "UAE": "AED",
    "US": "USD",
    "USA": "USD",
    "UNITED STATES": "USD",
    "GB": "GBP",
    "UK": "GBP",
    "UNITED KINGDOM": "GBP",
    "AU": "AUD",
    "AUSTRALIA": "AUD",
    "SA": "SAR",
    "SAUDI ARABIA": "SAR",
    "KSA": "SAR",
    "ZA": "ZAR",
    "SOUTH AFRICA": "ZAR",
    "ZAF": "ZAR",
}


def normalize_country_code(destination: str) -> str:
    s = destination.strip().upper()
    aliases = {
        "UAE": "AE",
        "UNITED ARAB EMIRATES": "AE",
        "USA": "US",
        "UNITED STATES": "US",
        "UNITED STATES OF AMERICA": "US",
        "UK": "GB",
        "UNITED KINGDOM": "GB",
        "GREAT BRITAIN": "GB",
        "AUSTRALIA": "AU",
        "SAUDI ARABIA": "SA",
        "KSA": "SA",
        "SOUTH AFRICA": "ZA",
        "ZAF": "ZA",
    }
    return aliases.get(s, s if len(s) == 2 else s)


def get_currency_for_country(country_code: str) -> str:
    code = normalize_country_code(country_code)
    cur = COUNTRY_TO_CURRENCY.get(code)
    if cur:
        return cur
    cur = COUNTRY_TO_CURRENCY.get(country_code.upper())
    if cur:
        return cur
    return "USD"


def inr_to_destination(inr: float, currency: str) -> tuple[float, float]:
    """Return (amount in destination currency, rate used)."""
    rate = INR_TO_DEST_RATES.get(currency.upper(), INR_TO_DEST_RATES["USD"])
    return round(inr * rate, 2), rate
