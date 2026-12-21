# BTC 15-min paper trading — live scoreboard

Session: 2026-12-20T13:30 → 2026-12-21T13:30 UTC  
Model: gbm, retrained every 6h on rolling 90d (3 retrains so far). Data: binance  
Updated: 2026-12-21 06:02 UTC

| metric | value |
|---|---|
| windows scored | 32 |
| accuracy (all calls) | **46.9%** (coin-flip range at this n: 33–67%) |
| p-value vs coin flip | 0.638 |
| confident calls (\|p−0.5\|>0.02) | 27, accuracy 48.1% |
| binary contracts P&L (1 contract per confident call @ 0.51+0.0175 fee) | $-1.24 |
| perp P&L, confident calls (5.0 bps/side costs) | -489.7 bps |
| windows that went up | 47% |
| skipped (runner too late) | 34 |

_With only 32 windows, anything inside the coin-flip range is noise. You need ~1,000+ windows to tell 52% from 50%._

## Latest calls

| window (UTC) | call | p(up) | result | move |
|---|---|---|---|---|
| 12-21 06:00 | DOWN ★ | 0.4635 | ⏳ |  |
| 12-21 05:45 |  |  | skipped |  |
| 12-21 05:30 |  |  | skipped |  |
| 12-21 05:15 |  |  | skipped |  |
| 12-21 05:00 |  |  | skipped |  |
| 12-21 04:45 |  |  | skipped |  |
| 12-21 04:30 |  |  | skipped |  |
| 12-21 04:15 |  |  | skipped |  |
| 12-21 04:00 |  |  | skipped |  |
| 12-21 03:45 |  |  | skipped |  |
| 12-21 03:30 |  |  | skipped |  |
| 12-21 03:15 |  |  | skipped |  |
| 12-21 03:00 |  |  | skipped |  |
| 12-21 02:45 |  |  | skipped |  |
| 12-21 02:30 |  |  | skipped |  |
| 12-21 02:15 |  |  | skipped |  |
| 12-21 02:00 |  |  | skipped |  |
| 12-21 01:45 |  |  | skipped |  |
| 12-21 01:30 |  |  | skipped |  |
| 12-21 01:15 |  |  | skipped |  |
| 12-21 01:00 |  |  | skipped |  |
| 12-21 00:45 |  |  | skipped |  |
| 12-21 00:30 |  |  | skipped |  |
| 12-21 00:15 | DOWN ★ | 0.4765 | ❌ | +2.4 bps |

★ = confident call (the only ones that would be traded)
