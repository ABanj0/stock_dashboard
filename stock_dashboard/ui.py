from __future__ import annotations

from typing import Any

import pandas as pd
import streamlit as st

from .utils import escape_html, format_money, format_percent, format_price, safe_float

def render_score_chips(row: pd.Series) -> None:
    cols = st.columns(8)
    score_keys = [
        ("Bottleneck", "bottleneck_strength"),
        ("Catalyst", "catalyst_visibility"),
        ("Valuation", "valuation_asymmetry"),
        ("Balance", "balance_sheet_survivability"),
        ("Management", "management_quality"),
        ("Trend", "market_confirmation"),
        ("Defense", "competitive_defensibility"),
        ("Narrative", "narrative_gap"),
    ]
    for col, (label, key) in zip(cols, score_keys):
        col.metric(label, f"{row[key]:.1f}")


def render_app_header(config: dict[str, Any], tickers_count: int, min_score: float) -> None:
    hero_html = (
        '<section class="app-hero">'
        '<div class="app-hero-copy">'
        '<div class="eyebrow">Equity Screener</div>'
        f'<h1>{escape_html(config["title"])}</h1>'
        f'<p>{escape_html(config["cap_description"])} | {escape_html(config["exchange_description"])}</p>'
        '</div>'
        '<div class="hero-badges">'
        f'<span>{tickers_count} tickers</span>'
        f'<span>Min score {min_score:.1f}</span>'
        f'<span>Bottleneck {config["min_bottleneck"]:.1f}+</span>'
        f'<span>Management {config["min_management"]:.1f}+</span>'
        '</div>'
        '</section>'
    )
    st.markdown(hero_html, unsafe_allow_html=True)


def render_metric_grid(qualified: pd.DataFrame, ranked: pd.DataFrame, screen_stats: dict[str, Any]) -> None:
    best_score = qualified["conviction_score"].max() if not qualified.empty else ranked["conviction_score"].max()
    median_cap = qualified["market_cap"].median() if not qualified.empty else ranked["market_cap"].median()
    pass_rate = (len(qualified) / len(ranked)) if len(ranked) else 0

    values = [
        ("Source Matches", f"{int(screen_stats.get('source_total', len(ranked))):,}", "before score"),
        ("Scored", f"{int(screen_stats.get('screened_count', len(ranked))):,}", "fetched"),
        ("Cap Pass", f"{int(screen_stats.get('market_cap_pass', 0)):,}", "band"),
        ("Qualifying", f"{len(qualified)}", "picks"),
        ("Best Score", f"{best_score:.2f}" if pd.notna(best_score) else "n/a", "conviction"),
        ("Median Cap", format_money(median_cap), "current"),
        ("Pass Rate", f"{pass_rate * 100:.0f}%", "rubric"),
    ]
    cards = "".join(
        '<div class="metric-card">'
        f'<span>{escape_html(label)}</span>'
        f'<strong>{escape_html(value)}</strong>'
        f'<small>{escape_html(detail)}</small>'
        '</div>'
        for label, value, detail in values
    )
    st.markdown(f'<div class="metric-grid">{cards}</div>', unsafe_allow_html=True)


def render_label_strip(labels: dict[str, str]) -> None:
    if not labels:
        return
    chips = "".join(
        '<div class="signal-chip">'
        f'<span>{escape_html(label)}</span>'
        f'<strong>{escape_html(value)}</strong>'
        '</div>'
        for label, value in labels.items()
    )
    st.markdown(f'<div class="signal-strip">{chips}</div>', unsafe_allow_html=True)


def render_pick(row: pd.Series, rank: int, config: dict[str, Any]) -> None:
    currency = row.get("currency") or "USD"
    with st.expander(f"#{rank}  {row['ticker']} / {row.get('company') or row.get('company_hint')}  -  {row['conviction_score']:.2f}", expanded=rank <= 3):
        top = st.columns(6)
        top[0].metric("Conviction", f"{row['conviction_score']:.2f}")
        top[1].metric("Price", format_price(row.get("price"), currency))
        top[2].metric("Market cap", format_money(row.get("market_cap"), currency))
        top[3].metric("Mean target", format_price(row.get("analyst_target_mean"), currency))
        top[4].metric("Entry <=", format_price(row.get("entry_price"), currency))
        top[5].metric("Exit/reassess", format_price(row.get("exit_price"), currency))

        st.markdown(f"**Exchange:** {row.get('exchange') or row.get('exchange_hint') or 'n/a'}")
        st.markdown(f"**Disruptive field:** {row.get('theme', 'n/a')}")
        st.markdown(f"**{config['thesis_label']}:** {row.get('thesis', 'n/a')}")
        st.markdown(f"**Key bottleneck:** {row.get('bottleneck', 'n/a')}")
        st.markdown(f"**Near-term catalysts:** {row.get('catalysts', 'n/a')}")

        financial = (
            f"Cash: {format_money(row.get('cash'), currency)} | "
            f"Debt: {format_money(row.get('debt'), currency)} | "
            f"FCF: {format_money(row.get('free_cash_flow'), currency)} | "
            f"Runway: {row.get('runway_assessment', 'n/a')}"
        )
        st.markdown(f"**Financial survival snapshot:** {financial}")
        analyst = (
            f"Mean target: {format_price(row.get('analyst_target_mean'), currency)} | "
            f"Median: {format_price(row.get('analyst_target_median'), currency)} | "
            f"High/low: {format_price(row.get('analyst_target_high'), currency)} / {format_price(row.get('analyst_target_low'), currency)} | "
            f"Analysts: {int(row.get('analyst_count')) if safe_float(row.get('analyst_count')) is not None else 'n/a'} | "
            f"Rating: {row.get('analyst_rating') or 'n/a'}"
        )
        st.markdown(f"**Analyst snapshot:** {analyst}")
        trend = (
            f"{row.get('trend_label', 'n/a')} | "
            f"Score: {row.get('market_confirmation', 0):.1f} | "
            f"{row.get('trend_summary', 'trend data unavailable')}"
        )
        st.markdown(f"**Market confirmation:** {trend}")
        levels = (
            f"Entry <= {format_price(row.get('entry_price'), currency)} | "
            f"Trim >= {format_price(row.get('trim_price'), currency)} | "
            f"Exit/reassess >= {format_price(row.get('exit_price'), currency)} | "
            f"Risk break <= {format_price(row.get('risk_stop_price'), currency)} | "
            f"{row.get('entry_status', 'n/a')} ({row.get('level_basis', 'heuristic')})"
        )
        st.markdown(f"**Entry / exit framework:** {levels}")
        management = (
            f"Insider ownership: {format_percent(row.get('insider_ownership'))} | "
            f"Score: {row.get('management_quality', 0):.1f} | "
            f"{row.get('management_assessment', 'verify proxy and insider filings')}"
        )
        if row.get("management_notes"):
            management = f"{management} | Notes: {row.get('management_notes')}"
        st.markdown(f"**Management / governance snapshot:** {management}")
        st.markdown(f"**Primary risk:** {row.get('primary_risk', 'n/a')}")
        st.markdown(
            f"**Sources:** [Yahoo Finance]({row.get('source_url')}) | "
            f"[SEC search]({row.get('sec_url')})"
        )
        render_score_chips(row)


def top_labels(qualified: pd.DataFrame, config: dict[str, Any]) -> dict[str, str]:
    if qualified.empty:
        return {}

    ranked = qualified.sort_values("conviction_score", ascending=False).reset_index(drop=True)
    labels: dict[str, str] = {
        "Top 3": ", ".join(ranked.head(3)["ticker"].tolist()),
    }

    rr = ranked.copy()
    rr["risk_reward_score"] = (
        rr["conviction_score"]
        + (rr["balance_sheet_survivability"] * 0.20)
        + (rr["management_quality"] * 0.15)
    )
    labels["Best risk/reward"] = rr.sort_values("risk_reward_score", ascending=False).iloc[0]["ticker"]

    high_risk = ranked.copy()
    high_risk["risk_intensity"] = (
        (10 - high_risk["balance_sheet_survivability"])
        + (10 - high_risk["management_quality"])
        + high_risk["valuation_asymmetry"]
    )
    labels["Highest-upside/highest-risk"] = high_risk.sort_values("risk_intensity", ascending=False).iloc[0]["ticker"]

    missing_cap_fill = config["dark_horse_cap"] * 10
    dark_pool = ranked[ranked["market_cap"].fillna(missing_cap_fill) <= config["dark_horse_cap"]]
    labels["Dark horse"] = (dark_pool.iloc[0] if not dark_pool.empty else ranked.iloc[-1])["ticker"]

    picks = ranked[ranked["picks_and_shovels"].fillna(False).astype(bool)]
    labels["Best picks-and-shovels"] = (picks.iloc[0] if not picks.empty else ranked.iloc[0])["ticker"]
    return labels


def render_ranked_table(df: pd.DataFrame, config: dict[str, Any]) -> None:
    table = df.copy()
    table["market_cap_b"] = pd.to_numeric(table["market_cap"], errors="coerce") / 1_000_000_000
    table["institutional"] = table["institutional_ownership"].apply(format_percent)
    table["insider"] = table["insider_ownership"].apply(format_percent)
    table["short_float"] = table["short_percent_float"].apply(format_percent)
    display_cols = [
        "ticker",
        "company",
        "exchange",
        "theme",
        "market_cap_b",
        "currency",
        "price",
        "analyst_target_mean",
        "target_upside_pct",
        "analyst_count",
        "analyst_rating",
        "entry_price",
        "trim_price",
        "exit_price",
        "market_confirmation",
        "trend_label",
        "return_3m_pct",
        "relative_3m_pct",
        "conviction_score",
        "upside_probability",
        "balance_sheet_survivability",
        "management_quality",
        "dilution_risk",
        "insider",
        "institutional",
        "short_float",
    ]
    st.dataframe(
        table[display_cols],
        hide_index=True,
        use_container_width=True,
        height=430,
        column_config={
            "ticker": "Ticker",
            "company": "Company",
            "exchange": "Exchange",
            "theme": "Theme",
            "market_cap_b": st.column_config.NumberColumn("Market cap (B)", format="%.2f"),
            "currency": "Currency",
            "price": st.column_config.NumberColumn("Price", format="%.2f"),
            "analyst_target_mean": st.column_config.NumberColumn("Mean target", format="%.2f"),
            "target_upside_pct": st.column_config.NumberColumn("Target upside", format="%.1f%%"),
            "analyst_count": st.column_config.NumberColumn("Analysts", format="%d"),
            "analyst_rating": "Rating",
            "entry_price": st.column_config.NumberColumn("Entry <=", format="%.2f"),
            "trim_price": st.column_config.NumberColumn("Trim >=", format="%.2f"),
            "exit_price": st.column_config.NumberColumn("Exit >=", format="%.2f"),
            "market_confirmation": st.column_config.ProgressColumn("Trend", min_value=0, max_value=10, format="%.1f"),
            "trend_label": "Trend label",
            "return_3m_pct": st.column_config.NumberColumn("3M", format="%.1f%%"),
            "relative_3m_pct": st.column_config.NumberColumn("Rel 3M", format="%.1f%%"),
            "conviction_score": st.column_config.ProgressColumn("Score", min_value=0, max_value=10, format="%.2f"),
            "upside_probability": config["upside_label"],
            "balance_sheet_survivability": st.column_config.ProgressColumn("Balance", min_value=0, max_value=10, format="%.1f"),
            "management_quality": st.column_config.ProgressColumn("Management", min_value=0, max_value=10, format="%.1f"),
            "dilution_risk": "Dilution risk",
            "insider": "Insider",
            "institutional": "Institutional",
            "short_float": "Short float",
        },
    )


def render_prompt_tab(df: pd.DataFrame, prompt_text: str, config: dict[str, Any]) -> None:
    payload_cols = [
        "ticker",
        "company",
        "exchange",
        "market_cap",
        "currency",
        "price",
        "analyst_target_mean",
        "target_upside_pct",
        "analyst_count",
        "analyst_rating",
        "entry_price",
        "trim_price",
        "exit_price",
        "risk_stop_price",
        "level_basis",
        "market_confirmation",
        "trend_label",
        "trend_summary",
        "return_1m_pct",
        "return_3m_pct",
        "return_6m_pct",
        "relative_3m_pct",
        "relative_6m_pct",
        "price_vs_50d_pct",
        "price_vs_200d_pct",
        "volume_accumulation",
        "benchmark_symbol",
        "cash",
        "debt",
        "free_cash_flow",
        "insider_ownership",
        "theme",
        "bottleneck",
        "catalysts",
        "management_quality",
        "management_assessment",
        "conviction_score",
        "rejection_reason",
    ]
    available_cols = [col for col in payload_cols if col in df.columns]
    prompt = f"""{prompt_text}

Active dashboard screener:
- Screen: {config["label"]}
- Market cap: {config["cap_description"]}
- Exchanges: {config["exchange_description"]}
- Minimum bottleneck score: {config["min_bottleneck"]}
- Minimum management/governance score: {config["min_management"]}
- Minimum upside traits: {config["min_traits"]}

Dashboard candidate data:
{df[available_cols].to_csv(index=False)}

Use the rubric above. Verify every current market cap, financial figure, contract, filing, catalyst, insider transaction, dilution history, compensation structure, and governance claim from primary or reputable sources before treating any candidate as actionable.
"""
    st.text_area("Research prompt", prompt, height=420)


def configure_page() -> None:
    st.set_page_config(
        page_title="Asymmetric Stock Dashboard",
        page_icon="",
        layout="wide",
    )
    st.markdown(
        """
        <style>
        :root {
            --bg: #f6f7f8;
            --panel: #ffffff;
            --ink: #17202a;
            --muted: #667085;
            --line: #d9e0e7;
            --teal: #167c80;
            --blue: #3454d1;
            --amber: #a86405;
            --red: #a33d2f;
        }
        .stApp {
            background:
                linear-gradient(180deg, #f8fafb 0%, #eef3f4 48%, #f7f7f2 100%);
            color: var(--ink);
        }
        .block-container {
            padding-top: 1rem;
            padding-bottom: 2.5rem;
            max-width: 1500px;
        }
        section[data-testid="stSidebar"] {
            background:
                linear-gradient(180deg, #ffffff 0%, #f3f8f8 100%);
            border-right: 1px solid rgba(23, 32, 42, 0.10);
        }
        section[data-testid="stSidebar"] * {
            color: var(--ink);
        }
        section[data-testid="stSidebar"] .stCaption,
        section[data-testid="stSidebar"] small,
        section[data-testid="stSidebar"] p {
            color: #5f6c78;
        }
        section[data-testid="stSidebar"] div[data-baseweb="select"] > div,
        section[data-testid="stSidebar"] textarea,
        section[data-testid="stSidebar"] input {
            background: #ffffff;
            border-color: rgba(23, 32, 42, 0.18);
            color: var(--ink);
            border-radius: 8px;
        }
        section[data-testid="stSidebar"] button {
            border-radius: 8px;
            border: 1px solid rgba(22, 124, 128, 0.35);
            background: #167c80;
            color: #ffffff;
        }
        .app-hero {
            display: flex;
            align-items: flex-end;
            justify-content: space-between;
            gap: 1.5rem;
            padding: 1.25rem 1.35rem;
            border: 1px solid rgba(23, 32, 42, 0.10);
            border-radius: 8px;
            background:
                linear-gradient(135deg, rgba(255, 255, 255, 0.98), rgba(241, 248, 247, 0.96));
            box-shadow: 0 12px 34px rgba(16, 24, 40, 0.07);
            margin-bottom: 1rem;
        }
        .app-hero-copy h1 {
            margin: 0.1rem 0 0.35rem 0;
            font-size: 2rem;
            line-height: 1.1;
            letter-spacing: 0;
            color: var(--ink);
        }
        .app-hero-copy p {
            margin: 0;
            color: var(--muted);
            font-size: 0.95rem;
        }
        .eyebrow {
            color: var(--teal);
            font-size: 0.78rem;
            font-weight: 700;
            text-transform: uppercase;
            letter-spacing: 0;
        }
        .hero-badges {
            display: flex;
            flex-wrap: wrap;
            justify-content: flex-end;
            gap: 0.45rem;
            max-width: 520px;
        }
        .hero-badges span,
        .signal-chip,
        .status-pill {
            border: 1px solid rgba(22, 124, 128, 0.18);
            background: rgba(22, 124, 128, 0.08);
            border-radius: 999px;
            padding: 0.38rem 0.62rem;
            color: #0f5e62;
            font-size: 0.82rem;
            font-weight: 650;
            white-space: nowrap;
        }
        .metric-grid {
            display: grid;
            grid-template-columns: repeat(7, minmax(0, 1fr));
            gap: 0.7rem;
            margin: 0.75rem 0 0.8rem;
        }
        .metric-card {
            background: rgba(255, 255, 255, 0.90);
            border: 1px solid rgba(23, 32, 42, 0.10);
            border-radius: 8px;
            padding: 0.78rem 0.86rem;
            box-shadow: 0 10px 24px rgba(16, 24, 40, 0.05);
            min-height: 5.3rem;
        }
        .metric-card span,
        .signal-chip span {
            display: block;
            color: var(--muted);
            font-size: 0.76rem;
            font-weight: 700;
            text-transform: uppercase;
            letter-spacing: 0;
        }
        .metric-card strong {
            display: block;
            color: var(--ink);
            font-size: 1.42rem;
            line-height: 1.15;
            margin-top: 0.32rem;
        }
        .metric-card small {
            color: var(--muted);
            font-size: 0.78rem;
        }
        .signal-strip {
            display: grid;
            grid-template-columns: repeat(5, minmax(0, 1fr));
            gap: 0.55rem;
            margin: 0.25rem 0 1rem;
        }
        .signal-chip {
            border-radius: 8px;
            padding: 0.7rem 0.78rem;
            background: rgba(255, 255, 255, 0.82);
            border-color: rgba(23, 32, 42, 0.10);
            color: var(--ink);
        }
        .signal-chip strong {
            display: block;
            margin-top: 0.25rem;
            color: #0f5e62;
            font-size: 1rem;
            overflow: hidden;
            text-overflow: ellipsis;
            white-space: nowrap;
        }
        div[data-testid="stMetric"] {
            border: 1px solid rgba(23, 32, 42, 0.10);
            border-radius: 8px;
            padding: 0.65rem 0.85rem;
            background: rgba(255, 255, 255, 0.84);
            box-shadow: 0 8px 18px rgba(16, 24, 40, 0.04);
        }
        div[data-testid="stMetricValue"] {
            font-size: 1.25rem;
            color: var(--ink);
        }
        div[data-testid="stDataFrame"] {
            border: 1px solid rgba(23, 32, 42, 0.10);
            border-radius: 8px;
            overflow: hidden;
            box-shadow: 0 12px 30px rgba(16, 24, 40, 0.06);
        }
        div[data-testid="stExpander"] {
            border: 1px solid rgba(23, 32, 42, 0.10);
            border-radius: 8px;
            background: rgba(255, 255, 255, 0.86);
            box-shadow: 0 8px 22px rgba(16, 24, 40, 0.045);
        }
        .stTabs [data-baseweb="tab-list"] {gap: 0.25rem;}
        .stTabs [data-baseweb="tab"] {
            height: 2.4rem;
            border-radius: 8px 8px 0 0;
            padding: 0 0.9rem;
        }
        .stTabs [aria-selected="true"] {
            color: #0f5e62;
            font-weight: 700;
        }
        .stPlotlyChart {
            border: 1px solid rgba(23, 32, 42, 0.10);
            border-radius: 8px;
            background: rgba(255, 255, 255, 0.86);
            padding: 0.45rem;
            box-shadow: 0 12px 30px rgba(16, 24, 40, 0.06);
        }
        @media (max-width: 1100px) {
            .app-hero {
                align-items: flex-start;
                flex-direction: column;
            }
            .hero-badges {
                justify-content: flex-start;
            }
            .metric-grid,
            .signal-strip {
                grid-template-columns: repeat(2, minmax(0, 1fr));
            }
        }
        @media (max-width: 640px) {
            .metric-grid,
            .signal-strip {
                grid-template-columns: 1fr;
            }
            .app-hero-copy h1 {
                font-size: 1.55rem;
            }
        }
        </style>
        """,
        unsafe_allow_html=True,
    )

