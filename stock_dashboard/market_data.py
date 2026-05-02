from __future__ import annotations

import math
from typing import Any

import pandas as pd
import streamlit as st
import yfinance as yf

from .utils import safe_float

def screener_cap_bounds(config: dict[str, Any], include_exceptions: bool) -> tuple[int, int | None]:
    min_cap = int(config["min_cap"])
    max_cap = config.get("max_cap")
    if include_exceptions and config.get("exception_max_cap") is not None:
        max_cap = config["exception_max_cap"]
    return min_cap, int(max_cap) if max_cap is not None else None


def is_screenable_quote(quote: dict[str, Any]) -> bool:
    symbol = str(quote.get("symbol") or "").upper()
    name = str(quote.get("shortName") or quote.get("longName") or "").upper()
    quote_type = str(quote.get("quoteType") or "").upper()
    if not symbol or quote_type != "EQUITY":
        return False

    excluded_name_terms = (
        " CDR",
        "CAD HEDGED",
        " ETF",
        " FUND",
        " WARRANT",
        " RIGHTS",
        " PREFERRED",
        " PREFERENCE",
        " DEPOSITARY",
        " DEBENTURE",
        " NOTES",
        " NOTE ",
    )
    if any(term in name for term in excluded_name_terms):
        return False

    excluded_symbol_terms = ("-P", "-W", "-R", "-U", ".UN", "-UN")
    return not any(term in symbol for term in excluded_symbol_terms)


def cap_bucket_ranges(min_cap: int, max_cap: int | None, max_symbols: int) -> list[tuple[int, int | None]]:
    if max_cap is None:
        large_cap_edges = [
            (min_cap, 50_000_000_000),
            (50_000_000_001, 100_000_000_000),
            (100_000_000_001, 250_000_000_000),
            (250_000_000_001, 500_000_000_000),
            (500_000_000_001, 1_000_000_000_000),
            (1_000_000_000_001, None),
        ]
        return [(low, high) for low, high in large_cap_edges if high is None or high >= min_cap]

    bucket_count = 5 if max_symbols >= 75 else 4
    span = max_cap - min_cap
    if span <= 0:
        return [(min_cap, max_cap)]

    buckets: list[tuple[int, int | None]] = []
    for index in range(bucket_count):
        low = int(min_cap + (span * index / bucket_count))
        high = int(min_cap + (span * (index + 1) / bucket_count))
        if index > 0:
            low += 1
        if index == bucket_count - 1:
            high = max_cap
        buckets.append((low, high))
    return buckets


def build_cap_query(min_cap: int, max_cap: int | None, exchange_codes: tuple[str, ...]) -> yf.EquityQuery:
    query_parts = [yf.EquityQuery("is-in", ["exchange", *exchange_codes])]
    if max_cap is None:
        query_parts.append(yf.EquityQuery("gte", ["intradaymarketcap", min_cap]))
    else:
        query_parts.append(yf.EquityQuery("btwn", ["intradaymarketcap", min_cap, max_cap]))
    return yf.EquityQuery("and", query_parts)


def fetch_query_symbols(query: yf.EquityQuery, max_symbols: int) -> dict[str, Any]:
    page_size = min(250, max(25, max_symbols * 4))
    max_raw = max(100, max_symbols * 8)
    offset = 0
    total: int | None = None
    raw_returned = 0
    tickers: list[str] = []

    while len(tickers) < max_symbols and raw_returned < max_raw:
        size = min(page_size, max_raw - raw_returned)
        if size <= 0:
            break
        response = yf.screen(
            query,
            offset=offset,
            size=size,
            count=size,
            sortField="eodvolume",
            sortAsc=False,
        )
        total = response.get("total", total)
        quotes = response.get("quotes", []) or []
        if not quotes:
            break

        raw_returned += len(quotes)
        offset += len(quotes)
        for quote in quotes:
            symbol = str(quote.get("symbol") or "").upper()
            if is_screenable_quote(quote) and symbol not in tickers:
                tickers.append(symbol)
                if len(tickers) >= max_symbols:
                    break

        if total is not None and offset >= total:
            break

    return {
        "tickers": tickers,
        "source_total": total if total is not None else raw_returned,
        "raw_returned": raw_returned,
    }


@st.cache_data(ttl=3600, show_spinner=False)
def fetch_live_universe_symbols(
    min_cap: int,
    max_cap: int | None,
    exchange_codes: tuple[str, ...],
    max_symbols: int,
) -> dict[str, Any]:
    buckets = cap_bucket_ranges(min_cap, max_cap, max_symbols)
    quota = max(1, math.ceil(max_symbols / max(1, len(buckets))))
    source_total = 0
    raw_returned = 0
    tickers: list[str] = []
    bucket_summaries: list[dict[str, Any]] = []

    for low, high in buckets:
        query = build_cap_query(low, high, exchange_codes)
        bucket_result = fetch_query_symbols(query, quota)
        source_total += int(bucket_result["source_total"] or 0)
        raw_returned += int(bucket_result["raw_returned"] or 0)
        for symbol in bucket_result["tickers"]:
            if symbol not in tickers:
                tickers.append(symbol)
                if len(tickers) >= max_symbols:
                    break
        bucket_summaries.append(
            {
                "min_cap": low,
                "max_cap": high,
                "source_total": bucket_result["source_total"],
                "loaded": len(bucket_result["tickers"]),
            }
        )
        if len(tickers) >= max_symbols:
            break

    if len(tickers) < max_symbols:
        broad_result = fetch_query_symbols(build_cap_query(min_cap, max_cap, exchange_codes), max_symbols - len(tickers))
        raw_returned += int(broad_result["raw_returned"] or 0)
        for symbol in broad_result["tickers"]:
            if symbol not in tickers:
                tickers.append(symbol)
                if len(tickers) >= max_symbols:
                    break

    return {
        "tickers": tickers,
        "source_total": source_total,
        "raw_returned": raw_returned,
        "screenable_loaded": len(tickers),
        "is_limited": source_total > len(tickers),
        "bucket_summaries": bucket_summaries,
        "selection_method": "balanced market-cap buckets, sorted by liquidity within each bucket",
    }


@st.cache_data(ttl=900, show_spinner=False)
def fetch_market_data(ticker: str) -> dict[str, Any]:
    symbol = ticker.strip().upper()
    result: dict[str, Any] = {
        "ticker": symbol,
        "fetch_error": "",
        "source_url": f"https://finance.yahoo.com/quote/{symbol}",
        "sec_url": f"https://www.sec.gov/edgar/search/#/q={symbol}",
        "currency": "USD",
        "price": None,
        "analyst_target_mean": None,
        "analyst_target_median": None,
        "analyst_target_high": None,
        "analyst_target_low": None,
        "analyst_count": None,
        "analyst_rating_mean": None,
        "analyst_rating": "",
        "market_cap": None,
        "cash": None,
        "debt": None,
        "free_cash_flow": None,
        "institutional_ownership": None,
        "insider_ownership": None,
        "short_percent_float": None,
        "business_summary": "",
    }
    try:
        yf_ticker = yf.Ticker(symbol)
        info = yf_ticker.get_info() or {}
        fast_info = {}
        try:
            fast_info = dict(yf_ticker.fast_info or {})
        except Exception:
            fast_info = {}

        result.update(
            {
                "company": info.get("shortName") or info.get("longName") or symbol,
                "exchange": info.get("fullExchangeName") or info.get("exchange") or "",
                "exchange_code": info.get("exchange") or "",
                "currency": info.get("financialCurrency") or info.get("currency") or "USD",
                "market_cap": safe_float(info.get("marketCap")) or safe_float(fast_info.get("market_cap")),
                "price": safe_float(info.get("currentPrice")) or safe_float(info.get("regularMarketPrice")) or safe_float(fast_info.get("last_price")),
                "analyst_target_mean": safe_float(info.get("targetMeanPrice")),
                "analyst_target_median": safe_float(info.get("targetMedianPrice")),
                "analyst_target_high": safe_float(info.get("targetHighPrice")),
                "analyst_target_low": safe_float(info.get("targetLowPrice")),
                "analyst_count": safe_float(info.get("numberOfAnalystOpinions")),
                "analyst_rating_mean": safe_float(info.get("recommendationMean")),
                "analyst_rating": info.get("recommendationKey") or "",
                "cash": safe_float(info.get("totalCash")),
                "debt": safe_float(info.get("totalDebt")),
                "free_cash_flow": safe_float(info.get("freeCashflow")),
                "operating_cash_flow": safe_float(info.get("operatingCashflow")),
                "revenue_growth": safe_float(info.get("revenueGrowth")),
                "gross_margin": safe_float(info.get("grossMargins")),
                "shares_outstanding": safe_float(info.get("sharesOutstanding")),
                "float_shares": safe_float(info.get("floatShares")),
                "institutional_ownership": safe_float(info.get("heldPercentInstitutions")),
                "insider_ownership": safe_float(info.get("heldPercentInsiders")),
                "short_percent_float": safe_float(info.get("shortPercentOfFloat")),
                "enterprise_value": safe_float(info.get("enterpriseValue")),
                "sector": info.get("sector") or "",
                "industry": info.get("industry") or "",
                "business_summary": info.get("longBusinessSummary") or "",
            }
        )
    except Exception as exc:
        result["fetch_error"] = str(exc)
    return result


@st.cache_data(ttl=3600, show_spinner=False)
def fetch_price_history(symbol: str) -> pd.DataFrame:
    try:
        history = yf.Ticker(symbol).history(period="1y", auto_adjust=True)
    except Exception:
        return pd.DataFrame()
    if history is None or history.empty:
        return pd.DataFrame()
    return history.reset_index()
