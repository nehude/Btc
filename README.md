# BTC 15-minute up/down: research + live paper trading

**Live scoreboard: [`state/summary.md`](state/summary.md)**, updated about every 15 min by GitHub Actions for 24 hours.
**Every call, with its timestamp: [`state/predictions.csv`](state/predictions.csv)**

Paper money only. Nothing here places real trades.

## What runs automatically

`.github/workflows/paper-trade.yml` wakes up 1 minute after every :00, :15, :30 and :45 and runs `paper_trade.py`. Each run:

1. Pulls new 5-minute candles (Binance public data, falling back to Coinbase). They're cached in `state/bars.csv`.
2. Retrains the model every 6 hours on a rolling 90-day window. It's never tweaked after a single wrong call, because that would be fitting noise.
3. Scores every window that has finished.
4. Predicts each new 15-minute window using only candles that closed before the window started.
5. Commits the updated scoreboard.

GitHub's scheduler is often 5–20 minutes late. When a run is late, the bot still predicts the windows it missed, using only data from before each window began, so the track record stays honest. The `lag_min` column shows how late each run was. For *real* trading, a late prediction would be useless.

It stops by itself after 24 hours by writing `state/FINISHED`. To start a new session, delete the `state/` folder. To stop early, go to **Actions → paper-trade → ⋯ → Disable workflow**.

## Research backtest (more meaningful than 24 hours live)

```
pip install -r requirements.txt
python fetch_data.py --source binance --days 365     # or --source coinbase
python backtest.py --data data/btc_5m.csv --model gbm
python backtest.py --synthetic                        # pure noise: must show NO edge
python backtest.py --synthetic --signal 0.15          # planted edge: must find it
```

The backtest uses purged walk-forward validation and clock-aligned, non-overlapping 15-minute windows. It reports significance, calibration, accuracy by confidence level, and P&L after costs for both perps and binary contracts.

## Honest expectations

- 96 windows (24 hours) is far too few to prove anything. A coin flip scores between 40% and 60% over that many. You need roughly 1,000+ windows to tell 52% apart from 50%.
- A real edge on 15-minute BTC looks like 51–54%, and it only shows up in the high-confidence calls.
- A binary contract bought at 51¢ with a ~1.75¢ fee needs a win rate above **52.75%** just to break even.
- If you ever see 60%+ on real data, look for a bug before celebrating.
