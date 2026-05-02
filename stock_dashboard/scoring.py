from __future__ import annotations

import re
from typing import Any

import pandas as pd

from .config import DEFAULT_EXCLUDED_TICKERS, WEIGHTS
from .market_data import fetch_market_data, fetch_price_history
from .utils import candidate_lookup, clamp, fallback_candidate, format_money, safe_float

def exchange_allowed(exchange: str, exchange_hint: str, allowed_scope: str) -> bool:
    text = f"{exchange} {exchange_hint}".lower()
    us_canada_terms = [
        "nasdaq",
        "nms",
        "ngm",
        "ncm",
        "nyse",
        "nyq",
        "ase",
        "amex",
        "american",
        "toronto",
        "tsx",
        "tsxv",
        "venture",
        "canadian securities",
        "cse",
        "neo",
        "tse",
    ]
    global_terms = [
        *us_canada_terms,
        "lse",
        "london",
        "stockholm",
        "asx",
    ]
    allowed_terms = us_canada_terms if allowed_scope == "us_canada" else global_terms
    return any(term in text for term in allowed_terms)


def score_market_cap(market_cap: float | None, config: dict[str, Any], include_exceptions: bool) -> float:
    if market_cap is None:
        return 4.0

    min_cap = float(config["min_cap"])
    max_cap_raw = config.get("max_cap")
    max_cap = float(max_cap_raw) if max_cap_raw is not None else None
    exception_max_cap = config.get("exception_max_cap")

    if max_cap is None:
        if market_cap < min_cap:
            if market_cap >= min_cap * 0.75:
                return 5.8
            return 4.0
        if market_cap <= 50_000_000_000:
            return 8.8
        if market_cap <= 100_000_000_000:
            return 8.0
        if market_cap <= 250_000_000_000:
            return 7.0
        if market_cap <= 500_000_000_000:
            return 6.0
        if market_cap <= 1_000_000_000_000:
            return 5.2
        return 4.3

    if min_cap <= market_cap <= max_cap:
        range_position = (market_cap - min_cap) / (max_cap - min_cap)
        return clamp(9.2 - (range_position * 1.8))

    if market_cap < min_cap:
        if market_cap >= min_cap * 0.5:
            return 5.5
        return 4.0

    if include_exceptions and exception_max_cap is not None and market_cap <= exception_max_cap:
        return 6.6

    if exception_max_cap is not None and market_cap <= exception_max_cap:
        return 5.6

    if market_cap <= max_cap * 1.25:
        return 5.0

    return 2.5


def score_balance_sheet(cash: float | None, debt: float | None, free_cash_flow: float | None) -> tuple[float, str, float | None]:
    if free_cash_flow is not None and free_cash_flow >= 0:
        score = 8.6
        runway_months = None
        assessment = "Positive FCF or self-funding profile"
    elif cash is not None and free_cash_flow is not None and free_cash_flow < 0:
        monthly_burn = abs(free_cash_flow) / 12
        runway_months = cash / monthly_burn if monthly_burn else None
        if runway_months is None:
            score = 5.0
            assessment = "Runway unclear"
        elif runway_months >= 24:
            score = 8.2
            assessment = f"Runway about {runway_months:.0f} months"
        elif runway_months >= 18:
            score = 7.2
            assessment = f"Runway about {runway_months:.0f} months"
        elif runway_months >= 12:
            score = 6.0
            assessment = f"Runway about {runway_months:.0f} months"
        elif runway_months >= 6:
            score = 4.3
            assessment = f"Runway about {runway_months:.0f} months"
        else:
            score = 2.8
            assessment = f"Runway about {runway_months:.0f} months"
    elif cash is not None and cash > 0:
        score = 5.8
        runway_months = None
        assessment = "Cash known; burn unavailable"
    else:
        score = 4.5
        runway_months = None
        assessment = "Cash runway unavailable"

    if cash is not None and debt is not None and debt > cash * 1.5 and debt > 50_000_000:
        score -= 1.1
        assessment = f"{assessment}; debt load is material"
    elif cash is not None and debt is not None and debt <= cash * 0.5:
        score += 0.4

    return clamp(score), assessment, runway_months


def score_narrative_gap(base: float, institutional: float | None, short_float: float | None) -> float:
    score = base
    if institutional is not None:
        if institutional < 0.20:
            score += 0.8
        elif institutional < 0.45:
            score += 0.4
        elif institutional > 0.75:
            score -= 0.5
    if short_float is not None:
        if short_float > 0.15:
            score += 0.7
        elif short_float > 0.08:
            score += 0.3
    return clamp(score)


def score_management_quality(
    base: float | None,
    insider_ownership: float | None,
    free_cash_flow: float | None,
    runway_months: float | None,
    primary_risk: str,
) -> tuple[float, str]:
    score = base if base is not None else 6.2
    notes: list[str] = []

    if insider_ownership is None:
        score -= 0.2
        notes.append("insider ownership unavailable")
    elif insider_ownership >= 0.15:
        score += 1.0
        notes.append("high insider ownership")
    elif insider_ownership >= 0.05:
        score += 0.6
        notes.append("meaningful insider ownership")
    elif insider_ownership >= 0.01:
        score += 0.2
        notes.append("some insider ownership")
    else:
        score -= 0.8
        notes.append("low insider ownership")

    risk_text = primary_risk.lower()
    if "dilution" in risk_text:
        score -= 0.4
        notes.append("dilution is a stated risk")
    if "related-party" in risk_text or "related party" in risk_text:
        score -= 1.0
        notes.append("related-party risk flagged")
    if "execution" in risk_text:
        score -= 0.2
        notes.append("execution risk flagged")

    if free_cash_flow is not None and free_cash_flow >= 0:
        score += 0.2
        notes.append("self-funding profile supports discipline")
    elif runway_months is not None and runway_months < 12:
        score -= 0.7
        notes.append("short runway pressures governance")

    if not notes:
        notes.append("preliminary score; verify proxy, Forms 3/4/5, dilution history, and milestone execution")

    return clamp(score), "; ".join(notes)


def upside_probability(
    score: float,
    balance_score: float,
    management_score: float,
    market_cap: float | None,
    config: dict[str, Any],
) -> str:
    high_probability_max_cap = config.get("high_probability_max_cap")
    if (
        score >= 8.4
        and balance_score >= 6.0
        and management_score >= 6.0
        and market_cap is not None
        and (high_probability_max_cap is None or market_cap <= high_probability_max_cap)
    ):
        return "High"
    if score >= 7.4:
        return "Medium"
    return "Low"


def dilution_risk(balance_score: float, runway_months: float | None, free_cash_flow: float | None) -> str:
    if free_cash_flow is not None and free_cash_flow >= 0:
        return "Low"
    if runway_months is None:
        return "Unknown"
    if runway_months >= 24:
        return "Low to moderate"
    if runway_months >= 12:
        return "Moderate"
    return "High"


def calculate_research_levels(row: dict[str, Any], config: dict[str, Any]) -> dict[str, Any]:
    price = safe_float(row.get("price"))
    target = safe_float(row.get("analyst_target_mean"))
    required_upside = float(config.get("required_entry_upside", 0.35))
    fallback_entry_discount = float(config.get("fallback_entry_discount", 0.12))
    fallback_trim_upside = float(config.get("fallback_trim_upside", 0.30))
    fallback_exit_upside = float(config.get("fallback_exit_upside", 0.60))
    risk_stop_pct = float(config.get("risk_stop_pct", 0.18))

    if price is None or price <= 0:
        return {
            "target_upside_pct": None,
            "entry_price": None,
            "trim_price": None,
            "exit_price": None,
            "risk_stop_price": None,
            "entry_status": "Price unavailable",
            "level_basis": "No live price available",
        }

    target_upside = None
    if target is not None and target > 0:
        target_upside = (target / price) - 1
        entry_price = target / (1 + required_upside)
        if target > price:
            trim_price = price + ((target - price) * 0.65)
            exit_price = target
        else:
            trim_price = target
            exit_price = target

        if target_upside >= required_upside:
            entry_status = "Inside target spread"
        elif target_upside > 0:
            entry_status = "Wait for better spread"
        else:
            entry_status = "At/above mean target"
        level_basis = f"Analyst mean target; requires {required_upside:.0%} upside at entry"
    else:
        entry_price = price * (1 - fallback_entry_discount)
        trim_price = price * (1 + fallback_trim_upside)
        exit_price = price * (1 + fallback_exit_upside)
        entry_status = "No analyst target"
        level_basis = "Heuristic levels because analyst target is unavailable"

    risk_stop_price = price * (1 - risk_stop_pct)

    return {
        "target_upside_pct": target_upside * 100 if target_upside is not None else None,
        "entry_price": entry_price,
        "trim_price": trim_price,
        "exit_price": exit_price,
        "risk_stop_price": risk_stop_price,
        "entry_status": entry_status,
        "level_basis": level_basis,
    }



def series_return(values: pd.Series, periods: int) -> float | None:
    clean = pd.to_numeric(values, errors="coerce").dropna()
    if len(clean) <= periods:
        return None
    start = safe_float(clean.iloc[-periods - 1])
    end = safe_float(clean.iloc[-1])
    if start is None or end is None or start <= 0:
        return None
    return (end / start) - 1


def latest_moving_average(values: pd.Series, window: int) -> float | None:
    clean = pd.to_numeric(values, errors="coerce").dropna()
    if len(clean) < window:
        return None
    return safe_float(clean.tail(window).mean())


def moving_average_slope(values: pd.Series, window: int, lookback: int) -> float | None:
    clean = pd.to_numeric(values, errors="coerce").dropna()
    if len(clean) < window + lookback:
        return None
    current = clean.tail(window).mean()
    previous = clean.iloc[-window - lookback : -lookback].mean()
    if previous <= 0:
        return None
    return safe_float((current / previous) - 1)


def accumulation_ratio(history: pd.DataFrame, lookback: int = 20) -> float | None:
    if history.empty or "Close" not in history or "Volume" not in history:
        return None
    sample = history.tail(lookback + 1).copy()
    if len(sample) < lookback:
        return None
    close = pd.to_numeric(sample["Close"], errors="coerce")
    volume = pd.to_numeric(sample["Volume"], errors="coerce").fillna(0)
    up_days = close.diff() > 0
    total_volume = volume.iloc[1:].sum()
    if total_volume <= 0:
        return None
    return safe_float(volume.iloc[1:][up_days.iloc[1:]].sum() / total_volume)


def score_market_confirmation(row: dict[str, Any], config: dict[str, Any]) -> dict[str, Any]:
    ticker = str(row.get("ticker") or "")
    benchmark = str(config.get("benchmark_symbol") or "SPY")
    history = fetch_price_history(ticker)
    benchmark_history = fetch_price_history(benchmark)

    if history.empty or "Close" not in history:
        return {
            "market_confirmation": 5.0,
            "trend_label": "Trend unavailable",
            "trend_summary": "Price history unavailable",
            "return_1m_pct": None,
            "return_3m_pct": None,
            "return_6m_pct": None,
            "relative_3m_pct": None,
            "relative_6m_pct": None,
            "price_vs_50d_pct": None,
            "price_vs_200d_pct": None,
            "ma50_slope_pct": None,
            "volume_accumulation": None,
            "benchmark_symbol": benchmark,
        }

    close = pd.to_numeric(history["Close"], errors="coerce").dropna()
    latest_price = safe_float(close.iloc[-1]) if not close.empty else safe_float(row.get("price"))
    return_1m = series_return(close, 21)
    return_3m = series_return(close, 63)
    return_6m = series_return(close, 126)
    benchmark_close = pd.to_numeric(benchmark_history.get("Close", pd.Series(dtype=float)), errors="coerce").dropna()
    benchmark_3m = series_return(benchmark_close, 63) if not benchmark_close.empty else None
    benchmark_6m = series_return(benchmark_close, 126) if not benchmark_close.empty else None
    relative_3m = return_3m - benchmark_3m if return_3m is not None and benchmark_3m is not None else None
    relative_6m = return_6m - benchmark_6m if return_6m is not None and benchmark_6m is not None else None

    ma50 = latest_moving_average(close, 50)
    ma200 = latest_moving_average(close, 200)
    ma50_slope = moving_average_slope(close, 50, 20)
    price_vs_50d = (latest_price / ma50) - 1 if latest_price is not None and ma50 else None
    price_vs_200d = (latest_price / ma200) - 1 if latest_price is not None and ma200 else None
    accumulation = accumulation_ratio(history)

    score = 5.0
    if return_6m is not None:
        if return_6m > 0.25:
            score += 1.2
        elif return_6m > 0:
            score += 0.6
        elif return_6m < -0.20:
            score -= 1.0
    if return_3m is not None:
        if return_3m > 0.15:
            score += 0.8
        elif return_3m > 0:
            score += 0.4
        elif return_3m < -0.10:
            score -= 0.7
    if relative_3m is not None:
        score += 0.8 if relative_3m > 0 else -0.4
    if relative_6m is not None:
        score += 0.8 if relative_6m > 0 else -0.4
    if price_vs_50d is not None:
        score += 0.5 if price_vs_50d > 0 else -0.5
        if price_vs_50d > 0.35:
            score -= 0.8
        elif price_vs_50d > 0.20:
            score -= 0.3
    if price_vs_200d is not None:
        score += 0.6 if price_vs_200d > 0 else -0.6
    if ma50 is not None and ma200 is not None:
        score += 0.4 if ma50 > ma200 else -0.4
    if ma50_slope is not None:
        score += 0.5 if ma50_slope > 0 else -0.4
    if accumulation is not None:
        if accumulation > 0.56:
            score += 0.4
        elif accumulation < 0.44:
            score -= 0.3

    score = clamp(score)
    if price_vs_50d is not None and price_vs_50d > 0.35 and score >= 6.5:
        trend_label = "Extended / wait"
    elif score >= 8.0:
        trend_label = "Confirmed uptrend"
    elif score >= 7.0:
        trend_label = "Accumulation"
    elif score >= 6.0:
        trend_label = "Early turn"
    elif score >= 4.5:
        trend_label = "Neutral/watch"
    elif score >= 3.5:
        trend_label = "Broken trend"
    else:
        trend_label = "Avoid trend"

    summary_parts = []
    if return_3m is not None:
        summary_parts.append(f"3M {return_3m * 100:.1f}%")
    if return_6m is not None:
        summary_parts.append(f"6M {return_6m * 100:.1f}%")
    if relative_3m is not None:
        summary_parts.append(f"3M rel {benchmark} {relative_3m * 100:.1f}%")
    if price_vs_50d is not None:
        summary_parts.append(f"vs 50D {price_vs_50d * 100:.1f}%")
    if price_vs_200d is not None:
        summary_parts.append(f"vs 200D {price_vs_200d * 100:.1f}%")

    return {
        "market_confirmation": score,
        "trend_label": trend_label,
        "trend_summary": "; ".join(summary_parts) if summary_parts else "Trend data limited",
        "return_1m_pct": return_1m * 100 if return_1m is not None else None,
        "return_3m_pct": return_3m * 100 if return_3m is not None else None,
        "return_6m_pct": return_6m * 100 if return_6m is not None else None,
        "relative_3m_pct": relative_3m * 100 if relative_3m is not None else None,
        "relative_6m_pct": relative_6m * 100 if relative_6m is not None else None,
        "price_vs_50d_pct": price_vs_50d * 100 if price_vs_50d is not None else None,
        "price_vs_200d_pct": price_vs_200d * 100 if price_vs_200d is not None else None,
        "ma50_slope_pct": ma50_slope * 100 if ma50_slope is not None else None,
        "volume_accumulation": accumulation,
        "benchmark_symbol": benchmark,
    }


def count_traits(traits: str) -> int:
    if not traits:
        return 0
    return len([item for item in re.split(r"[;,]", traits) if item.strip()])


def infer_dynamic_candidate(row: dict[str, Any], config: dict[str, Any]) -> dict[str, Any]:
    if not row.get("is_dynamic"):
        return row

    company = str(row.get("company") or row.get("company_hint") or row.get("ticker"))
    sector = str(row.get("sector") or "")
    industry = str(row.get("industry") or "")
    summary = str(row.get("business_summary") or "")
    text = f"{company} {sector} {industry} {summary}".lower()

    rules = [
        (
            r"drone|counter-uas|cuas|unmanned|autonomous systems|robotic|rail|railroad|private wireless|industrial wireless",
            "Autonomy, drones, and industrial communications",
            "Autonomous systems, private wireless, or industrial communications layer; verify contract quality, deployment scale, and customer concentration.",
            6.8,
            6.6,
            6.5,
        ),
        (
            r"semiconductor|chip|silicon|memory|foundry|integrated circuit|wafer|photonic|metrology|semiconductor equipment",
            "Advanced semiconductors / semiconductor infrastructure",
            "Semiconductor supply-chain or manufacturing layer; verify whether this is a true bottleneck versus a cyclical component supplier.",
            7.2,
            6.7,
            7.0,
        ),
        (
            r"optical|fiber|ethernet|switching|transceiver|infiniband|data center|datacenter|hyperscale|cloud networking",
            "AI/data-center networking and infrastructure",
            "Networking, optical, or hardware infrastructure layer; verify customer concentration and durable program ramps.",
            7.0,
            6.8,
            6.8,
        ),
        (
            r"aerospace|defense|security|drone|unmanned|satellite|space",
            "Defense, space, and autonomy infrastructure",
            "Government or defense technology layer; verify contract duration, backlog quality, and margin conversion.",
            7.1,
            6.8,
            6.9,
        ),
        (
            r"electrical|power|energy|utility|nuclear|grid|solar|battery|storage|renewable",
            "Power, grid, and energy-transition infrastructure",
            "Power or grid infrastructure layer; verify economics, regulation, and contract quality.",
            6.9,
            6.8,
            6.7,
        ),
        (
            r"software|data|analytics|cloud|cyber|security|observability|database|information technology",
            "Networked data or software infrastructure",
            "Software or data platform layer; verify switching costs and avoid generic application software.",
            6.6,
            6.6,
            6.8,
        ),
        (
            r"biotech|biotechnology|drug|pharma|therapeutic|genetic|medical device|diagnostic|life science",
            "Biotech, medtech, or life-science platform",
            "Healthcare technology or platform layer; verify clinical, regulatory, reimbursement, and financing risk.",
            6.6,
            6.5,
            6.6,
        ),
        (
            r"payment|fintech|financial data|capital markets|transaction|exchange",
            "Fintech infrastructure and payment rails",
            "Financial infrastructure layer; verify credit exposure, regulation, and network effects.",
            6.5,
            6.6,
            6.6,
        ),
    ]

    for pattern, theme, bottleneck, bottleneck_score, catalyst_score, defense_score in rules:
        if re.search(pattern, text):
            row["theme"] = theme
            row["bottleneck"] = bottleneck
            row["thesis"] = (
                f"{company} matched the live-universe infrastructure heuristic through its sector/industry metadata. "
                "Treat this as a first-pass screen and verify the true bottleneck, customer quality, and governance from primary sources."
            )
            row["catalysts"] = "Verify upcoming earnings, customer ramps, product cycles, contracts, regulatory milestones, or margin inflection."
            row["ten_x_traits"] = "Live screen match; infrastructure/platform exposure; valuation asymmetry check; catalyst verification required"
            row["bottleneck_strength"] = max(safe_float(row.get("bottleneck_strength")) or 0, bottleneck_score)
            row["catalyst_visibility"] = max(safe_float(row.get("catalyst_visibility")) or 0, catalyst_score)
            row["competitive_defensibility"] = max(safe_float(row.get("competitive_defensibility")) or 0, defense_score)
            row["management_quality"] = max(safe_float(row.get("management_quality")) or 0, 6.0)
            row["narrative_gap"] = max(safe_float(row.get("narrative_gap")) or 0, 6.2)
            row["picks_and_shovels"] = True
            return row

    row["primary_risk"] = "No disruptive infrastructure match found from sector/industry metadata."
    return row


def score_candidate(row: dict[str, Any], config: dict[str, Any], include_exceptions: bool) -> dict[str, Any]:
    market_cap = row.get("market_cap")
    balance_score, runway_assessment, runway_months = score_balance_sheet(
        row.get("cash"),
        row.get("debt"),
        row.get("free_cash_flow"),
    )
    valuation_score = score_market_cap(market_cap, config, include_exceptions)
    narrative_score = score_narrative_gap(
        safe_float(row.get("narrative_gap")) or 5.5,
        row.get("institutional_ownership"),
        row.get("short_percent_float"),
    )
    management_score, management_assessment = score_management_quality(
        safe_float(row.get("management_quality")),
        row.get("insider_ownership"),
        row.get("free_cash_flow"),
        runway_months,
        str(row.get("primary_risk", "")),
    )

    scores = {
        "bottleneck_strength": clamp(safe_float(row.get("bottleneck_strength")) or 5.5),
        "catalyst_visibility": clamp(safe_float(row.get("catalyst_visibility")) or 5.5),
        "valuation_asymmetry": valuation_score,
        "balance_sheet_survivability": balance_score,
        "management_quality": management_score,
        "competitive_defensibility": clamp(safe_float(row.get("competitive_defensibility")) or 5.5),
        "narrative_gap": narrative_score,
        "market_confirmation": clamp(safe_float(row.get("market_confirmation")) or 5.0),
    }
    conviction = sum(scores[key] * weight for key, weight in WEIGHTS.items())
    trait_count = count_traits(str(row.get("ten_x_traits", "")))
    allowed_exchange = exchange_allowed(
        str(row.get("exchange", "")),
        str(row.get("exchange_hint", "")),
        str(config["allowed_exchanges"]),
    )

    min_cap = float(config["min_cap"])
    max_cap_raw = config.get("max_cap")
    max_cap = float(max_cap_raw) if max_cap_raw is not None else None
    exception_max_cap = config.get("exception_max_cap")
    too_small = market_cap is not None and market_cap < min_cap
    over_primary = market_cap is not None and max_cap is not None and market_cap > max_cap
    over_exception = market_cap is not None and exception_max_cap is not None and market_cap > exception_max_cap
    in_primary = market_cap is not None and market_cap >= min_cap and (max_cap is None or market_cap <= max_cap)
    in_exception = (
        market_cap is not None
        and max_cap is not None
        and exception_max_cap is not None
        and max_cap < market_cap <= exception_max_cap
    )
    market_cap_ok = in_primary or (
        include_exceptions
        and in_exception
        and scores["bottleneck_strength"] >= config["min_bottleneck"] + 1.0
    )

    qualifies = (
        row.get("fetch_error", "") == ""
        and allowed_exchange
        and market_cap_ok
        and scores["bottleneck_strength"] >= config["min_bottleneck"]
        and scores["management_quality"] >= config["min_management"]
        and trait_count >= config["min_traits"]
        and conviction > config["base_score_floor"]
    )

    reasons: list[str] = []
    failure_bucket = "score"
    if row.get("fetch_error"):
        reasons.append("data unavailable")
        failure_bucket = "data"
    if not allowed_exchange:
        reasons.append("exchange not in allowed list")
        failure_bucket = "exchange"
    if market_cap is None:
        reasons.append("market cap unavailable")
        failure_bucket = "market cap"
    elif too_small:
        reasons.append(f"below {format_money(min_cap)} market-cap floor")
        failure_bucket = "market cap"
    elif over_exception:
        reasons.append(f"above {format_money(exception_max_cap)} hard cap")
        failure_bucket = "market cap"
    elif over_primary and (exception_max_cap is None or not include_exceptions):
        reasons.append(f"above {format_money(max_cap)} cap")
        failure_bucket = "market cap"
    elif in_exception and scores["bottleneck_strength"] < config["min_bottleneck"] + 1.0:
        reasons.append("exception range lacks unusually strong bottleneck leverage")
        failure_bucket = "valuation"
    if scores["bottleneck_strength"] < config["min_bottleneck"]:
        reasons.append("weak bottleneck fit")
        failure_bucket = "lack of bottleneck"
    if trait_count < config["min_traits"]:
        reasons.append(f"fewer than {config['min_traits']} required upside traits")
        failure_bucket = "hype risk"
    if balance_score < 5.0:
        reasons.append("weak financial survival")
        failure_bucket = "dilution risk"
    if scores["management_quality"] < config["min_management"]:
        reasons.append(f"management/governance score below {config['min_management']:.1f}")
        failure_bucket = "poor management/governance"
    if conviction <= config["base_score_floor"]:
        reasons.append(f"conviction score at or below {config['base_score_floor']:.1f}")
        failure_bucket = "weak catalyst" if scores["catalyst_visibility"] < 7.0 else failure_bucket

    return {
        **scores,
        "conviction_score": round(conviction, 2),
        "upside_probability": upside_probability(conviction, balance_score, management_score, market_cap, config),
        "dilution_risk": dilution_risk(balance_score, runway_months, row.get("free_cash_flow")),
        "management_assessment": management_assessment,
        "runway_assessment": runway_assessment,
        "runway_months": runway_months,
        "trait_count": trait_count,
        "allowed_exchange": allowed_exchange,
        "market_cap_ok": market_cap_ok,
        "hard_excluded": False,
        "qualifies": qualifies,
        "rejection_reason": "; ".join(dict.fromkeys(reasons)) if reasons else "passes rubric",
        "failure_bucket": failure_bucket if not qualifies else "",
        "status": "Qualifies" if qualifies else "Rejected",
    }


def build_dataset(tickers: list[str], config: dict[str, Any], include_exceptions: bool) -> pd.DataFrame:
    lookup = candidate_lookup(config["universe"])
    rows = []
    for ticker in tickers:
        candidate = dict(lookup.get(ticker, fallback_candidate(ticker)))
        live_data = fetch_market_data(ticker)
        row = {**candidate, **live_data}
        row = infer_dynamic_candidate(row, config)
        row.update(score_market_confirmation(row, config))
        row.update(score_candidate(row, config, include_exceptions))
        row.update(calculate_research_levels(row, config))
        rows.append(row)
    return pd.DataFrame(rows)


def apply_hard_exclusions(df: pd.DataFrame, excluded_tickers: list[str]) -> pd.DataFrame:
    if df.empty or not excluded_tickers:
        return df

    result = df.copy()
    ticker_series = result["ticker"].astype(str).str.upper()
    for ticker in excluded_tickers:
        clean_ticker = ticker.upper()
        mask = ticker_series == clean_ticker
        if not mask.any():
            continue

        reason = DEFAULT_EXCLUDED_TICKERS.get(clean_ticker, "user-defined hard exclusion")
        result.loc[mask, "qualifies"] = False
        result.loc[mask, "status"] = "Rejected"
        result.loc[mask, "failure_bucket"] = "promotion/customer-quality veto"
        result.loc[mask, "hard_excluded"] = True
        result.loc[mask, "rejection_reason"] = f"hard exclusion: {reason}"

    return result
