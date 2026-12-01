# fm-portfolio-app

Inverse-volatility ETF portfolio for US endowments, compared with an equal-weight (1/N) and a 60/40 benchmark. Group assignment for 2270 Financial Modeling (Nova SBE).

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
8. Performance measures: mean return, CAGR, volatility, Sharpe ratio, alpha and beta vs 60/40, information ratio, max drawdown, growth of $1
9. Risk, robustness and implementation: drawdowns, crisis periods (GFC, COVID, 2022), correlation heatmap and rolling stock–bond correlation, cost scenarios (0–50 bps), volatility windows (63/126/252 days)

## Main results (net of costs, December 2005 – October 2026)

| | Inverse vol | 1/N | 60/40 |
|---|---|---|---|
| CAGR | 6.31% | 7.93% | 7.99% |
| Ann. volatility | 7.71% | 11.38% | 9.59% |
| Sharpe ratio | 0.62 | 0.58 | 0.67 |
| Max drawdown | −19.14% | −35.71% | −32.34% |
| Final value of $1 | 3.60 | 4.93 | 4.99 |

The figures may change slightly when the notebook is re-run, because Yahoo Finance revises its historical data.

## Files

| File | Purpose |
|---|---|
| `Data_Backtest.ipynb` | Main notebook: data, backtest and all analysis |
| `app.py` | Streamlit app (placeholder, not built yet) |
| `requirements.txt` | Python packages for the app |
