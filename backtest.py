"""
Full research backtest.

  python backtest.py --data data/btc_5m.csv              # real data
  python backtest.py --synthetic                          # pure noise: should find NO edge
  python backtest.py --synthetic --signal 0.15            # planted edge: should find it

Writes reports/report.md and reports/report.png
"""
import argparse
import os

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from evaluate import (aligned_rows, baselines, binary_backtest, calibration_table,
                      classification_report, confidence_table, fmt_pct, perp_backtest)
from features import load_bars, make_features, make_target
from model import logit_coefs, walk_forward


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default="data/btc_5m.csv")
    ap.add_argument("--synthetic", action="store_true")
    ap.add_argument("--signal", type=float, default=0.0, help="planted edge strength (synthetic only)")
    ap.add_argument("--synthetic-days", type=int, default=240)
    ap.add_argument("--interval", type=int, default=5, help="bar size, minutes")
    ap.add_argument("--horizon", type=int, default=15, help="prediction horizon, minutes")
    ap.add_argument("--model", default="gbm", choices=["logit", "gbm", "lgbm"])
    ap.add_argument("--train-days", type=int, default=90)
    ap.add_argument("--test-days", type=int, default=7, help="retrain every N days")
    ap.add_argument("--min-train-days", type=int, default=60)
    ap.add_argument("--expanding", action="store_true")
    ap.add_argument("--deadzone", type=float, default=0.25,
                    help="drop training moves smaller than this x 15m vol (0 = keep all)")
    ap.add_argument("--contract-price", type=float, default=0.51)
    ap.add_argument("--contract-fee", type=float, default=0.0175)
    ap.add_argument("--out", default="reports")
    a = ap.parse_args()

    os.makedirs(a.out, exist_ok=True)
    if a.synthetic:
        from synthetic import make_synthetic
        print(f"Generating synthetic data (signal={a.signal})...")
        df = make_synthetic(days=a.synthetic_days, interval_min=a.interval, signal=a.signal)
        src = f"SYNTHETIC (signal={a.signal})"
    else:
        print(f"Loading {a.data}...")
        df = load_bars(a.data, a.interval)
        src = a.data

    X = make_features(df, a.interval)
    y, fwd, hbars = make_target(df, a.interval, a.horizon)
    lr = np.log(df["close"]).diff()
    vol_h = lr.rolling(288, min_periods=100).std() * np.sqrt(hbars)

    warm = X.index[0] + pd.Timedelta(days=1)  # let rolling windows fill
    keep = X.index >= warm
    X, y, fwd, vol_h, dfk = X[keep], y[keep], fwd[keep], vol_h[keep], df[keep]
    print(f"  {len(X):,} bars, {X.shape[1]} features, {dfk.index[0].date()} .. {dfk.index[-1].date()}")

    print(f"Walk-forward ({a.model}, train {a.train_days}d, retrain every {a.test_days}d, purged)...")
    p, folds, last_model = walk_forward(
        X, y, fwd, vol_h, model_name=a.model, interval_min=a.interval, horizon_bars=hbars,
        train_days=a.train_days, test_days=a.test_days, min_train_days=a.min_train_days,
        expanding=a.expanding, deadzone=a.deadzone)

    rows = aligned_rows(X.index, a.interval, a.horizon) & p.notna().values & y.notna().values
    P, Y, F = p[rows], y[rows], fwd[rows]

    cls = classification_report(P, Y, F)
    base = baselines(X, y, rows)
    conf = confidence_table(P, Y, F)
    cal = calibration_table(P, Y)

    cost_grid = [0, 1, 2.5, 5, 10]
    thr_grid = [0.0, 0.01, 0.02, 0.04]
    grid = []
    for c in cost_grid:
        for t in thr_grid:
            r = perp_backtest(P, F, t, c)
            grid.append({"cost_bps_side": c, "threshold": t, "trade%": 100 * r["trades_pct"],
                         "hit%": 100 * r["hit_rate"], "avg_net_bps": r["avg_net_bps"],
                         "total_ret%": 100 * r["total_return"], "sharpe": r["sharpe"],
                         "t_stat": r["t_stat"]})
    grid = pd.DataFrame(grid)

    bins = []
    for t in thr_grid:
        r = binary_backtest(P, Y, t, a.contract_price, a.contract_fee)
        bins.append({"threshold": t, "bets": r["bets"], "win%": 100 * r["win_rate"],
                     "breakeven%": 100 * r["breakeven"], "pnl_per_bet_$": r["pnl_per_bet"],
                     "total_pnl_$ (1 contract/bet)": r["total_pnl_per_$1_contract"]})
    bins = pd.DataFrame(bins)

    # ---------- verdict ----------
    best_real = grid[(grid.cost_bps_side == 5)].sort_values("sharpe", ascending=False).iloc[0]
    edge = cls["p_value"] < 0.01 and cls["auc"] > 0.51
    verdict = []
    if not edge:
        verdict.append("NO statistically reliable edge. Accuracy is indistinguishable from a coin flip.")
    else:
        verdict.append(f"Statistically significant directional skill (p={cls['p_value']:.1e}).")
        if best_real["avg_net_bps"] <= 0:
            verdict.append("But it does NOT survive realistic trading costs (5 bps/side).")
        else:
            verdict.append(f"Survives 5 bps/side costs at threshold {best_real['threshold']} "
                           f"(Sharpe {best_real['sharpe']:.2f}). Now paper-trade it live before believing it.")
    if not bins.empty and (bins["pnl_per_bet_$"] > 0).any():
        verdict.append("Some thresholds are profitable on binary contracts at the assumed price/fee.")
    else:
        verdict.append(f"Binary contracts: not profitable at price {a.contract_price} + fee {a.contract_fee} "
                       f"(need >{100 * (a.contract_price + a.contract_fee):.1f}% win rate).")

    # ---------- report ----------
    L = []
    L.append(f"# BTC 15-minute direction: walk-forward report\n")
    L.append(f"**Data:** {src}  \n**Model:** {a.model} | train {a.train_days}d | retrain every {a.test_days}d | "
             f"purge {hbars} bars | deadzone {a.deadzone}  \n**Out-of-sample windows:** {cls['n_windows']:,} "
             f"({P.index[0].date()} to {P.index[-1].date()}, {len(folds)} retrains)\n")
    L.append("## Verdict\n")
    L += [f"- {v}" for v in verdict]
    L.append("\n## Directional skill (out-of-sample, non-overlapping 15-min windows)\n")
    L.append("| metric | value |\n|---|---|")
    L.append(f"| accuracy | **{fmt_pct(cls['accuracy'])}** ± {fmt_pct(cls['acc_ci95'])} (95% CI) |")
    L.append(f"| share of windows that went up | {fmt_pct(cls['pct_up_windows'])} |")
    L.append(f"| z-score vs coin flip | {cls['z_vs_coinflip']:.2f} (p = {cls['p_value']:.3g}) |")
    L.append(f"| AUC (0.50 = no skill) | {cls['auc']:.4f} |")
    L.append(f"| log loss, model vs coin flip | {cls['logloss_model']:.4f} vs {cls['logloss_coinflip']:.4f} |")
    L.append("\n**Baselines the model must beat:**\n")
    for k, v in base.items():
        L.append(f"- {k}: {fmt_pct(v)}")
    L.append("\n## Where the edge lives: accuracy by model confidence\n")
    L.append("Confidence = |p − 0.5|. Real edges usually show up only in the most confident few % of windows.\n")
    L.append(conf.to_markdown(floatfmt=".4f"))
    L.append("\n## Calibration (does 55% predicted mean 55% realized?)\n")
    L.append(cal.to_markdown(floatfmt=".4f"))
    L.append("\n## Spot/perp backtest after costs\n")
    L.append("Long above 0.5+threshold, short below 0.5−threshold, flat otherwise. Cost per side in bps "
             "(Binance VIP0 taker ≈ 10, maker ≈ 2; retail Coinbase is far higher).\n")
    L.append(grid.to_markdown(index=False, floatfmt=".2f"))
    L.append(f"\n## Binary up/down contracts (price {a.contract_price}, fee {a.contract_fee} per $1 contract)\n")
    L.append(bins.to_markdown(index=False, floatfmt=".4f"))
    if a.model == "logit":
        L.append("\n## Top features (last fold, standardized logit coefficients)\n")
        L.append(logit_coefs(last_model, X.columns).head(15).to_frame("coef").to_markdown(floatfmt=".4f"))
    L.append("\n## How to read this\n")
    L.append("- Accuracy within the 95% CI of 50% = no edge, no matter what one good week looked like.\n"
             "- An honest real edge on 15-min BTC looks like 51–54%, concentrated in high-confidence windows.\n"
             "- If you see > 60% on real data, assume a bug (lookahead) before assuming genius.\n"
             "- Every setting you try is another lottery ticket. If you test 50 configs, the best one will "
             "look significant by luck. Hold out the most recent months and touch them once.\n")
    report = "\n".join(L)
    with open(os.path.join(a.out, "report.md"), "w") as fh:
        fh.write(report)

    # ---------- plots ----------
    fig, ax = plt.subplots(2, 2, figsize=(12, 8.5))
    for c in [0, 2.5, 5]:
        r = perp_backtest(P, F, 0.02, c)
        ax[0, 0].plot(r["equity"].index, r["equity"].values, lw=1.2, label=f"{c} bps/side")
    ax[0, 0].axhline(1, color="#888", lw=0.8)
    ax[0, 0].set_title("Equity curve (threshold 0.02), by trading cost")
    ax[0, 0].legend(frameon=False)
    ax[0, 1].plot([0, 1], [0, 1], color="#888", lw=0.8, ls="--")
    ax[0, 1].plot(cal.predicted, cal.realized, "o-", color="#2a6fdb")
    lo, hi = min(cal.predicted.min(), cal.realized.min()) - 0.01, max(cal.predicted.max(), cal.realized.max()) + 0.01
    ax[0, 1].set_xlim(lo, hi); ax[0, 1].set_ylim(lo, hi)
    ax[0, 1].set_title("Calibration: predicted vs realized P(up)")
    ax[0, 1].set_xlabel("predicted"); ax[0, 1].set_ylabel("realized")
    cc = conf[conf.n > 0]
    ax[1, 0].bar(range(len(cc)), 100 * cc.accuracy, color="#2a6fdb")
    ax[1, 0].axhline(50, color="#c33", lw=1)
    ax[1, 0].axhline(100 * (a.contract_price + a.contract_fee), color="#e69b00", lw=1, ls="--",
                     label="binary break-even")
    ax[1, 0].set_xticks(range(len(cc)), [str(i) for i in cc.index], rotation=20, fontsize=8)
    ax[1, 0].set_ylim(40, 65)
    ax[1, 0].set_title("Accuracy by confidence bucket |p-0.5|")
    ax[1, 0].legend(frameon=False)
    roll = ((P > 0.5).astype(int) == Y).rolling(96 * 7).mean() * 100
    ax[1, 1].plot(roll.index, roll.values, color="#2a6fdb", lw=1)
    ax[1, 1].axhline(50, color="#c33", lw=1)
    ax[1, 1].set_title("Rolling 7-day accuracy (note how much pure luck swings it)")
    for x in ax.flat:
        x.spines[["top", "right"]].set_visible(False)
    fig.suptitle(f"BTC 15-min direction | {src} | {a.model}", fontsize=12)
    fig.tight_layout()
    fig.savefig(os.path.join(a.out, "report.png"), dpi=110)

    print("\n" + "\n".join(L[:20]))
    print(f"\nFull report: {a.out}/report.md  |  charts: {a.out}/report.png")


if __name__ == "__main__":
    main()
