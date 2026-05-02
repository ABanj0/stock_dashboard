# Asymmetric Stock Dashboard

Streamlit dashboard for screening public equities against the rubrics in `stock_prompt.txt`, `midcap_prompt.txt`, and `largecap_prompt.txt`.

## Run

```powershell
python -m pip install -r requirements.txt
python -m streamlit run main.py
```

## Project Layout

- `main.py` launches the Streamlit app.
- `stock_dashboard/config.py` keeps screener settings, cap ranges, weights, and prompt paths.
- `stock_dashboard/universes.py` keeps the editable fallback ticker universes.
- `stock_dashboard/market_data.py` handles Yahoo Finance universe, quote, analyst, and price-history data.
- `stock_dashboard/scoring.py` contains the stock-picking rubric and rejection logic.
- `stock_dashboard/ui.py` contains the Streamlit rendering and styling.
- `stock_prompt.txt`, `midcap_prompt.txt`, and `largecap_prompt.txt` are the research rubrics shown in the dashboard.

The dashboard fetches current market data with `yfinance`, applies the market-cap, exchange, bottleneck, financial survival, and management/governance filters from the active prompt, ranks qualifying candidates, and lists rejected candidates with failure reasons.

It also shows current price, analyst target data when available, implied target upside, heuristic entry/trim/exit/reassess levels, and a market-confirmation score based on trend, relative strength, moving averages, and volume accumulation.

The sidebar also includes optional hard exclusions for names with unresolved promotion, customer-quality, or governance red flags.

For non-hard-coded screening, use `Live Yahoo screen` as the universe source. It pulls exchange and market-cap matches from Yahoo Finance, then shows how many source matches were found and how many symbols were actually fetched and scored.

Available screeners:
- Micro / early-stage asymmetric: $500M-$2B, with optional $2B-$5B exceptions.
- Canada/US mid-cap bottlenecks: $5B-$20B on U.S. or Canadian exchanges.
- Canada/US large-cap bottlenecks: $20B+ on U.S. or Canadian exchanges.

Outputs are research leads only. Verify market cap, price targets, analyst coverage, trend signals, filings, cash, debt, dilution, insider ownership, executive compensation, governance red flags, and catalyst claims from primary sources before making any investment decision.
