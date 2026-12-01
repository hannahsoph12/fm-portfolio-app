"""
Consistency test: with the default settings (252 days, 10 bps, monthly, full sample,
all five ETFs, no cap) core.py must reproduce the results of Data_Backtest.ipynb.

Run:  python test_consistency.py      (or: pytest test_consistency.py)
"""
import numpy as np

import core

TOL = 0.0005    # 0.05 percentage points (Yahoo Finance revises its prices slightly)

# results from Data_Backtest.ipynb, section 8
NOTEBOOK = {
    #                 CAGR     volatility  max drawdown
    'Inverse vol': (0.0631,  0.0771,     -0.1914),
    '1/N':         (0.0793,  0.1138,     -0.3571),
    '60/40':       (0.0799,  0.0959,     -0.3234),
}

_cache = {}


def default_run():
    # downloads the data once and runs the strategy with the default settings
    if not _cache:
        prices = core.load_prices()
        rf = core.load_rf()
        _cache['prices'] = prices
        _cache['run'] = core.run_strategy(prices, rf)
    return _cache['prices'], _cache['run']


def test_sample_period():
    _, run = default_run()
    rets = run['rets']
    assert f"{run['first_rebal']:%Y-%m-%d}" == '2005-11-30'
    assert f"{rets.index[0]:%Y-%m}" == '2005-12' and f"{rets.index[-1]:%Y-%m}" == '2026-10'
    assert len(rets) == 251


def test_matches_notebook():
    _, run = default_run()
    perf = core.performance_table(run['rets'], run['rf'])
    for name, (cagr, vol, mdd) in NOTEBOOK.items():
        assert abs(perf.loc['CAGR', name] - cagr) < TOL, (name, 'CAGR', perf.loc['CAGR', name])
        assert abs(perf.loc['Ann. volatility', name] - vol) < TOL, (name, 'vol', perf.loc['Ann. volatility', name])
        assert abs(perf.loc['Max drawdown', name] - mdd) < TOL, (name, 'MDD', perf.loc['Max drawdown', name])


def test_weights_and_cap():
    prices, _ = default_run()
    w = core.inv_vol_weights(core.daily_returns(prices), max_weight=0.3)
    assert np.allclose(w.sum(axis=1), 1)              # fully invested
    assert (w >= 0).all().all()                       # long-only
    assert (w <= 0.3 + 1e-9).all().all()              # cap respected


def test_no_trading_between_rebalancing_dates():
    prices, _ = default_run()
    run = core.run_strategy(prices, None, rebal_freq='quarterly')
    for name, res in run['results'].items():
        off = ~res.index.month.isin([3, 6, 9, 12])
        assert np.allclose(res.loc[off, 'turnover'], 0), name


def test_risk_contributions_sum_to_one():
    prices, _ = default_run()
    d = core.daily_returns(prices)
    w = core.inv_vol_weights(d).iloc[-1]
    rc = core.risk_contributions(w, d.iloc[-252:].cov())
    assert np.isclose(rc.sum(), 1)


if __name__ == '__main__':
    tests = [test_sample_period, test_matches_notebook, test_weights_and_cap,
             test_no_trading_between_rebalancing_dates, test_risk_contributions_sum_to_one]
    for test in tests:
        test()
        print(f"PASS  {test.__name__}")

    _, run = default_run()
    perf = core.performance_table(run['rets'], run['rf'])
    print(f"\n{'':12s} {'CAGR':>16s} {'Volatility':>16s} {'Max drawdown':>18s}")
    for name, (cagr, vol, mdd) in NOTEBOOK.items():
        p = perf[name]
        print(f"{name:12s} {p['CAGR']:7.2%} (nb {cagr:.2%}) {p['Ann. volatility']:7.2%} (nb {vol:.2%}) "
              f"{p['Max drawdown']:8.2%} (nb {mdd:.2%})")
    print("\nAll consistency checks passed: core.py reproduces the notebook.")
