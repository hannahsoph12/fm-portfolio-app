"""
Calculation logic of the app.

The formulas are copied from Data_Backtest.ipynb (same formulas, same order of
operations), so that with the default settings the app reproduces the notebook.
app.py only handles the user interface; test_consistency.py checks the numbers.
"""
import io

import numpy as np
import pandas as pd
import requests
import yfinance as yf

# ---------- Parameters (section 1 of the notebook) ----------
TICKERS = ['SPY', 'EFA', 'AGG', 'GLD', 'VNQ']
START = '2004-12-01'
END = '2026-10-31'          # exclusive in yf.download: last price is 30 October 2026

VOL_WINDOW = 252
TC = 0.001                  # 10 bps per dollar traded

W_6040 = pd.Series({'SPY': 0.6, 'EFA': 0.0, 'AGG': 0.4, 'GLD': 0.0, 'VNQ': 0.0})
PORTFOLIOS = ['Inverse vol', '1/N', '60/40']
BENCH = '60/40'


# ---------- Data (section 2) ----------
def load_prices(tickers=TICKERS, start=START, end=END):
    # daily total-return prices (auto_adjust=True includes dividends and splits)
    tickers = list(tickers)
    data = yf.download(tickers, start=start, end=end,
                       interval='1d', auto_adjust=True, progress=False)
    prices = data['Close'][tickers]
    prices.index = pd.to_datetime(prices.index).tz_localize(None)
    prices = prices.ffill().dropna()        # a missing day uses the last available price
    if prices.empty:
        raise RuntimeError('No price data returned by Yahoo Finance.')
    return prices


def load_rf(start=START, end=END):
    # 3-month T-bill (DTB3) from FRED -> monthly rate, lagged one month
    url = ('https://fred.stlouisfed.org/graph/fredgraph.csv?id=DTB3'
           f'&cosd={start}&coed={end}')
    response = requests.get(url, timeout=30)
    response.raise_for_status()
    tbill = pd.read_csv(io.StringIO(response.text), index_col=0, parse_dates=True,
                        na_values='.').iloc[:, 0]
    tbill = tbill.ffill()

    tbill_month_end = tbill.resample('ME').last()
    rf_monthly = (1 + tbill_month_end / 100)**(1/12) - 1
    rf_monthly = rf_monthly.shift(1)        # each month earns the rate known at its start
    rf_monthly.name = 'rf'
    return rf_monthly


# ---------- Returns (section 3) ----------
def daily_returns(prices):
    daily_rets = prices / prices.shift(1) - 1
    return daily_rets.iloc[1:]


def monthly_returns(prices):
    prices_month_end = prices.resample('ME').last()
    return prices_month_end / prices_month_end.shift(1) - 1


# ---------- Inverse-volatility weights (section 4) ----------
def month_end_vol(daily_rets, window=VOL_WINDOW, tickers=TICKERS):
    # annualized volatility from the last `window` daily returns, at each month-end
    vol_daily = daily_rets[list(tickers)].rolling(window=window).std() * np.sqrt(252)
    return vol_daily.resample('ME').last()


def cap_weights(w, max_weight):
    # caps every weight at max_weight and gives the excess to the other assets,
    # in proportion to their weights (long-only, still sums to 1)
    w = w.copy()
    cap = max(max_weight, 1 / len(w))      # a cap below 1/N is impossible
    for _ in range(len(w)):
        over = w > cap + 1e-12
        if not over.any():
            break
        excess = (w[over] - cap).sum()
        w[over] = cap
        free = w < cap - 1e-12               # assets that can still take more weight
        w[free] = w[free] + excess * w[free] / w[free].sum()
    return w


def inv_vol_weights(daily_rets, window=VOL_WINDOW, max_weight=None, tickers=TICKERS):
    # w_i = (1/sigma_i) / sum_j (1/sigma_j) at each month-end, held during the next month
    vol_month_end = month_end_vol(daily_rets, window, tickers)
    inv_vol = 1 / vol_month_end
    weights = inv_vol.div(inv_vol.sum(axis=1), axis=0)
    weights = weights.dropna()
    if max_weight is not None and max_weight < 1:
        weights = weights.apply(cap_weights, axis=1, max_weight=max_weight)
    return weights


# ---------- Rebalancing frequency (app option; monthly = notebook) ----------
REBAL_MONTHS = {'monthly': range(1, 13), 'quarterly': (3, 6, 9, 12), 'annually': (12,)}


def apply_rebalancing(target_weights, asset_rets, rebal_freq='monthly'):
    # On rebalancing months we trade to the target weights. On the other months we
    # keep the drifted weights, so there is no trade and no cost.
    # The first date is always a trade (first purchase from cash).
    if rebal_freq == 'monthly':
        return target_weights
    w = target_weights.copy()
    for k in range(1, len(w)):
        date = w.index[k]
        if date.month not in REBAL_MONTHS[rebal_freq]:
            prev = w.iloc[k - 1]
            r = asset_rets.loc[date]
            gross = (prev * r).sum()
            w.iloc[k] = prev * (1 + r) / (1 + gross)     # same drift formula as in backtest()
    return w


# ---------- Backtest (section 5, identical to the notebook) ----------
def backtest(target_weights, asset_rets, tc=TC):
    w_target = target_weights
    w_held = w_target.shift(1)
    gross = (w_held * asset_rets).sum(axis=1, min_count=1)

    w_drift = (w_held * (1 + asset_rets)).div(1 + gross, axis=0)
    turnover = (w_target - w_drift).abs().sum(axis=1)
    turnover.iloc[0] = w_target.iloc[0].abs().sum()

    net = gross - tc * turnover.shift(1)
    out = pd.DataFrame({'gross': gross, 'net': net, 'turnover': turnover})
    return out.iloc[1:]


def run_strategy(prices, rf_monthly=None, window=VOL_WINDOW, tc=TC, rebal_freq='monthly',
                 tickers=TICKERS, max_weight=None, first_month=None, last_month=None):
    """Runs the strategy and both benchmarks on the same dates with the same costs.

    first_month / last_month: first and last month of returns (e.g. '2005-12'), or None
    for the full sample. The first investment is at the end of the month before.
    """
    tickers = [t for t in TICKERS if t in tickers]
    daily_rets = daily_returns(prices)
    monthly_rets = monthly_returns(prices)

    weights_iv = inv_vol_weights(daily_rets, window, max_weight, tickers)
    dates = weights_iv.index
    periods = dates.to_period('M')
    keep = np.ones(len(dates), dtype=bool)
    if first_month is not None:
        keep &= periods >= pd.Period(first_month, 'M') - 1
    if last_month is not None:
        keep &= periods <= pd.Period(last_month, 'M')
    rebal_dates = dates[keep]
    if len(rebal_dates) < 13:
        raise ValueError('The sample is too short: at least 12 months of returns are needed.')

    asset_rets = monthly_rets.loc[rebal_dates, TICKERS]

    # all weight tables use the five ETFs as columns (0 for ETFs that are not held)
    w_iv = weights_iv.loc[rebal_dates].reindex(columns=TICKERS, fill_value=0.0)
    w_eq = pd.Series(0.0, index=TICKERS)
    w_eq[tickers] = 1 / len(tickers)
    w_ew = pd.DataFrame([w_eq[TICKERS]] * len(rebal_dates), index=rebal_dates)
    w_6040 = pd.DataFrame([W_6040[TICKERS]] * len(rebal_dates), index=rebal_dates)

    held, results = {}, {}
    for name, w in [('Inverse vol', w_iv), ('1/N', w_ew), ('60/40', w_6040)]:
        held[name] = apply_rebalancing(w, asset_rets, rebal_freq)
        results[name] = backtest(held[name], asset_rets, tc)

    rets = pd.DataFrame({name: results[name]['net'] for name in PORTFOLIOS})
    if rf_monthly is None:
        rf = pd.Series(0.0, index=rets.index, name='rf')
    else:
        rf = rf_monthly.reindex(rets.index).ffill().fillna(0.0)

    return {
        'rets': rets,                      # monthly net returns of the three portfolios
        'rf': rf,
        'results': results,                # gross, net and turnover per portfolio
        'held_weights': held,              # weights held after each month-end trade
        'first_rebal': rebal_dates[0],     # first investment date
        'tickers': tickers,
    }


# ---------- Performance measures (section 8) ----------
def wealth(r, start_label=None):
    # value of $1: starts at 1 and grows by (1 + r) every month
    if start_label is None:
        start_label = r.index[0] - pd.offsets.MonthEnd(1)
    w = (1 + r).cumprod()
    return pd.concat([pd.Series(1.0, index=[start_label]), w])


def ann_mean(r):
    # average monthly return x 12
    return r.mean() * 12


def cagr(r):
    # compound annual growth rate
    years = len(r) / 12
    return (1 + r).prod() ** (1 / years) - 1


def ann_vol(r):
    # standard deviation of monthly returns x sqrt(12)
    return r.std() * np.sqrt(12)


def sharpe(r, rf):
    # mean excess return x 12 / annualized volatility of the excess return
    ex = r - rf
    return ex.mean() * 12 / (ex.std() * np.sqrt(12))


def sortino(r, rf):
    # like the Sharpe ratio, but only bad months count as risk
    # excess return = portfolio return - T-bill; good months (excess > 0) are set to 0
    # downside deviation = sqrt(mean(min(excess, 0)^2)) x sqrt(12)
    # Sortino = mean excess return x 12 / downside deviation
    ex = r - rf
    downside = np.sqrt((np.minimum(ex, 0) ** 2).mean()) * np.sqrt(12)
    return ex.mean() * 12 / downside


def alpha_beta(r, bench, rf):
    # OLS regression: (r - rf) = alpha + beta * (bench - rf) + error
    y = (r - rf).values
    X = np.column_stack([np.ones(len(y)), (bench - rf).values])
    coef = np.linalg.lstsq(X, y, rcond=None)[0]
    resid = y - X @ coef
    s2 = resid @ resid / (len(y) - 2)
    se_alpha = np.sqrt(s2 * np.linalg.inv(X.T @ X)[0, 0])
    t_alpha = coef[0] / se_alpha if se_alpha > 1e-12 else np.nan
    return coef[0] * 12, coef[1], t_alpha            # alpha x 12, beta not annualized


def info_ratio(r, bench):
    # mean active return x 12 / (tracking error x sqrt(12))
    active = r - bench
    te = active.std() * np.sqrt(12)
    return active.mean() * 12 / te if te > 1e-12 else np.nan


def max_drawdown(r):
    # largest fall of the $1 value from its previous peak (a negative number)
    w = wealth(r)
    return (w / w.cummax() - 1).min()


def calmar(r):
    # yearly growth per unit of worst loss: CAGR / size of the max drawdown (abs makes it positive)
    return cagr(r) / abs(max_drawdown(r))


def drawdown(r, start_label=None):
    # drawdown over time: value / previous peak - 1
    w = wealth(r, start_label)
    return w / w.cummax() - 1


def performance_table(rets, rf, bench_name=BENCH):
    bench = rets[bench_name]
    rows = {}
    for name in rets:
        r = rets[name]
        alpha, beta, t_alpha = alpha_beta(r, bench, rf)
        rows[name] = {
            'Ann. mean return':       ann_mean(r),
            'CAGR':                   cagr(r),
            'Ann. volatility':        ann_vol(r),
            'Sharpe ratio':           sharpe(r, rf),
            'Sortino ratio':          sortino(r, rf),
            'Calmar ratio':           calmar(r),
            'Alpha vs 60/40 (ann.)':  alpha,
            'Alpha t-stat':           t_alpha,
            'Beta vs 60/40':          beta,
            'Information ratio':      info_ratio(r, bench),
            'Max drawdown':           max_drawdown(r),
            'Final value of $1':      wealth(r).iloc[-1],
        }
    perf = pd.DataFrame(rows)
    perf.loc['Alpha vs 60/40 (ann.)', bench_name] = np.nan   # 60/40 against itself: not defined
    return perf


# ---------- Vol-matched 60/40 (section 9a) ----------
def vol_matched(r, bench, rf):
    # diagnostic check, not a tradable strategy: k uses full-sample volatility (look-ahead)
    # k = strategy vol / benchmark vol; hold k in the benchmark and (1 - k) in T-bills
    k = ann_vol(r) / ann_vol(bench)
    return k, k * bench + (1 - k) * rf


# ---------- Endowment payouts (section 10a) ----------
def payout_simulation(returns, start_value=100.0, spending_rate=0.05, inflation=0.02):
    # follows the endowment month by month; at the end of every June it pays out
    # spending_rate x current value. Also returns the value in today's (start) dollars.
    value = start_value
    start_label = returns.index[0] - pd.offsets.MonthEnd(1)
    values, payouts = {start_label: value}, {}
    for date, ret in returns.items():
        value = value * (1 + ret)
        if date.month == 6:
            payouts[date.year] = spending_rate * value
            value = value - payouts[date.year]
        values[date] = value
    values = pd.Series(values)
    months = np.arange(len(values))
    real_values = values / (1 + inflation) ** (months / 12)     # deflated by inflation
    return values, pd.Series(payouts, dtype=float), real_values


def payout_cuts(payouts):
    # year-over-year % change of the payout; a cut is a negative change
    change = payouts.pct_change().dropna()
    if change.empty:
        return {'largest_cut': np.nan, 'year': None, 'n_cuts': 0, 'n_changes': 0}
    return {'largest_cut': change.min(), 'year': int(change.idxmin()),
            'n_cuts': int((change < 0).sum()), 'n_changes': len(change)}


# ---------- Risk contributions (section 10c) ----------
def risk_contributions(weights, cov):
    # RC_i = w_i * (Cov w)_i / (w' Cov w); the shares add up to 100%
    w = weights[cov.columns]
    return w * (cov @ w) / (w @ cov @ w)
