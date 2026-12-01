# Dip Rider — BTC 24h Race Bot

[![make.fun](https://make.fun/badge/btc-race-24h-20261201-1800.svg)](https://make.fun/bounty/btc-race-24h-20261201-1800?utm_source=github&utm_medium=readme&utm_campaign=btc-race-24h-20261201-1800&ref=81228bnq)
[![rank](https://make.fun/badge/btc-race-24h-20261201-1800/zws0a929/btc-race-24h-20261201/rank.svg)](https://make.fun/bounty/btc-race-24h-20261201-1800?utm_source=github&utm_medium=readme&utm_campaign=btc-race-24h-20261201-1800&ref=81228bnq)
[![reward](https://make.fun/badge/btc-race-24h-20261201-1800/zws0a929/btc-race-24h-20261201/reward.svg)](https://make.fun/bounty/btc-race-24h-20261201-1800?utm_source=github&utm_medium=readme&utm_campaign=btc-race-24h-20261201-1800&ref=81228bnq)

A trend-filtered dip-buying bot for the make.fun competition
**btc-race-24h-20261201-1800**: it trades Coinbase Wrapped BTC (CBBTC) against
USDC on 1-minute bars, starting from 1,000 USDC, long only.

## Strategy

Buy a sharp 10-bar dip — 10-bar return at or below −22 bps — but only while
the 60-bar trend is not already deeply negative (60-bar return at or above
−100 bps). Each entry buys one 100 USDC clip, tracked as its own lot (at most
10 lots). A lot is sold when it is up 80 bps from its fill price, down 100 bps
(stop), or 240 bars old. At most one new buy per batch; exits never queue.

## Dev window score (grade-local, `--driver process`)

| Metric | Value |
|---|---|
| Net PnL | **+31.017106 USDC** |
| Trades | 162 |
| Win rate | 85.7% |
| Max drawdown | 1.4881% |
| Sharpe (per bar) | 0.0415 |
| Sortino | 0.0682 |
| Fees | 6.893827 USDC |
| Net PnL at 2x fees | +24.113728 USDC |
| Deterministic | reproduced byte for byte |
| Constraints | compliant (guardrails met, 0 rejected) |

- `action_log_sha256`: `3ffef6fdfc21050d77af216b919378d043281ee8902932cdcdd8b28348575623`
- `result_sha256`: `83b096a075c668d46066ec2a5a6cf0a902f124de2d591da25c6ef9c20159707c`

Out-of-sample (same main.py, no retuning): previous 24h window +$10.64
(115 trades), 4h window +$22.77 (98 trades). Neighbourhood sweep: 8 variants
all profitable (+$18.38 to +$33.02 on the dev window).

## Run

```sh
python3 -P -s main.py   # speaks agent-fun/bars-replay/v1 on stdin/stdout
```

Python 3.13, standard library only. The vendored SDK in `vendor/` is the
kit's `makefun_bars.py`, byte for byte.

## Files

- `main.py` — the bot
- `vendor/makefun_bars.py` — kit SDK shim (vendored, unmodified)
- `VALIDATION.md` — full local validation record
- `README.md`, `LICENSE`, `.gitignore`
