# BTC 15-min paper trading — live scoreboard

Session: 2026-12-20T13:30 → 2026-12-21T13:30 UTC  
Model: gbm, retrained every 6h on rolling 90d (2 retrains so far). Data: binance  
Updated: 2026-12-20 21:05 UTC

| metric | value |
|---|---|
| windows scored | 18 |
| accuracy (all calls) | **38.9%** (coin-flip range at this n: 27–73%) |
| p-value vs coin flip | 0.827 |
| confident calls (\|p−0.5\|>0.02) | 15, accuracy 46.7% |
| binary contracts P&L (1 contract per confident call @ 0.51+0.0175 fee) | $-0.91 |
| perp P&L, confident calls (5.0 bps/side costs) | -357.2 bps |
| windows that went up | 39% |
| skipped (runner too late) | 12 |

_With only 18 windows, anything inside the coin-flip range is noise. You need ~1,000+ windows to tell 52% from 50%._

## Latest calls

| window (UTC) | call | p(up) | result | move |
|---|---|---|---|---|
| 12-20 21:00 | UP ★ | 0.5683 | ⏳ |  |
| 12-20 20:45 |  |  | skipped |  |
| 12-20 20:30 |  |  | skipped |  |
| 12-20 20:15 |  |  | skipped |  |
| 12-20 20:00 |  |  | skipped |  |
| 12-20 19:45 |  |  | skipped |  |
| 12-20 19:30 |  |  | skipped |  |
| 12-20 19:15 |  |  | skipped |  |
| 12-20 19:00 |  |  | skipped |  |
| 12-20 18:45 |  |  | skipped |  |
| 12-20 18:30 |  |  | skipped |  |
| 12-20 18:15 |  |  | skipped |  |
| 12-20 18:00 |  |  | skipped |  |
| 12-20 17:45 | DOWN ★ | 0.4715 | ✅ | -19.8 bps |
| 12-20 17:30 | DOWN ★ | 0.4769 | ✅ | -2.3 bps |
| 12-20 17:15 | DOWN ★ | 0.4507 | ✅ | -1.7 bps |
| 12-20 17:00 | DOWN ★ | 0.3903 | ❌ | +15.6 bps |
| 12-20 16:45 | DOWN ★ | 0.4198 | ❌ | +41.6 bps |
| 12-20 16:30 | DOWN ★ | 0.4792 | ❌ | +11.7 bps |
| 12-20 16:15 | DOWN ★ | 0.4579 | ✅ | -10.1 bps |
| 12-20 16:00 | DOWN | 0.4852 | ❌ | +37.2 bps |
| 12-20 15:45 | DOWN | 0.4919 | ❌ | +8.7 bps |
| 12-20 15:30 | DOWN ★ | 0.4472 | ✅ | -1.7 bps |
| 12-20 15:15 | DOWN ★ | 0.4329 | ❌ | +21.8 bps |

★ = confident call (the only ones that would be traded)
