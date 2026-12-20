"""
Download BTC candles from free public exchange APIs (no API key needed).

  python fetch_data.py --source binance  --days 365 --interval 5 --out data/btc_5m.csv
  python fetch_data.py --source coinbase --days 365 --interval 5 --out data/btc_5m.csv

Binance is preferred because its candles include TAKER BUY VOLUME (aggressive
buyer volume), which is one of the few genuinely useful short-horizon features.
If you're in the US and Binance endpoints are blocked, the script falls back
through data-api.binance.vision -> api.binance.us. Coinbase works from the US
but has no taker-volume split.
"""
import argparse
import os
import sys
import time
from datetime import datetime, timedelta, timezone

import pandas as pd
import requests

BINANCE_BASES = [
    "https://data-api.binance.vision",  # public market-data mirror
    "https://api.binance.com",
    "https://api.binance.us",           # US users
]
COINBASE_URL = "https://api.exchange.coinbase.com/products/{product}/candles"
UA = {"User-Agent": "btc15-research/1.0"}


def _get(session, url, params, tries=6):
    for attempt in range(tries):
        try:
            r = session.get(url, params=params, timeout=30)
        except requests.RequestException:
            time.sleep(1 + attempt)
            continue
        if r.status_code in (418, 429, 500, 502, 503, 504):
            time.sleep(2 ** attempt)
            continue
        return r
    raise RuntimeError(f"Failed after {tries} tries: {url}")


def fetch_binance(symbol, interval_min, start, end):
    interval = {1: "1m", 3: "3m", 5: "5m", 15: "15m", 30: "30m", 60: "1h"}[interval_min]
    s = requests.Session()
    s.headers.update(UA)

    base = None
    for b in BINANCE_BASES:
        r = _get(s, b + "/api/v3/klines", {"symbol": symbol, "interval": interval, "limit": 1})
        if r.status_code == 200:
            base = b
            break
        print(f"  {b} unavailable (HTTP {r.status_code}), trying next...")
    if base is None:
        sys.exit("No Binance endpoint reachable. Use --source coinbase.")
    if base.endswith("binance.us") and symbol == "BTCUSDT":
        print("  note: on Binance.US, BTCUSDT liquidity is thin; consider --symbol BTCUSD")
    print(f"  using {base}")

    rows = []
    t = int(start.timestamp() * 1000)
    end_ms = int(end.timestamp() * 1000)
    while t < end_ms:
        r = _get(s, base + "/api/v3/klines",
                 {"symbol": symbol, "interval": interval, "startTime": t, "endTime": end_ms, "limit": 1000})
        r.raise_for_status()
        batch = r.json()
        if not batch:
            break
        rows.extend(batch)
        t = batch[-1][0] + interval_min * 60_000
        _progress(len(rows), (end_ms - int(start.timestamp() * 1000)) // (interval_min * 60_000))
        time.sleep(0.1)
    print()
    df = pd.DataFrame(rows, columns=[
        "time", "open", "high", "low", "close", "volume", "close_time", "quote_volume",
        "trades", "taker_buy_volume", "taker_buy_quote", "ignore"])
    df["time"] = pd.to_datetime(df["time"], unit="ms", utc=True)
    cols = ["open", "high", "low", "close", "volume", "taker_buy_volume", "trades"]
    df[cols] = df[cols].astype(float)
    return df[["time"] + cols]


def fetch_coinbase(product, interval_min, start, end):
    gran = interval_min * 60
    if gran not in (60, 300, 900, 3600):
        sys.exit("Coinbase supports 1, 5, 15, 60 minute candles")
    s = requests.Session()
    s.headers.update(UA)
    url = COINBASE_URL.format(product=product)
    step = timedelta(seconds=gran * 300)  # 300 candles per request max
    rows, t = [], start
    total = int((end - start).total_seconds() // gran)
    while t < end:
        t2 = min(t + step, end)
        r = _get(s, url, {"granularity": gran, "start": t.isoformat(), "end": t2.isoformat()})
        r.raise_for_status()
        rows.extend(r.json())  # [time, low, high, open, close, volume]
        t = t2
        _progress(len(rows), total)
        time.sleep(0.12)
    print()
    df = pd.DataFrame(rows, columns=["time", "low", "high", "open", "close", "volume"])
    df["time"] = pd.to_datetime(df["time"], unit="s", utc=True)
    return df[["time", "open", "high", "low", "close", "volume"]].astype(
        {c: float for c in ["open", "high", "low", "close", "volume"]})


def _progress(n, total):
    total = max(total, 1)
    pct = min(100, 100 * n / total)
    sys.stdout.write(f"\r  {n:,} bars ({pct:5.1f}%)")
    sys.stdout.flush()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--source", choices=["binance", "coinbase"], default="binance")
    ap.add_argument("--symbol", default=None, help="BTCUSDT (binance) / BTC-USD (coinbase)")
    ap.add_argument("--days", type=int, default=365)
    ap.add_argument("--interval", type=int, default=5, help="bar size in minutes")
    ap.add_argument("--out", default="data/btc_5m.csv")
    a = ap.parse_args()

    end = datetime.now(timezone.utc).replace(second=0, microsecond=0)
    end -= timedelta(minutes=end.minute % a.interval)  # last fully closed bar boundary
    start = end - timedelta(days=a.days)
    print(f"Downloading {a.days}d of {a.interval}m bars from {a.source}...")

    if a.source == "binance":
        df = fetch_binance(a.symbol or "BTCUSDT", a.interval, start, end)
    else:
        df = fetch_coinbase(a.symbol or "BTC-USD", a.interval, start, end)

    df = df.drop_duplicates("time").sort_values("time")
    df = df[df["time"] < end]  # drop any still-forming bar
    os.makedirs(os.path.dirname(a.out) or ".", exist_ok=True)
    df.to_csv(a.out, index=False)
    print(f"Saved {len(df):,} bars -> {a.out}  ({df.time.min()} to {df.time.max()})")


if __name__ == "__main__":
    main()
