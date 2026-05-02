from __future__ import annotations

from pathlib import Path
from typing import Any

from .universes import DEFAULT_UNIVERSE, LARGE_CAP_UNIVERSE, MID_CAP_UNIVERSE

ROOT = Path(__file__).resolve().parents[1]
PROMPT_PATH = ROOT / "stock_prompt.txt"
MIDCAP_PROMPT_PATH = ROOT / "midcap_prompt.txt"
LARGECAP_PROMPT_PATH = ROOT / "largecap_prompt.txt"

PRIMARY_MIN_CAP = 500_000_000
PRIMARY_MAX_CAP = 2_000_000_000
EXCEPTION_MAX_CAP = 5_000_000_000
MIDCAP_MIN_CAP = 5_000_000_000
MIDCAP_MAX_CAP = 20_000_000_000
LARGECAP_MIN_CAP = 20_000_000_000

WEIGHTS = {
    "bottleneck_strength": 0.18,
    "catalyst_visibility": 0.15,
    "valuation_asymmetry": 0.15,
    "balance_sheet_survivability": 0.13,
    "management_quality": 0.14,
    "competitive_defensibility": 0.10,
    "narrative_gap": 0.05,
    "market_confirmation": 0.10,
}

DEFAULT_EXCLUDED_TICKERS: dict[str, str] = {}
YAHOO_US_CANADA_EXCHANGES = ("NMS", "NGM", "NCM", "NYQ", "ASE", "TOR", "VAN")

SCREENER_CONFIGS: dict[str, dict[str, Any]] = {
    "micro": {
        "label": "Micro / early-stage asymmetric",
        "title": "Asymmetric Stock Dashboard",
        "prompt_path": PROMPT_PATH,
        "universe": DEFAULT_UNIVERSE,
        "min_cap": PRIMARY_MIN_CAP,
        "max_cap": PRIMARY_MAX_CAP,
        "exception_max_cap": EXCEPTION_MAX_CAP,
        "allow_exception_toggle": True,
        "exception_label": "$2B-$5B exception",
        "allowed_exchanges": "global",
        "exchange_description": "major regulated global exchanges",
        "min_bottleneck": 7.0,
        "min_management": 5.0,
        "min_traits": 4,
        "base_score_floor": 7.0,
        "default_min_score": 7.0,
        "high_probability_max_cap": PRIMARY_MAX_CAP,
        "dark_horse_cap": 500_000_000,
        "upside_label": "10x probability",
        "thesis_label": "Why this can 5x-10x",
        "cap_description": "$500M-$2B primary, with optional $2B-$5B exceptions",
        "csv_name": "microcap_stock_dashboard_scores.csv",
        "required_entry_upside": 0.50,
        "fallback_entry_discount": 0.18,
        "fallback_trim_upside": 0.50,
        "fallback_exit_upside": 1.00,
        "risk_stop_pct": 0.25,
        "benchmark_symbol": "IWM",
    },
    "midcap": {
        "label": "Canada/US mid-cap bottlenecks",
        "title": "Canada/US Mid-Cap Screener",
        "prompt_path": MIDCAP_PROMPT_PATH,
        "universe": MID_CAP_UNIVERSE,
        "min_cap": MIDCAP_MIN_CAP,
        "max_cap": MIDCAP_MAX_CAP,
        "exception_max_cap": None,
        "allow_exception_toggle": False,
        "exception_label": "",
        "allowed_exchanges": "us_canada",
        "exchange_description": "U.S. and Canadian exchanges only",
        "min_bottleneck": 6.5,
        "min_management": 5.5,
        "min_traits": 3,
        "base_score_floor": 6.8,
        "default_min_score": 6.8,
        "high_probability_max_cap": MIDCAP_MAX_CAP,
        "dark_horse_cap": 7_500_000_000,
        "upside_label": "3-5x probability",
        "thesis_label": "Why this can 2x-5x",
        "cap_description": "$5B-$20B reported market cap",
        "csv_name": "midcap_stock_dashboard_scores.csv",
        "required_entry_upside": 0.35,
        "fallback_entry_discount": 0.12,
        "fallback_trim_upside": 0.30,
        "fallback_exit_upside": 0.60,
        "risk_stop_pct": 0.18,
        "benchmark_symbol": "SPY",
    },
    "largecap": {
        "label": "Canada/US large-cap bottlenecks",
        "title": "Canada/US 20B+ Bottleneck Screener",
        "prompt_path": LARGECAP_PROMPT_PATH,
        "universe": LARGE_CAP_UNIVERSE,
        "min_cap": LARGECAP_MIN_CAP,
        "max_cap": None,
        "exception_max_cap": None,
        "allow_exception_toggle": False,
        "exception_label": "",
        "allowed_exchanges": "us_canada",
        "exchange_description": "U.S. and Canadian exchanges only",
        "min_bottleneck": 6.8,
        "min_management": 6.0,
        "min_traits": 3,
        "base_score_floor": 6.9,
        "default_min_score": 6.9,
        "high_probability_max_cap": None,
        "dark_horse_cap": 75_000_000_000,
        "upside_label": "2-3x probability",
        "thesis_label": "Why this can compound",
        "cap_description": "$20B+ reported market cap, with valuation asymmetry penalized as size rises",
        "csv_name": "largecap_stock_dashboard_scores.csv",
        "required_entry_upside": 0.25,
        "fallback_entry_discount": 0.10,
        "fallback_trim_upside": 0.20,
        "fallback_exit_upside": 0.40,
        "risk_stop_pct": 0.15,
        "benchmark_symbol": "SPY",
    },
}

