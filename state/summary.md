# BTC 15-min paper trading — live scoreboard

Session: 2026-12-20T13:30 → 2026-12-21T13:30 UTC  
Model: gbm, retrained every 6h on rolling 90d (4 retrains so far). Data: binance  
Updated: 2026-12-21 15:16 UTC

| metric | value |
|---|---|
| windows scored | 33 |
| accuracy (all calls) | **48.5%** (coin-flip range at this n: 33–67%) |
| p-value vs coin flip | 0.569 |
| confident calls (\|p−0.5\|>0.02) | 28, accuracy 50.0% |
| binary contracts P&L (1 contract per confident call @ 0.51+0.0175 fee) | $-0.77 |
| perp P&L, confident calls (5.0 bps/side costs) | -490.2 bps |
| windows that went up | 45% |
| skipped (runner too late) | 63 |

_With only 33 windows, anything inside the coin-flip range is noise. You need ~1,000+ windows to tell 52% from 50%._

## Latest calls

| window (UTC) | call | p(up) | result | move |
|---|---|---|---|---|
| 12-21 13:15 |  |  | skipped |  |
| 12-21 13:00 |  |  | skipped |  |
| 12-21 12:45 |  |  | skipped |  |
| 12-21 12:30 |  |  | skipped |  |
| 12-21 12:15 |  |  | skipped |  |
| 12-21 12:00 |  |  | skipped |  |
| 12-21 11:45 |  |  | skipped |  |
| 12-21 11:30 |  |  | skipped |  |
| 12-21 11:15 |  |  | skipped |  |
| 12-21 11:00 |  |  | skipped |  |
| 12-21 10:45 |  |  | skipped |  |
| 12-21 10:30 |  |  | skipped |  |
| 12-21 10:15 |  |  | skipped |  |
| 12-21 10:00 |  |  | skipped |  |
| 12-21 09:45 |  |  | skipped |  |
| 12-21 09:30 |  |  | skipped |  |
| 12-21 09:15 |  |  | skipped |  |
| 12-21 09:00 |  |  | skipped |  |
| 12-21 08:45 |  |  | skipped |  |
| 12-21 08:30 |  |  | skipped |  |
| 12-21 08:15 |  |  | skipped |  |
| 12-21 08:00 |  |  | skipped |  |
| 12-21 07:45 |  |  | skipped |  |
| 12-21 07:30 |  |  | skipped |  |

★ = confident call (the only ones that would be traded)
