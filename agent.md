# Agent Notes

Shared working notes for the stock screener dashboard. Use this file to track goals, decisions, and next implementation steps.

## Product Goal

Build a Streamlit dashboard that finds research candidates across micro-cap, mid-cap, and large-cap stocks using a repeatable rubric instead of hard-coded picks.

The dashboard should help surface companies with:

- Strong bottleneck or scarcity exposure.
- Durable financial survival odds.
- Credible management and governance.
- Reasonable valuation asymmetry.
- Market sentiment and trend confirmation.
- Clear entry, trim, exit, and reassessment levels.

## Current Screeners

- Micro / early-stage asymmetric: $500M-$2B, with optional $2B-$5B exceptions.
- Canada/US mid-cap bottlenecks: $5B-$20B.
- Canada/US large-cap bottlenecks: $20B+.

## Current Architecture

- `main.py`: app launcher.
- `stock_dashboard/app.py`: Streamlit app flow.
- `stock_dashboard/config.py`: screener settings, cap ranges, weights, and prompt paths.
- `stock_dashboard/universes.py`: fallback ticker universes.
- `stock_dashboard/market_data.py`: Yahoo Finance live universe, quotes, analyst targets, and price history.
- `stock_dashboard/scoring.py`: scoring rubric, rejection logic, trend scoring, and entry/exit framework.
- `stock_dashboard/ui.py`: Streamlit rendering and styling.
- `stock_dashboard/utils.py`: shared helpers.

## Screening Principles

- Prefer live universe screening over curated hard-coded stock lists.
- Show how many stocks were found, loaded, scored, rejected, and qualified.
- Avoid names with unresolved promotion, poor customer-quality evidence, governance issues, or broken credibility signals.
- Do not reject a stock just because it is volatile; reject it when the quality/risk evidence fails the rubric.
- Treat analyst targets and technical levels as research inputs, not buy/sell instructions.

## Active Checklist

- [x] Add micro, mid-cap, and large-cap screeners.
- [x] Add live Yahoo Finance universe screening.
- [x] Add management/governance scoring.
- [x] Add market sentiment/trend confirmation.
- [x] Add price, analyst target, entry, trim, exit, and stop/reassessment fields.
- [x] Refactor the app into a manageable package structure.
- [x] Tighten live-universe theme inference so generic communication-equipment companies are not mislabeled as AI/data-center networking.
- [ ] Improve the UI color balance and polish after the refactor.
- [ ] Add clearer rejected-stock diagnostics for promotion/customer-quality concerns.
- [ ] Add source links for filings, news, analyst data, and insider ownership where available.
- [ ] Add tests for sorting, cap filters, and scoring thresholds.
- [ ] Consider persisting latest screen results to a CSV or local cache folder.

## Next Ideas

- Add a "quality veto" score separate from conviction so promotional names can fail visibly.
- Add trend-following filters such as relative strength percentile, 52-week high distance, and volume breakout.
- Add a watchlist mode for strong companies that fail only because entry price is unattractive.
- Add a notes column or local research journal per ticker.
- Add a data freshness indicator for each ticker.

## Run

```powershell
python -m pip install -r requirements.txt
python -m streamlit run main.py
```
