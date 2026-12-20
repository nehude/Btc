"""
Feature engineering with a hard no-lookahead rule:
every feature at row t uses ONLY bars whose close is <= t.
The target at row t is the log return from close[t] to close[t + horizon].
"""
import numpy as np
import pandas as pd


def load_bars(path, interval_min):
    df = pd.read_csv(path)
    df["time"] = pd.to_datetime(df["time"], utc=True)
    df = df.drop_duplicates("time").sort_values("time").set_index("time")
    return regularize(df, interval_min)


def regularize(df, interval_min):
    """Put bars on a perfect time grid. Missing bars -> flat price, zero volume."""
    grid = pd.date_range(df.index[0], df.index[-1], freq=f"{interval_min}min")
    n_missing = len(grid) - len(df.index.intersection(grid))
    df = df.reindex(grid)
    df["close"] = df["close"].ffill()
    for c in ["open", "high", "low"]:
        df[c] = df[c].fillna(df["close"])
    for c in ["volume", "taker_buy_volume", "trades"]:
        if c in df:
            df[c] = df[c].fillna(0.0)
    df.index.name = "time"
    if n_missing:
        print(f"  filled {n_missing} missing bars ({100 * n_missing / len(grid):.2f}%)")
    return df


def _bars(minutes, interval_min):
    return max(1, int(round(minutes / interval_min)))


def make_features(df, interval_min):
    b = lambda m: _bars(m, interval_min)  # minutes -> bars
    c, h, l, v = df["close"], df["high"], df["low"], df["volume"]
    lc = np.log(c)
    lr = lc.diff()
    f = pd.DataFrame(index=df.index)

    day = b(1440)
    vol_day = lr.rolling(day, min_periods=day // 2).std()

    # --- Momentum / reversal at many horizons, raw and vol-normalized
    for m in [5, 15, 30, 60, 120, 240, 480, 1440]:
        k = b(m)
        if m < interval_min:
            continue
        r = lc - lc.shift(k)
        f[f"ret_{m}m"] = r
        f[f"retz_{m}m"] = r / (vol_day * np.sqrt(k))

    # --- Volatility regime
    for m in [60, 240, 1440]:
        f[f"vol_{m}m"] = lr.rolling(b(m), min_periods=max(2, b(m) // 2)).std()
    f["vol_ratio_1h_1d"] = f["vol_60m"] / f["vol_1440m"]
    f["vol_ratio_4h_1d"] = f["vol_240m"] / f["vol_1440m"]

    # --- Candle shape
    rng = np.log(h / l)
    f["range"] = rng
    f["range_z"] = rng / rng.rolling(day, min_periods=day // 2).mean()
    clv = ((c - l) / (h - l)).where(h > l, 0.5)  # where in the bar did we close
    f["clv"] = clv
    f["clv_3"] = clv.rolling(3).mean()
    f["body"] = (c - df["open"]) / (h - l).where(h > l, np.nan)

    # --- Trend position
    for m in [60, 240, 1440]:
        ema = lc.ewm(span=b(m), adjust=False).mean()
        f[f"ema_dist_{m}m"] = (lc - ema) / vol_day
    hi = h.rolling(day, min_periods=day // 2).max()
    lo = l.rolling(day, min_periods=day // 2).min()
    f["pos_in_24h_range"] = (c - lo) / (hi - lo)

    # --- RSI (14 bars)
    up = lr.clip(lower=0).ewm(alpha=1 / 14, adjust=False).mean()
    dn = (-lr.clip(upper=0)).ewm(alpha=1 / 14, adjust=False).mean()
    f["rsi14"] = up / (up + dn)

    # --- Short-term autocorrelation regime (trending vs mean-reverting)
    f["autocorr_4h"] = lr.rolling(b(240)).corr(lr.shift(1))

    # --- Volume
    lv = np.log1p(v)
    f["volume_z"] = (lv - lv.rolling(day, min_periods=day // 2).mean()) / lv.rolling(day, min_periods=day // 2).std()
    f["volume_z_1h"] = f["volume_z"].rolling(b(60)).mean()

    # --- Order flow: taker buy imbalance (Binance only). Strongest short-horizon signal family.
    if "taker_buy_volume" in df and df["taker_buy_volume"].sum() > 0:
        tb = df["taker_buy_volume"]
        net = 2 * tb - v  # buy - sell aggressor volume
        for m in [5, 15, 60, 240]:
            k = b(m)
            if m < interval_min:
                continue
            f[f"imb_{m}m"] = net.rolling(k).sum() / v.rolling(k).sum().replace(0, np.nan)
        f["signed_vol_z"] = net / v.rolling(day, min_periods=day // 2).mean()

    # --- Calendar (crypto has intraday seasonality: US open, Asia open, funding times)
    idx = f.index
    end_t = idx + pd.Timedelta(minutes=interval_min)  # bar close time
    hour = end_t.hour + end_t.minute / 60
    f["hour_sin"] = np.sin(2 * np.pi * hour / 24)
    f["hour_cos"] = np.cos(2 * np.pi * hour / 24)
    f["weekend"] = (end_t.dayofweek >= 5).astype(float)

    return f.replace([np.inf, -np.inf], np.nan)


def make_target(df, interval_min, horizon_min):
    k = _bars(horizon_min, interval_min)
    lc = np.log(df["close"])
    fwd = lc.shift(-k) - lc
    y = (fwd > 0).astype(float).where(fwd.notna())
    return y, fwd, k
