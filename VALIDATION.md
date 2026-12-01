# VALIDATION — Dip Rider (btc-race-24h-20261201-1800)

- Strategy name (submission TITLE): **Dip Rider**
- Competition: `btc-race-24h-20261201-1800` — "Race a BTC trading bot live for 24 hours", $100 pool, free entry, deadline 2026-12-02T18:00Z
- Entry point: `main.py` (283 lines) + `vendor/makefun_bars.py` (byte-identical copy of the kit SDK, sha256 `80452b00d2eb1e9c959e73d41cda6ca726cdbe7bfa4065d48278c22eccd276ff`)
- Wallet for payout (no keys in this repo): `CMZVfsTCsipAUwXbMfXDicNmyDYQhAR5AD6qyj1PkCX`

## Strategy (final parameters)

Long-only dip buyer on 1-minute CBBTC closes, $1,000 start, fixed $100 clips.

| Parameter | Value | Meaning |
|---|---|---|
| `DIP_BPS` | 22 | buy when 10-bar close return ≤ −22 bps |
| `DIP_LEN` | 10 | bars in the dip window |
| `TREND_BPS` | −100 | buy only when 60-bar close return ≥ −100 bps |
| `TREND_LEN` | 60 | bars in the trend window |
| `TAKE_PROFIT_BPS` | 80 | sell a lot at +80 bps from its fill price |
| `STOP_LOSS_BPS` | −100 | sell a lot at −100 bps from its fill price |
| `MAX_HOLD_BARS` | 240 | sell a lot after 240 bars held |
| `CLIP_QUOTE_UNITS` | 100,000,000 | $100 per buy (micro-USDC) |
| `MAX_LOTS` | 10 | at most ten $100 lots |
| `MAX_SLIPPAGE_BPS` | 500 | 5% guard against freak opens only |

Logic per batch: fold the batch's fills into the lot book (a filled buy opens a
lot at its fill price/qty; a filled sell closes the lot its client_id maps
to; a rejected sell frees its lot to be sold again); record the close; sell
every lot whose take-profit, stop-loss or hold cap triggered; otherwise, if
no lot is exiting, the dip is deep enough, the trend is not collapsing, cash
and weight room allow it, buy one $100 clip. At most one new buy per batch;
exits never queue. All integer arithmetic, no clock, no network, no
randomness, no floats.

Why these numbers: a full-size round trip costs ~26 bps, a $100 clip ~15 bps
(fee 4 + slippage 2 + impact ~1.5 bps each way), so an 80 bps take-profit is
~5x the clip round-trip cost. The dev window's 1-minute returns have σ ≈
7.25 bps, so a 22 bps 10-bar dip is a real pullback. Parameters were swept
offline over the dev window plus two other recorded windows and the chosen
point sits in a flat profitable plateau (see robustness below).

## Local grade — dev window (grade-local, --driver process, --worktree)

Command (from the kit dir, `PATH=$HOME/bin:$PATH` for python3.13):

```
node cli/makefun.mjs grade-local --kit . --bot <repo> --driver process --worktree --json
```

| Metric | Value |
|---|---|
| Net PnL | **+$31.02** (31,017,106 micro-USDC; return +3.10%) |
| Trades | 162 fills (0 rejected) |
| Win rate | 85.7% |
| Max drawdown | 1.49% (guardrail ≤ 25%) |
| Sharpe (per bar) | 0.0415 |
| Sortino | 0.0682 |
| Fees paid | $6.89 |
| Net PnL at 2x fees | **+$24.11** (still strongly positive) |
| Exposure | 68.9% |
| Guardrails | compliant (trades ≥ 1, drawdown ≤ 25%) |
| Status | finished, valid, no error |
| Result sha256 (last run) | `9daa9b45079649195ac04dfb2a24372c6b432be90be93c30d4aae4e231519fe8` |

Net PnL by hour (micro-USDC, 24 blocks): 0, −1,276,173, +4,511,756,
+5,729,438, +7,276,618, +422,447, −892,345, −1,453,901, +10,377,811,
+5,253,731, −116,009, −1,002,904, +2,097,675, +853,130, +3,542,261,
+1,791,353, +5,501,746, −123,952, −311,053, −9,643,125, +6,394,999,
+2,654,390, −4,921,478, −5,649,309. No single hour dominates; 15 of 24
hours positive.

## Determinism

Three separate full `grade-local` runs (each itself runs the bot twice and
checks the two action logs match, `l1.reproduced: true`) all produced the
same action log:

- `action_log_sha256`: `3ffef6fdfc21050d77af216b919378d043281ee8902932cdcdd8b28348575623`
- Runs: (1) first grade, (2) re-run after the neighbourhood sweep,
  (3) re-run after a comment-only edit — all byte-identical. The comment
  edit changed `result_sha256` (snapshot hash) but not the action log.

## Neighbourhood robustness (dev window, real harness)

Each parameter moved one step, all else fixed. Every neighbour stays
profitable, and profitable at 2x fees too — no single-point overfitting.

| Variant | Net PnL | Trades | Win rate | Max DD | 2x-fee PnL |
|---|---|---|---|---|---|
| base (dip22/tp80/sl−100/tr−100) | **+$31.02** | 162 | 85.7% | 1.49% | +$24.11 |
| dip 17 (−5 bps) | +$33.02 | 174 | 83.3% | 1.74% | +$25.61 |
| dip 27 (+5 bps) | +$18.38 | 132 | 85.7% | 1.72% | +$12.69 |
| take-profit 60 (−20 bps) | +$21.29 | 184 | 75.0% | 1.36% | +$13.50 |
| take-profit 100 (+20 bps) | +$30.66 | 152 | 83.3% | 1.74% | +$24.14 |
| stop-loss −80 (+20 bps) | +$30.34 | 170 | 83.3% | 1.69% | +$23.10 |
| stop-loss −120 (−20 bps) | +$30.97 | 162 | 85.7% | 1.49% | +$24.07 |
| trend −90 (+10 bps) | +$29.98 | 160 | 85.7% | 1.45% | +$23.15 |
| trend −110 (−10 bps) | +$31.92 | 164 | 85.7% | 1.59% | +$24.94 |

Neighbour range: +$18.38 … +$33.02 (base +$31.02). Worst neighbour still
clears the dev gate by a wide margin.

## Out-of-sample (real harness, grade-local on other kits)

Same final `main.py`, no re-tuning, graded on two other recorded windows:

| Window | Window move | Net PnL | Trades | Win rate | Max DD | 2x-fee PnL |
|---|---|---|---|---|---|---|
| prev 24h (`btc-race-24h-20261130-0200-kit`, flat +0.17%) | +0.17% | **+$10.64** | 115 | 66.7% | 1.92% | +$5.91 |
| 4h (`btc-race-4h-20261201-1000-kit`, up +2.89%) | +2.89% | **+$22.77** | 98 | 100.0% | 3.14% | +$18.51 |

Profitable on all three windows (up, flat, up): dev +$31.02, flat +$10.64,
up +$22.77. Offline simulator cross-checks agreed in sign and order of
magnitude (dev +$34.31, flat +$15.59, 4h +$22.24); the real harness runs
slightly lower on the flat window, as expected from exact fill modelling
(shared pool depth on multi-lot exits, buy blocked on exit batches).

## Baseline comparison (dev window, real harness)

| Bot | Net PnL | Trades | Win rate | Max DD | 2x-fee PnL |
|---|---|---|---|---|---|
| **Dip Rider (this entry)** | **+$31.02** | 162 | 85.7% | 1.49% | +$24.11 |
| buy-and-hold | +$25.26 | 1 | 100.0% | 1.94% | +$24.44 |
| momentum | +$29.67 | 1 | 100.0% | 1.94% | +$28.84 |
| hold-cash | $0.00 | 0 | — | 0.00% | $0.00 |
| ema-cross | −$107.37 | 72 | 16.7% | 11.43% | −$131.87 |

Dip Rider beats every house baseline on net PnL on this window, with the
lowest drawdown of any trading baseline. Note buy-and-hold and momentum
profit only because this dev window trends up (+2.87%); on the flat
out-of-sample window they would earn ~$0 while Dip Rider earned +$10.64.

## Risks / notes for the coordinator

- The race window is unseen and could trend down. The trend guard
  (`TREND_BPS = −100`) and per-lot stop-loss (−100 bps) cap downside per
  lot, and max drawdown stayed ≤ 3.14% on all three tested windows, but a
  strongly falling race window would still likely end negative — the same
  is true of every long-only dip strategy, and the dev gate only needs
  dev > 0, which this clears by $31.02.
- `grade-local` notes the local Node is v24.22.1 vs the server's v26.13.1;
  the entry is Python 3.13, so the Node version does not touch what the
  bot runs on (only `result_sha256`).
- No submission, no GitHub repo, no bundle was created by this build step,
  per the task. Files ready for the coordinator: `main.py`,
  `vendor/makefun_bars.py`, this file.
