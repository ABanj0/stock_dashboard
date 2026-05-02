from __future__ import annotations

from typing import Any

import pandas as pd
import plotly.express as px
import streamlit as st

from .config import SCREENER_CONFIGS, YAHOO_US_CANADA_EXCHANGES
from .market_data import fetch_live_universe_symbols, fetch_market_data, screener_cap_bounds
from .scoring import apply_hard_exclusions, build_dataset
from .ui import (
    configure_page,
    render_app_header,
    render_label_strip,
    render_metric_grid,
    render_pick,
    render_prompt_tab,
    render_ranked_table,
    top_labels,
)
from .utils import default_exclusion_text, default_ticker_text, merge_tickers, parse_tickers, read_prompt

def main() -> None:
    configure_page()

    with st.sidebar:
        st.header("Screen")
        screener_key = st.selectbox(
            "Screener",
            options=list(SCREENER_CONFIGS.keys()),
            format_func=lambda key: SCREENER_CONFIGS[key]["label"],
        )
        config = SCREENER_CONFIGS[screener_key]
        include_exceptions = False
        if config["allow_exception_toggle"]:
            include_exceptions = st.toggle(config["exception_label"], value=True)
        st.caption(f"{config['cap_description']} | {config['exchange_description']}")
        universe_source = st.radio(
            "Universe source",
            ["Live Yahoo screen", "Editable ticker list"],
            horizontal=False,
            help="Live mode pulls exchange/market-cap matches from Yahoo Finance instead of relying on the curated ticker list.",
            key=f"universe_source_{screener_key}",
        )
        min_score = st.slider(
            "Minimum conviction",
            min_value=5.0,
            max_value=9.5,
            value=float(config["default_min_score"]),
            step=0.1,
            key=f"min_score_{screener_key}",
        )
        max_live_symbols = 100
        additional_tickers_raw = ""
        tickers_raw = ""
        if universe_source == "Live Yahoo screen":
            max_live_symbols = st.slider(
                "Max stocks to score",
                min_value=25,
                max_value=500,
                value=100,
                step=25,
                help="Higher values screen more stocks but take longer because financials are fetched ticker by ticker.",
                key=f"max_live_symbols_{screener_key}",
            )
            additional_tickers_raw = st.text_area(
                "Additional tickers",
                value="",
                height=90,
                help="Optional tickers to add on top of the live exchange universe.",
                key=f"additional_tickers_{screener_key}",
            )
        else:
            tickers_raw = st.text_area(
                "Universe",
                value=default_ticker_text(config["universe"]),
                height=260,
                key=f"universe_{screener_key}",
            )
        exclusions_raw = st.text_area(
            "Hard exclusions",
            value=default_exclusion_text(),
            height=78,
            help="Optional tickers that should be rejected even if they score well.",
            key=f"exclusions_{screener_key}",
        )
        if st.button("Refresh market data", use_container_width=True):
            fetch_market_data.clear()
            st.rerun()

    prompt_text = read_prompt(config["prompt_path"])

    live_universe_info: dict[str, Any] = {
        "source_total": 0,
        "raw_returned": 0,
        "screenable_loaded": 0,
        "is_limited": False,
    }
    if universe_source == "Live Yahoo screen":
        min_cap, max_cap = screener_cap_bounds(config, include_exceptions)
        with st.spinner("Loading live exchange universe..."):
            live_universe_info = fetch_live_universe_symbols(
                min_cap,
                max_cap,
                YAHOO_US_CANADA_EXCHANGES,
                max_live_symbols,
            )
        tickers = merge_tickers(live_universe_info["tickers"], parse_tickers(additional_tickers_raw))
    else:
        tickers = parse_tickers(tickers_raw)
        live_universe_info = {
            "source_total": len(tickers),
            "raw_returned": len(tickers),
            "screenable_loaded": len(tickers),
            "is_limited": False,
        }

    render_app_header(config, len(tickers), min_score)
    if not tickers:
        st.warning("Add at least one ticker to the universe.")
        return

    if universe_source == "Live Yahoo screen":
        st.caption(
            f"Live universe matched {int(live_universe_info['source_total']):,} exchange/cap candidates; "
            f"loaded {int(live_universe_info['screenable_loaded']):,} screenable symbols for scoring "
            f"(limit {max_live_symbols:,}) using {live_universe_info.get('selection_method', 'live selection')}."
        )

    with st.spinner("Fetching market data and scoring the universe..."):
        df = build_dataset(tickers, config, include_exceptions)
        df = apply_hard_exclusions(df, parse_tickers(exclusions_raw))

    df["qualifies"] = df["qualifies"] & (df["conviction_score"] > min_score)
    df.loc[~df["qualifies"] & (df["conviction_score"] <= min_score), "rejection_reason"] = df.loc[
        ~df["qualifies"] & (df["conviction_score"] <= min_score), "rejection_reason"
    ].apply(lambda value: value if "conviction score" in value else f"{value}; below selected score threshold")

    ranked = df.sort_values(["qualifies", "conviction_score"], ascending=[False, False]).reset_index(drop=True)
    qualified = ranked[ranked["qualifies"]].copy()
    rejected = ranked[~ranked["qualifies"]].copy()

    screen_stats = {
        "source_total": int(live_universe_info.get("source_total") or len(tickers)),
        "loaded_count": len(tickers),
        "screened_count": len(ranked),
        "market_cap_pass": int(ranked["market_cap_ok"].fillna(False).sum()) if "market_cap_ok" in ranked else 0,
        "exchange_pass": int(ranked["allowed_exchange"].fillna(False).sum()) if "allowed_exchange" in ranked else 0,
        "hard_excluded": int(ranked["hard_excluded"].fillna(False).sum()) if "hard_excluded" in ranked else 0,
    }
    render_metric_grid(qualified, ranked, screen_stats)

    labels = top_labels(qualified, config)
    render_label_strip(labels)

    chart_df = ranked.dropna(subset=["market_cap", "conviction_score"]).copy()
    if not chart_df.empty:
        fig = px.scatter(
            chart_df,
            x="market_cap",
            y="conviction_score",
            color="status",
            size="valuation_asymmetry",
            hover_name="ticker",
            hover_data={
                "company": True,
                "theme": True,
                "market_cap": ":,.0f",
                "balance_sheet_survivability": ":.1f",
                "management_quality": ":.1f",
                "insider_ownership": ":.1%",
                "rejection_reason": True,
                "valuation_asymmetry": False,
            },
            color_discrete_map={"Qualifies": "#167c80", "Rejected": "#b45f42"},
        )
        fig.update_xaxes(type="log", title="Market cap")
        fig.update_yaxes(title="Conviction score", range=[4.5, 10])
        fig.update_traces(marker=dict(line=dict(width=0.8, color="rgba(23, 32, 42, 0.32)"), opacity=0.86))
        fig.update_layout(
            height=380,
            margin=dict(l=10, r=10, t=16, b=10),
            legend_title_text="",
            paper_bgcolor="rgba(0,0,0,0)",
            plot_bgcolor="rgba(255,255,255,0.68)",
            font=dict(color="#17202a"),
        )
        st.plotly_chart(fig, use_container_width=True)

    tab_picks, tab_rejected, tab_all, tab_prompt, tab_rubric = st.tabs(
        ["Ranked picks", "Rejected", "All candidates", "Research prompt", "Rubric"]
    )

    with tab_picks:
        if qualified.empty:
            st.info("No candidates cleared the active rubric and score threshold.")
        else:
            render_ranked_table(qualified, config)
            for rank, (_, row) in enumerate(qualified.iterrows(), start=1):
                render_pick(row, rank, config)

    with tab_rejected:
        if rejected.empty:
            st.info("No rejected candidates in the current universe.")
        else:
            rejected_table = rejected.copy()
            rejected_table["market_cap_b"] = pd.to_numeric(rejected_table["market_cap"], errors="coerce") / 1_000_000_000
            st.dataframe(
                rejected_table[
                    [
                        "ticker",
                        "company",
                        "market_cap_b",
                        "currency",
                        "price",
                        "analyst_target_mean",
                        "target_upside_pct",
                        "entry_price",
                        "market_confirmation",
                        "trend_label",
                        "return_3m_pct",
                        "conviction_score",
                        "management_quality",
                        "failure_bucket",
                        "rejection_reason",
                    ]
                ].head(max(5, len(rejected_table))),
                hide_index=True,
                use_container_width=True,
                height=390,
                column_config={
                    "ticker": "Ticker",
                    "company": "Company",
                    "market_cap_b": st.column_config.NumberColumn("Market cap (B)", format="%.2f"),
                    "currency": "Currency",
                    "price": st.column_config.NumberColumn("Price", format="%.2f"),
                    "analyst_target_mean": st.column_config.NumberColumn("Mean target", format="%.2f"),
                    "target_upside_pct": st.column_config.NumberColumn("Target upside", format="%.1f%%"),
                    "entry_price": st.column_config.NumberColumn("Entry <=", format="%.2f"),
                    "market_confirmation": st.column_config.ProgressColumn("Trend", min_value=0, max_value=10, format="%.1f"),
                    "trend_label": "Trend label",
                    "return_3m_pct": st.column_config.NumberColumn("3M", format="%.1f%%"),
                    "conviction_score": st.column_config.ProgressColumn("Score", min_value=0, max_value=10, format="%.2f"),
                    "management_quality": st.column_config.ProgressColumn("Management", min_value=0, max_value=10, format="%.1f"),
                    "failure_bucket": "Failed due to",
                    "rejection_reason": "Reason",
                },
            )

    with tab_all:
        render_ranked_table(ranked, config)
        csv = ranked.to_csv(index=False).encode("utf-8")
        st.download_button("Export CSV", data=csv, file_name=config["csv_name"], mime="text/csv")

    with tab_prompt:
        render_prompt_tab(ranked, prompt_text, config)

    with tab_rubric:
        st.text_area(config["prompt_path"].name, prompt_text, height=520, disabled=True)

