"""
Evaluation the way a quant desk would do it:
  * non-overlapping, clock-aligned 15-min windows (:00, :15, :30, :45)
  * statistical significance, not just accuracy
  * calibration and accuracy by confidence (where any edge actually lives)
  * PnL after costs, for (a) spot/perp trading and (b) binary up/down contracts
  * dumb baselines the model must beat
"""
import math

import numpy as np
import pandas as pd
from sklearn.metrics import log_loss, roc_auc_score

PERIODS_PER_YEAR_15M = 365 * 96


def aligned_rows(index, interval_min, horizon_min):
    """Rows where the decision time (bar close) lands on a horizon boundary."""
    decision = index + pd.Timedelta(minutes=interval_min)
    mins = decision.hour * 60 + decision.minute
    return (mins % horizon_min) == 0


def z_and_p(hits, n, p0=0.5):
    if n == 0:
        return float("nan"), float("nan")
    acc = hits / n
    z = (acc - p0) / math.sqrt(p0 * (1 - p0) / n)
    p = 0.5 * math.erfc(z / math.sqrt(2))  # one-sided
    return z, p


def classification_report(p, y, fwd):
    m = p.notna() & y.notna()
    p, y, fwd = p[m], y[m].astype(int), fwd[m]
    pred = (p > 0.5).astype(int)
    hits = int((pred == y).sum())
    n = len(y)
    z, pv = z_and_p(hits, n)
    base = y.mean()
    out = {
        "n_windows": n,
        "accuracy": hits / n,
        "pct_up_windows": base,
        "z_vs_coinflip": z,
        "p_value": pv,
        "auc": roc_auc_score(y, p) if y.nunique() > 1 else float("nan"),
        "logloss_model": log_loss(y, p.clip(1e-6, 1 - 1e-6), labels=[0, 1]),
        "logloss_coinflip": math.log(2),
        "brier": float(((p - y) ** 2).mean()),
        # 95% CI on accuracy
        "acc_ci95": 1.96 * math.sqrt(0.25 / n),
    }
    return out


def baselines(feats, y, rows):
    y = y[rows].dropna()
    r15 = feats.loc[y.index, "ret_15m"]
    res = {}
    res["always_up"] = (y == 1).mean()
    mom = (r15 > 0).astype(int)
    res["momentum (repeat last 15m)"] = (mom == y).mean()
    res["reversal (fade last 15m)"] = ((1 - mom) == y).mean()
    return res


def confidence_table(p, y, fwd):
    m = p.notna() & y.notna()
    d = pd.DataFrame({"p": p[m], "y": y[m], "fwd": fwd[m]})
    d["conf"] = (d.p - 0.5).abs()
    d["side"] = np.sign(d.p - 0.5)
    bins = [0, 0.01, 0.02, 0.03, 0.05, 0.08, 1]
    d["bucket"] = pd.cut(d.conf, bins, include_lowest=True)
    d["hit"] = ((d.p > 0.5).astype(int) == d.y).astype(int)
    d["signed_bps"] = d.side * d.fwd * 1e4
    g = d.groupby("bucket", observed=False).agg(
        n=("hit", "size"), accuracy=("hit", "mean"), avg_signed_move_bps=("signed_bps", "mean"))
    g["share_of_windows"] = g.n / g.n.sum()
    return g


def calibration_table(p, y, n_bins=10):
    m = p.notna() & y.notna()
    d = pd.DataFrame({"p": p[m], "y": y[m]})
    d["bin"] = pd.qcut(d.p, n_bins, duplicates="drop")
    return d.groupby("bin", observed=False).agg(n=("y", "size"), predicted=("p", "mean"), realized=("y", "mean"))


def perp_backtest(p, fwd, threshold, cost_bps_per_side, long_only=False):
    """Trade BTC spot/perp: long if p > 0.5+thr, short if p < 0.5-thr, flat otherwise.
    Costs charged on every change in position (so holding through costs nothing)."""
    m = p.notna() & fwd.notna()
    p, fwd = p[m], fwd[m]
    pos = pd.Series(0.0, index=p.index)
    pos[p > 0.5 + threshold] = 1.0
    if not long_only:
        pos[p < 0.5 - threshold] = -1.0
    turnover = pos.diff().abs().fillna(pos.abs())
    gross = pos * (np.exp(fwd) - 1)
    net = gross - turnover * cost_bps_per_side * 1e-4
    eq = (1 + net).cumprod()
    traded = pos != 0
    sd = net.std()
    return {
        "net": net, "equity": eq,
        "trades_pct": traded.mean(),
        "hit_rate": float((np.sign(fwd[traded]) == pos[traded]).mean()) if traded.any() else float("nan"),
        "avg_net_bps": net[traded].mean() * 1e4 if traded.any() else 0.0,
        "total_return": eq.iloc[-1] - 1,
        "sharpe": (net.mean() / sd * math.sqrt(PERIODS_PER_YEAR_15M)) if sd > 0 else 0.0,
        "max_drawdown": float((eq / eq.cummax() - 1).min()),
        "t_stat": (net.mean() / (sd / math.sqrt(len(net)))) if sd > 0 else 0.0,
    }


def binary_backtest(p, y, threshold, price, fee):
    """Binary up/down contracts paying $1. You buy the side you predict at `price`
    (e.g. 0.51 = paying 1c spread over fair) plus `fee` per contract.
    Break-even accuracy = price + fee."""
    m = p.notna() & y.notna()
    p, y = p[m], y[m]
    bet = (p - 0.5).abs() > threshold
    side_up = p > 0.5
    win = ((side_up & (y == 1)) | (~side_up & (y == 0)))
    pnl = (win.astype(float) - price - fee).where(bet, 0.0)
    n = int(bet.sum())
    return {
        "bets": n,
        "win_rate": float(win[bet].mean()) if n else float("nan"),
        "breakeven": price + fee,
        "pnl_per_bet": float(pnl[bet].mean()) if n else 0.0,
        "total_pnl_per_$1_contract": float(pnl.sum()),
        "cum": pnl.cumsum(),
    }


def fmt_pct(x):
    return f"{100 * x:.2f}%"
