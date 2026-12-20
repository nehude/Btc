"""
Live paper trader for 15-minute BTC up/down. Designed to run every ~15 min
(GitHub Actions cron) and keep all state in ./state so runs can be stateless.

Each run:
  1. Pull new 5-min candles (cached in state/bars.csv).
  2. Retrain the model if it's older than RETRAIN_HOURS (rolling TRAIN_DAYS window).
     The model is NOT tweaked after individual misses -- that's fitting noise.
  3. Score every open prediction whose 15-min window has finished.
  4. Predict every 15-min window (:00/:15/:30/:45) since the last run, using only
     candles that had closed by the window's start. Late runs (GitHub cron is
     often 5-20 min late) still produce honest predictions because the model
     never sees data past the window start. A window is only predicted if it ends
     after the model's training cutoff, so there's no way to leak its outcome.
  5. Write state/summary.md (scoreboard) and state/predictions.csv (full log).
Stops itself after SESSION_HOURS.
"""
import json
import math
import os
import pickle
import sys
from datetime import datetime, timedelta, timezone

import numpy as np
import pandas as pd

from evaluate import z_and_p
from features import make_features, make_target, regularize
from model import make_model, training_mask

STATE = os.environ.get("STATE_DIR", "state")
INTERVAL = 5          # minutes per bar
HORIZON = 15          # minutes per prediction window
TRAIN_DAYS = 90
KEEP_DAYS = 100
RETRAIN_HOURS = 6
SESSION_HOURS = float(os.environ.get("SESSION_HOURS", 24))
MODEL = os.environ.get("MODEL", "gbm")
THRESHOLD = 0.02      # only "bet" when |p - 0.5| > this
COST_BPS_SIDE = 5.0   # perp paper-trade cost per side
CONTRACT_PRICE, CONTRACT_FEE = 0.51, 0.0175  # binary up/down contract assumptions

P = lambda f: os.path.join(STATE, f)


# ---------------------------------------------------------------- data
def fetch(source, start, end):
    import fetch_data as fd
    if source == "binance":
        fd.BINANCE_BASES[:] = ["https://data-api.binance.vision"]
        df = fd.fetch_binance("BTCUSDT", INTERVAL, start, end)
    else:
        df = fd.fetch_coinbase("BTC-USD", INTERVAL, start, end)
    return df


def pick_source(now):
    for src in ["binance", "coinbase"]:
        try:
            d = fetch(src, now - timedelta(hours=2), now)
            if len(d) > 10:
                print(f"data source: {src}")
                return src
        except BaseException as e:  # fetch_binance may sys.exit
            print(f"  {src} failed: {e}")
    raise RuntimeError("no data source reachable")


def update_bars(meta, now, fetcher=fetch):
    end = now.replace(second=0, microsecond=0)
    end -= timedelta(minutes=end.minute % INTERVAL)  # current bar still forming -> exclude
    if os.path.exists(P("bars.csv")):
        bars = pd.read_csv(P("bars.csv"), parse_dates=["time"])
        start = bars["time"].max() - timedelta(minutes=INTERVAL * 3)
    else:
        bars = None
        start = end - timedelta(days=KEEP_DAYS)
    new = fetcher(meta["source"], start.to_pydatetime() if hasattr(start, "to_pydatetime") else start, end)
    new = new[new["time"] < end]
    bars = new if bars is None else pd.concat([bars, new])
    bars = bars.drop_duplicates("time", keep="last").sort_values("time")
    bars = bars[bars["time"] >= end - timedelta(days=KEEP_DAYS)]
    bars.to_csv(P("bars.csv"), index=False)
    df = bars.set_index("time")
    return regularize(df, INTERVAL)


# ---------------------------------------------------------------- model
def train(df, cutoff):
    """Train on bars whose 15-min label was fully known by `cutoff`."""
    X = make_features(df, INTERVAL)
    y, fwd, k = make_target(df, INTERVAL, HORIZON)
    vol = np.log(df.close).diff().rolling(288, min_periods=100).std() * math.sqrt(k)
    close_time = X.index + pd.Timedelta(minutes=INTERVAL)
    lo = cutoff - pd.Timedelta(days=TRAIN_DAYS)
    label_end = close_time + pd.Timedelta(minutes=HORIZON)
    m = (X.index >= lo + pd.Timedelta(days=1)) & (label_end <= cutoff)
    m &= training_mask(y, fwd, vol, 0.25).values
    model = make_model(MODEL)
    model.fit(X[m], y[m].astype(int))
    return model, int(m.sum()), list(X.columns)


# ---------------------------------------------------------------- main loop
def run(now=None, fetcher=fetch):
    now = now or datetime.now(timezone.utc)
    os.makedirs(STATE, exist_ok=True)
    meta = json.load(open(P("meta.json"))) if os.path.exists(P("meta.json")) else {}

    if "session_start" not in meta:
        start = pd.Timestamp(now).floor(f"{HORIZON}min") + pd.Timedelta(minutes=HORIZON)
        meta["session_start"] = start.isoformat()
        meta["session_end"] = (start + pd.Timedelta(hours=SESSION_HOURS)).isoformat()
        meta["source"] = pick_source(now) if fetcher is fetch else "sim"
    s_start = pd.Timestamp(meta["session_start"])
    s_end = pd.Timestamp(meta["session_end"])

    df = update_bars(meta, now, fetcher)
    last_close = df.index[-1] + pd.Timedelta(minutes=INTERVAL)  # newest closed-bar close time

    preds = pd.read_csv(P("predictions.csv"), parse_dates=["window_start", "window_end", "predicted_at"]) \
        if os.path.exists(P("predictions.csv")) else pd.DataFrame()

    # ---- 1. score finished windows
    close_at = pd.Series(df["close"].values, index=df.index + pd.Timedelta(minutes=INTERVAL))
    if len(preds):
        for i, r in preds[preds.status == "open"].iterrows():
            if r.window_end <= last_close and r.window_end in close_at.index:
                c0, c1 = close_at[r.window_start], close_at[r.window_end]
                up = int(c1 > c0)
                pred_up = int(r.p_up > 0.5)
                ret = c1 / c0 - 1
                bet = abs(r.p_up - 0.5) > THRESHOLD
                side = 1 if pred_up else -1
                preds.loc[i, ["status", "close_end", "actual_up", "correct", "move_bps"]] = \
                    ["done", c1, up, int(up == pred_up), round(ret * 1e4, 2)]
                preds.loc[i, "perp_pnl_bps"] = round((side * ret - 2 * COST_BPS_SIDE * 1e-4) * 1e4, 2) if bet else 0.0
                preds.loc[i, "binary_pnl"] = round((float(up == pred_up) - CONTRACT_PRICE - CONTRACT_FEE), 4) if bet else 0.0

    # ---- 2. retrain if stale (never in response to individual misses)
    trained_at = pd.Timestamp(meta["model_cutoff"]) if "model_cutoff" in meta else None
    model = None
    if os.path.exists(P("model.pkl")) and trained_at is not None:
        model = pickle.load(open(P("model.pkl"), "rb"))
    if model is None or last_close - trained_at >= pd.Timedelta(hours=RETRAIN_HOURS):
        model, n, cols = train(df, last_close)
        trained_at = last_close
        meta["model_cutoff"] = last_close.isoformat()
        meta.setdefault("retrains", []).append({"cutoff": last_close.isoformat(), "n_train": n})
        pickle.dump(model, open(P("model.pkl"), "wb"))
        print(f"retrained on {n:,} samples, cutoff {last_close}")

    # ---- 3. predict new windows
    X = make_features(df, INTERVAL)
    X.index = X.index + pd.Timedelta(minutes=INTERVAL)  # index by close time = decision time
    done = set(preds.window_start) if len(preds) else set()
    first = max(s_start, (preds.window_start.max() + pd.Timedelta(minutes=HORIZON)) if len(preds) else s_start)
    new_rows = []
    b = first
    while b <= last_close and b < s_end:
        if b not in done and b in X.index:
            if b + pd.Timedelta(minutes=HORIZON) > trained_at:  # outcome not in training data
                p = float(model.predict_proba(X.loc[[b]])[:, 1][0])
                status, note = "open", ""
            else:
                p, status, note = float("nan"), "skipped", "run too late; window outcome was in training data"
            new_rows.append({
                "window_start": b, "window_end": b + pd.Timedelta(minutes=HORIZON),
                "predicted_at": pd.Timestamp(now), "lag_min": round((pd.Timestamp(now) - b).total_seconds() / 60, 1),
                "close_start": float(close_at[b]), "p_up": round(p, 4),
                "call": "UP" if p > 0.5 else ("DOWN" if p == p else ""),
                "confident": bool(abs(p - 0.5) > THRESHOLD) if p == p else False,
                "status": status, "note": note, "close_end": np.nan, "actual_up": np.nan,
                "correct": np.nan, "move_bps": np.nan, "perp_pnl_bps": np.nan, "binary_pnl": np.nan})
        b += pd.Timedelta(minutes=HORIZON)
    if new_rows:
        preds = pd.concat([preds, pd.DataFrame(new_rows)], ignore_index=True)
        for r in new_rows:
            print(f"  {r['window_start']:%m-%d %H:%M} -> {r['call'] or 'skip'} (p_up={r['p_up']})")

    if len(preds):
        preds.to_csv(P("predictions.csv"), index=False)
    json.dump(meta, open(P("meta.json"), "w"), indent=2)
    write_summary(preds, meta, now)
    finished = pd.Timestamp(now) >= s_end + pd.Timedelta(minutes=HORIZON + INTERVAL)
    if finished:
        open(P("FINISHED"), "w").write("session complete\n")
    return preds


def write_summary(preds, meta, now):
    L = ["# BTC 15-min paper trading — live scoreboard\n",
         f"Session: {meta['session_start'][:16]} → {meta['session_end'][:16]} UTC  ",
         f"Model: {MODEL}, retrained every {RETRAIN_HOURS}h on rolling {TRAIN_DAYS}d "
         f"({len(meta.get('retrains', []))} retrains so far). Data: {meta.get('source')}  ",
         f"Updated: {pd.Timestamp(now):%Y-%m-%d %H:%M} UTC\n"]
    d = preds[preds.status == "done"] if len(preds) else pd.DataFrame()
    if len(d):
        n, hits = len(d), int(d.correct.sum())
        z, pv = z_and_p(hits, n)
        conf = d[d.confident == True]
        ci = 1.96 * math.sqrt(0.25 / n)
        L += ["| metric | value |", "|---|---|",
              f"| windows scored | {n} |",
              f"| accuracy (all calls) | **{100 * hits / n:.1f}%** (coin-flip range at this n: "
              f"{100 * (0.5 - ci):.0f}–{100 * (0.5 + ci):.0f}%) |",
              f"| p-value vs coin flip | {pv:.3f} |",
              f"| confident calls (\\|p−0.5\\|>{THRESHOLD}) | {len(conf)}, "
              f"accuracy {100 * conf.correct.mean():.1f}% |" if len(conf) else
              f"| confident calls | 0 |",
              f"| binary contracts P&L (1 contract per confident call @ {CONTRACT_PRICE}+{CONTRACT_FEE} fee) | "
              f"${d.binary_pnl.sum():+.2f} |",
              f"| perp P&L, confident calls ({COST_BPS_SIDE} bps/side costs) | {d.perp_pnl_bps.sum():+.1f} bps |",
              f"| windows that went up | {100 * d.actual_up.mean():.0f}% |",
              f"| skipped (runner too late) | {int((preds.status == 'skipped').sum())} |\n"]
        if n < 400:
            L.append(f"_With only {n} windows, anything inside the coin-flip range is noise. "
                     f"You need ~1,000+ windows to tell 52% from 50%._\n")
    else:
        L.append("_No windows scored yet._\n")
    if len(preds):
        L.append("## Latest calls\n")
        show = preds.tail(24).iloc[::-1]
        L.append("| window (UTC) | call | p(up) | result | move |")
        L.append("|---|---|---|---|---|")
        for _, r in show.iterrows():
            res = {"open": "⏳", "skipped": "skipped"}.get(r.status, "✅" if r.correct == 1 else "❌")
            mv = f"{r.move_bps:+.1f} bps" if r.status == "done" else ""
            L.append(f"| {r.window_start:%m-%d %H:%M} | {r.call}{' ★' if r.confident else ''} | "
                     f"{r.p_up if r.p_up == r.p_up else ''} | {res} | {mv} |")
        L.append("\n★ = confident call (the only ones that would be traded)")
    open(P("summary.md"), "w").write("\n".join(L) + "\n")


if __name__ == "__main__":
    if os.path.exists(P("FINISHED")):
        print("Session finished. Delete state/ to start a new one.")
        sys.exit(0)
    run()
