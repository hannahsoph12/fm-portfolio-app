# fm-portfolio-app

Inverse-volatility ETF portfolio for US endowments, compared with an equal-weight (1/N) and a 60/40 benchmark. Group assignment for 2270 Financial Modeling (Nova SBE).

## The app

**Live app:** https://fm-portfolio-app-cm.streamlit.app

**Source code:** https://github.com/hannahsoph12/fm-portfolio-app

The Streamlit app lets you change the main assumptions and immediately see the effect on performance and on the comparison with the 1/N and 60/40 benchmarks.

**How to use it.** The app opens on a **home page** with three key figures of the strategy and buttons to the views. Two large buttons lead to **Overview** and **Endowment portfolio**; smaller ones to **Crises**, **Methodology** and the **Portfolio builder**. Each view has a "← Home" button and a row of buttons to jump to the other views. A view can also be opened directly with a link, e.g. `…streamlit.app/?view=crises` (views: `overview`, `endowment`, `builder`, `crises`, `methodology`).

- **Assumptions (sidebar, in every view):** volatility window (21–504 trading days), transaction cost (0–50 bps), rebalancing frequency (monthly, quarterly, annual) and sample period. "Reset to defaults" restores the prospectus settings. The settings are kept when you switch views. The sidebar is open at the start in every view; close and open it with Streamlit's arrows (« in the sidebar, » at the top left).
- **Overview:** key figures with the difference to 60/40, growth of $1, full performance table (CAGR, volatility, Sharpe ratio, Sortino ratio, Calmar ratio, alpha, beta, information ratio, max drawdown) and a short plain-English summary.
- **Endowment portfolio:** yearly payouts for a chosen fund size, spending rate and inflation rate; payout cuts; real value after payouts; whether the strategy met the required return.
- **Portfolio builder:** choose the ETFs and an optional maximum weight per ETF (in the sidebar of this view; all views use the result); current inverse-volatility weights, each ETF's volatility and share of risk, weights over time, CSV download.
- **Crises:** drawdowns and returns in three crises: GFC (Oct 2007 - Mar 2009), COVID crash (Feb - Mar 2020) and Rate shock (Jan - Dec 2022), plus the full-sample drawdown with a vol-matched 60/40, and a panel of recent headlines (see below).
- **Methodology:** data, formulas, assumptions and limitations.

**Downloads** (at the bottom of each view, next to the disclaimer). Overview: the performance table as CSV or Excel (the Excel file has a second sheet with the current assumptions) and a one-page PDF summary report. Endowment portfolio: the payout tables as CSV or Excel. Portfolio builder: the weights over time as CSV. The files contain the numbers shown in the app for the current settings.

**Light mode.** The app always opens in light mode, also when the computer is set to dark (`base = "light"` in `.streamlit/config.toml`).

**Headlines panel (Crises view).** Recent headlines that could affect the five ETFs, from Yahoo Finance (via `yfinance`) and, if Yahoo returns too few, Google News. They are **live context only and not part of the backtest or the strategy.** The headlines are fetched at most once an hour. If live news cannot be loaded, the app shows the last successful fetch, and otherwise the saved file `data/fallback_headlines.json` (labelled "Saved headlines as of …"). Refresh the saved file before each push:

```bash
python scripts/update_fallback_headlines.py
```

With the default settings the app reproduces the notebook exactly. All calculations are in `core.py`, which copies the notebook's formulas, and `test_consistency.py` checks that the results match (CAGR, volatility and max drawdown of all three portfolios within 0.05 percentage points).

### Run the app locally

```bash
python3 -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
pip install pytest               # only needed for the tests
pytest                           # optional: test_consistency.py (needs internet), test_news.py, test_export.py
streamlit run app.py             # opens http://localhost:8501
```

## Run the notebook

[![Open in Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/github/hannahsoph12/fm-portfolio-app/blob/main/Data_Backtest.ipynb)

Open `Data_Backtest.ipynb` in Google Colab and choose **Runtime → Run all**. No local files are needed: prices come from Yahoo Finance (`yfinance`) and the risk-free rate from FRED.

To run it locally instead:

```bash
pip install yfinance pandas numpy matplotlib requests jupyter
jupyter nbconvert --execute --to notebook --inplace Data_Backtest.ipynb
```

## Strategy

- **Assets:** SPY (US stocks), EFA (international stocks), AGG (US bonds), GLD (gold), VNQ (US real estate).
- **Weights:** at each month-end, every ETF gets a weight proportional to 1 / volatility, using the last 252 daily returns. The weights are held for the next month, so there is no look-ahead bias.
- **Benchmarks:** 1/N (20% in each ETF) and 60/40 (60% SPY, 40% AGG), rebalanced monthly on the same dates.
- **Costs:** 10 bps per dollar traded, including the first purchase.

## Data and assumptions

| | |
|---|---|
| Prices | Daily adjusted close (total return) from Yahoo Finance, December 2004 – October 2026 |
| Risk-free rate | 3-month T-bill (FRED series DTB3), converted to a monthly rate and lagged one month; the discount-basis rate is used as an annual yield (about 0.04 pp per year lower on average) |
| Frequency | Monthly returns; annualized with ×12 (means) and ×√12 (volatilities) |
| Sample | December 2005 – October 2026 (the first weights need 252 daily returns) |
| Alpha / beta | OLS on 60/40 excess returns; alpha annualized, beta not annualized |

## Notebook contents (`Data_Backtest.ipynb`)

1. Parameters
2. Data (ETF prices, T-bill rate)
3. Returns
4. Inverse-volatility weights, with a look-ahead check
5. Backtest, checked against a simple dollar-based loop
6. Monthly return table `bt` (saved as `backtest_monthly_returns.csv`)
7. Portfolio characteristics: correlations, volatilities, weights, turnover
8. Performance measures: mean return, CAGR, volatility, Sharpe ratio, Sortino ratio (target = risk-free rate), Calmar ratio (CAGR / |max drawdown|), alpha and beta vs 60/40, information ratio, max drawdown, growth of $1
9. Risk, robustness and implementation: drawdowns with a vol-matched 60/40 check, crisis periods (GFC, COVID crash, Rate shock 2022), correlation heatmap and rolling stock–bond correlation, cost scenarios (0–50 bps), volatility windows (63/126/252 days)
10. What it means for the endowment: payout simulation, calendar-year returns, risk contribution check, additional figures quoted in the prospectus (standard error of the Sharpe ratio, weighted expense ratio, final value in real terms)

## Main results (net of costs, December 2005 – October 2026)

| | Inverse vol | 1/N | 60/40 |
|---|---|---|---|
| CAGR | 6.31% | 7.93% | 7.99% |
| Ann. volatility | 7.71% | 11.38% | 9.59% |
| Sharpe ratio | 0.62 | 0.58 | 0.67 |
| Sortino ratio | 0.92 | 0.86 | 1.01 |
| Calmar ratio | 0.33 | 0.22 | 0.25 |
| Max drawdown | −19.14% | −35.71% | −32.34% |
| Final value of $1 | 3.60 | 4.93 | 4.99 |

**Vol-matched 60/40 check.** The strategy is less volatile than 60/40, so part of its smaller drawdown could simply come from taking less risk. To test this, we scale 60/40 down to the strategy's volatility and hold the rest in T-bills (k = strategy volatility / 60/40 volatility = 0.80):

| | Inverse vol | 60/40 | Vol-matched 60/40 |
|---|---|---|---|
| Max drawdown | −19.14% | −32.34% | −26.46% |
| CAGR | 6.31% | 7.99% | 6.81% |
| Ann. volatility | 7.71% | 9.59% | 7.72% |
| Calmar ratio | 0.33 | 0.25 | 0.26 |

At the same volatility, 60/40 still fell further than the strategy, so lower risk explains only part of the smaller drawdown. This is a diagnostic check, not a tradable strategy: k uses the volatility of the full sample, which was not known in advance (look-ahead).

The figures may change slightly when the notebook is re-run, because Yahoo Finance revises its historical data.

## Files

| File | Purpose |
|---|---|
| `Data_Backtest.ipynb` | Main notebook: data, backtest and all analysis |
| `app.py` | Streamlit app (user interface and charts) |
| `core.py` | Calculations used by the app, copied from the notebook |
| `export.py` | Excel and PDF files for the download buttons |
| `news.py` | Headlines for the Crises view (live context only, not part of the backtest) |
| `data/fallback_headlines.json` | Saved headlines, used when live news cannot be loaded |
| `scripts/update_fallback_headlines.py` | Refreshes the saved headlines (run before each push) |
| `test_consistency.py` | Checks that `core.py` reproduces the notebook's results |
| `test_news.py`, `test_export.py` | Tests for the headlines and the downloads (no internet needed) |
| `requirements.txt` | Python packages for the app (pinned versions) |
| `.streamlit/config.toml` | App settings (light mode, primary colour, font) |

## AI use

Built with AI coding assistance (Claude Code); calculations verified against the notebook via `test_consistency.py`.
