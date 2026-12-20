"""
Synthetic BTC-like data for testing the pipeline itself.

  * signal=0   -> pure random walk with realistic vol clustering. A correct
                  pipeline MUST report ~50% and no significant edge here. If it
                  finds "edge" in pure noise, you have a lookahead bug.
  * signal>0   -> plants a weak, real edge in order flow. The pipeline should
                  find it. This proves the machinery can detect a true signal.
"""
import numpy as np
import pandas as pd


def make_synthetic(days=240, interval_min=5, signal=0.0, seed=7):
    rng = np.random.default_rng(seed)
    n = int(days * 1440 / interval_min)
    # GARCH(1,1)-style volatility clustering
    base_var = (0.0015 * np.sqrt(interval_min / 5)) ** 2
    w, a, b = base_var * 0.05, 0.08, 0.87
    var = np.empty(n)
    ret = np.empty(n)
    var[0] = base_var
    eps = rng.standard_t(df=4, size=n) / np.sqrt(2)  # fat tails, unit variance
    # order-flow imbalance: persistent random process
    imb = np.zeros(n)
    for t in range(1, n):
        imb[t] = 0.6 * imb[t - 1] + 0.8 * rng.standard_normal() * 0.25
    imb = np.clip(imb, -0.95, 0.95)
    for t in range(n):
        if t > 0:
            var[t] = w + a * ret[t - 1] ** 2 + b * var[t - 1]
        drift = signal * np.sqrt(var[t]) * imb[t - 1] * 3 if t > 0 else 0.0
        ret[t] = drift + np.sqrt(var[t]) * eps[t]
    close = 60000 * np.exp(np.cumsum(ret))
    open_ = np.r_[close[0], close[:-1]]
    wig = np.abs(rng.normal(0, np.sqrt(var), n))
    high = np.maximum(open_, close) * np.exp(wig)
    low = np.minimum(open_, close) * np.exp(-wig)
    volume = np.exp(rng.normal(3, 0.5, n)) * (1 + 50 * np.abs(ret))
    taker = volume * (1 + imb) / 2
    idx = pd.date_range("2025-01-01", periods=n, freq=f"{interval_min}min", tz="UTC")
    return pd.DataFrame({"open": open_, "high": high, "low": low, "close": close,
                         "volume": volume, "taker_buy_volume": taker}, index=idx).rename_axis("time")
