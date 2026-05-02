from __future__ import annotations

import html
import math
import re
from pathlib import Path
from typing import Any

from .config import DEFAULT_EXCLUDED_TICKERS, PROMPT_PATH

def read_prompt(path: Path = PROMPT_PATH) -> str:
    if not path.exists():
        return ""
    for encoding in ("utf-8", "utf-8-sig", "cp1252"):
        try:
            return path.read_text(encoding=encoding)
        except UnicodeDecodeError:
            continue
    return path.read_text(errors="replace")


def safe_float(value: Any) -> float | None:
    if value is None:
        return None
    try:
        result = float(value)
    except (TypeError, ValueError):
        return None
    if math.isnan(result) or math.isinf(result):
        return None
    return result


def clamp(value: float, low: float = 1.0, high: float = 10.0) -> float:
    return max(low, min(high, value))


def format_money(value: Any, currency: str | None = "USD") -> str:
    number = safe_float(value)
    if number is None:
        return "n/a"
    sign = "-" if number < 0 else ""
    number = abs(number)
    prefix = "$" if not currency or currency.upper() in {"USD", "CAD", "AUD"} else ""
    suffix = "" if not currency else f" {currency.upper()}"
    if number >= 1_000_000_000:
        return f"{sign}{prefix}{number / 1_000_000_000:.2f}B{suffix}"
    if number >= 1_000_000:
        return f"{sign}{prefix}{number / 1_000_000:.1f}M{suffix}"
    if number >= 1_000:
        return f"{sign}{prefix}{number / 1_000:.1f}K{suffix}"
    return f"{sign}{prefix}{number:.0f}{suffix}"


def format_price(value: Any, currency: str | None = "USD") -> str:
    number = safe_float(value)
    if number is None:
        return "n/a"
    prefix = "$" if not currency or currency.upper() in {"USD", "CAD", "AUD"} else ""
    suffix = "" if not currency else f" {currency.upper()}"
    if abs(number) >= 100:
        return f"{prefix}{number:,.2f}{suffix}"
    return f"{prefix}{number:,.3f}{suffix}" if abs(number) < 1 else f"{prefix}{number:,.2f}{suffix}"


def format_percent(value: Any) -> str:
    number = safe_float(value)
    if number is None:
        return "n/a"
    return f"{number * 100:.1f}%"


def escape_html(value: Any) -> str:
    return html.escape(str(value), quote=True)


def parse_tickers(raw: str) -> list[str]:
    tokens = re.split(r"[\s,;]+", raw.upper())
    tickers = []
    for token in tokens:
        clean = token.strip()
        if clean and clean not in tickers:
            tickers.append(clean)
    return tickers


def default_ticker_text(universe: list[dict[str, Any]]) -> str:
    return ", ".join(candidate["ticker"] for candidate in universe)


def default_exclusion_text() -> str:
    return ", ".join(DEFAULT_EXCLUDED_TICKERS)


def merge_tickers(*ticker_groups: list[str]) -> list[str]:
    merged: list[str] = []
    for group in ticker_groups:
        for ticker in group:
            clean = ticker.strip().upper()
            if clean and clean not in merged:
                merged.append(clean)
    return merged


def candidate_lookup(universe: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    return {candidate["ticker"].upper(): candidate for candidate in universe}


def fallback_candidate(ticker: str) -> dict[str, Any]:
    return {
        "ticker": ticker,
        "is_dynamic": True,
        "company_hint": ticker,
        "exchange_hint": "",
        "theme": "User-added candidate",
        "bottleneck": "No qualitative bottleneck thesis loaded.",
        "thesis": "This ticker has no local qualitative thesis yet, so the dashboard applies a conservative base score and relies mostly on live financial data.",
        "catalysts": "Add catalyst notes to the selected screener universe for a stricter prompt match.",
        "primary_risk": "Insufficient qualitative research in the local universe.",
        "ten_x_traits": "",
        "bottleneck_strength": 5.5,
        "catalyst_visibility": 5.5,
        "competitive_defensibility": 5.5,
        "management_quality": 5.0,
        "management_notes": "No local management thesis loaded; verify proxy, insider filings, dilution history, and milestone execution.",
        "narrative_gap": 5.5,
        "picks_and_shovels": False,
    }

