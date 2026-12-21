# BTC 15-min paper trading — live scoreboard

Session: 2026-12-20T13:30 → 2026-12-21T13:30 UTC  
Model: gbm, retrained every 6h on rolling 90d (2 retrains so far). Data: binance  
Updated: 2026-12-21 00:23 UTC

| metric | value |
|---|---|
| windows scored | 19 |
| accuracy (all calls) | **42.1%** (coin-flip range at this n: 28–72%) |
| p-value vs coin flip | 0.754 |
| confident calls (\|p−0.5\|>0.02) | 16, accuracy 50.0% |
| binary contracts P&L (1 contract per confident call @ 0.51+0.0175 fee) | $-0.44 |
| perp P&L, confident calls (5.0 bps/side costs) | -348.1 bps |
| windows that went up | 42% |
| skipped (runner too late) | 12 |

_With only 19 windows, anything inside the coin-flip range is noise. You need ~1,000+ windows to tell 52% from 50%._

## Latest calls

| window (UTC) | call | p(up) | result | move |
|---|---|---|---|---|
| 12-21 00:15 | DOWN ★ | 0.4765 | ⏳ |  |
| 12-21 00:00 | DOWN ★ | 0.3885 | ⏳ |  |
| 12-20 23:45 | DOWN ★ | 0.4751 | ⏳ |  |
| 12-20 23:30 | UP ★ | 0.5336 | ⏳ |  |
| 12-20 23:15 | DOWN ★ | 0.4433 | ⏳ |  |
| 12-20 23:00 | UP ★ | 0.537 | ⏳ |  |
| 12-20 22:45 | UP ★ | 0.5454 | ⏳ |  |
| 12-20 22:30 | UP ★ | 0.6255 | ⏳ |  |
| 12-20 22:15 | DOWN | 0.4995 | ⏳ |  |
| 12-20 22:00 | UP | 0.5013 | ⏳ |  |
| 12-20 21:45 | UP ★ | 0.6055 | ⏳ |  |
| 12-20 21:30 | UP ★ | 0.567 | ⏳ |  |
| 12-20 21:15 | DOWN ★ | 0.4655 | ⏳ |  |
| 12-20 21:00 | UP ★ | 0.5683 | ✅ | +19.0 bps |
| 12-20 20:45 | nan |  | skipped |  |
| 12-20 20:30 | nan |  | skipped |  |
| 12-20 20:15 | nan |  | skipped |  |
| 12-20 20:00 | nan |  | skipped |  |
| 12-20 19:45 | nan |  | skipped |  |
| 12-20 19:30 | nan |  | skipped |  |
| 12-20 19:15 | nan |  | skipped |  |
| 12-20 19:00 | nan |  | skipped |  |
| 12-20 18:45 | nan |  | skipped |  |
| 12-20 18:30 | nan |  | skipped |  |

★ = confident call (the only ones that would be traded)
