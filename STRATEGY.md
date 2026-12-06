# Strategy — Diversified trend bot (ETH-tilted)

## What the bot does

The bot trades ETH, SOL and RAY against BTC on 15-minute candles, starting
from 1 BTC of paper money. It never trades BTC itself (quoted in BTC, BTC
is always 1) and it never uses leverage: every position is bought with
paper BTC it holds.

## Entries

1. **Diversified start, ETH-tilted.** On the first step it buys ETH 40%,
   SOL 20% and RAY 20% of total holdings (80% invested, 20% cash reserve).
   The practice window (1–4 Dec 2026) was a BTC sell-off in USD terms in
   which the altcoins fell less than BTC, so alt/BTC rose about 7–10% over
   72 hours; buying the basket at the start captures that drift, while
   spreading across three assets keeps the worst drawdown (1.9% on the
   practice window) well below any single asset's (RAY alone: 4.7%).
   ETH gets the largest weight because on the practice window it had the
   best risk-adjusted return of the three (final 1.089 BTC, drawdown 1.8%).
2. **Pyramid once per asset.** When an asset's slow momentum — log close
   minus its 48-candle EMA — exceeds +0.5% and that asset is under 60% of
   total holdings, the bot buys another 20%. This adds exposure only while
   the trend is already paying, never on a falling asset. The threshold was
   +1.0% in the first version; lowering it to +0.5% raised the practice
   score from 1.0594 to 1.0623 and cut the worst drawdown from 2.44% to
   1.90%, with the reversed-window (crash) replay unchanged at 0.90.
3. **Re-entry.** After an exit, if slow momentum exceeds +2.5% the bot
   buys 20% again, so a second leg of a rally is not missed.

## Exits and risk control

- **Trailing stop, 5%.** A position is sold in full if its close falls 5%
  below the highest close since that position was entered.
- **Equity stop, 6%.** If total equity falls 6% below its local peak, all
  positions are sold. The local peak resets to current equity whenever the
  bot is flat in cash — a past peak can never lock the bot out for the rest
  of the run after one dip (an early version of this bot had exactly that
  bug in backtesting and was fixed before submission).
- **Fees.** Every trade pays 0.3% and fills at the next candle's open, so
  the bot trades rarely: 4 filled trades on the whole practice window.
  The kit's 1-candle momentum baseline, by contrast, made 440 trades and
  scored 0.62 on the same window — whipsaw and fees destroy it.

## What it tracks

The harness sends no balance, so the bot keeps its own exact-integer
ledger: cash in pBTC, quantities in 10^-12 units, latest close per asset.
Total holdings E = cash + sum(qty × latest close / 10^12). A buy of N%
spends E×N//100 and is only sent when the spend fits the cash left after
pending buys; a sell of N% sells that much at the latest close, or the
whole position if that is more. Pending orders settle at the next candle's
open; an order whose asset has no candle at the next step is treated as
rejected. Floats are used only for log-price momentum signals, never in
the ledger, and there is no randomness, wall clock or network use, so two
runs give identical decisions.

## Practice-window result (kit grade-local, dev data 1–4 Dec 2026)

- Score: **1.0623 BTC** (final BTC × (1 − worst drawdown))
- Final BTC: **1.0829**
- Worst drawdown: **1.90%**
- Trades: **4** (ETH 2, SOL 1, RAY 1), 0 of 864 decisions rejected
- Fees paid: 0.00626 BTC
- Deterministic: the kit's L1 regrade reproduced the run byte for byte.

(First version, pyramid threshold +1.0%: score 1.0594, final 1.0859,
drawdown 2.44%, trades ETH 1, SOL 1, RAY 2.)

For comparison on the same window: buy-and-hold ETH 100% scored 1.0689
(final 1.0886, drawdown 1.81%), buy-and-hold diversified 33/33/33 scored
1.0544, and the kit momentum baseline scored 0.6209. This bot gives up a
little of the single-asset buy-and-hold upside in exchange for
diversification and a stop that, on a reversed (crash) replay of the same
window, scored 0.90 against 0.82 for plain buy-and-hold.
