"""BTC Ledger bot — diversified trend bot (ETH-tilted), standard library only.

Protocol (one JSON object per line each way, nothing else):
  In:  {"asset":"ETH","t":<close ms>,"open":"...","high":"...","low":"...","close":"...","volume":"0"}
       Prices are decimal integer strings in pBTC (10^-12 BTC) per whole unit.
       One line per asset per 15-minute step, in the order ETH, SOL, RAY.
  Out: {"action":"hold"} | {"action":"buy","pct":N} | {"action":"sell","pct":N}
       N is a whole number 20..100, percent of total holdings.

Ledger tracked internally (the harness sends no balance):
  cash in pBTC, qty in 10^-12 units, latest close per asset.
  value(q, p) = q * p // 10**12.  E = cash + sum(value(qty, latest close)).
  A buy of N spends E*N//100, fills at the next candle's open with a 0.3% fee;
  a sell of N sells E*N//100 worth at the latest close (or the whole position),
  fills at the next open with the same fee. Orders decided on the last step,
  or whose asset has no candle at the next step, never fill.

Strategy (see STRATEGY.md for the full reasoning):
  - Start diversified and ETH-tilted: buy ETH 40%, SOL 20%, RAY 20% of total
    holdings on the first step (80% invested, 20% cash reserve).
  - Pyramid once per asset: +20% when slow momentum (log close vs EMA48)
    exceeds +0.5%, while exposure stays under 60%.
  - Trailing stop: sell 100% if the close falls 5% below the peak since entry.
  - Equity stop: sell 100% if equity falls 6% below its local peak (the peak
    resets to equity whenever the bot is flat in cash, so one dip can never
    lock the bot out for the rest of the run).
  - Re-entry: after an exit, buy 20% again if slow momentum exceeds +2.5%.

Deterministic: no randomness, no wall clock, no network, no float in the
ledger (floats are used only for log-price momentum signals).
"""

import json
import math
import sys

STEP_MS = 15 * 60_000
PBTC = 10**12
ASSETS = ("ETH", "SOL", "RAY")

INIT_PCT = {"ETH": 40, "SOL": 20, "RAY": 20}
ADD_PCT = 20
ADD_THR = 0.005       # slow momentum above which to pyramid once per asset
REENTER_THR = 0.025   # slow momentum above which to re-enter after an exit
TRAIL = 0.05          # trailing stop, fraction below peak since entry
STOP_DD = 0.06        # equity stop, fraction below local peak
SLOW = 48             # EMA length (candles) for slow momentum
MAX_EXPOSURE = 60     # percent of total holdings per asset

HOLD = {"action": "hold"}


class Bot:
    def __init__(self):
        self.cash = PBTC
        self.qty = {a: 0 for a in ASSETS}
        self.latest = {a: None for a in ASSETS}
        self.pending = {a: None for a in ASSETS}  # (side, spend_or_qty, t_decided)
        self.hist = {a: [] for a in ASSETS}       # log closes
        self.ema = {}
        self.held = {a: False for a in ASSETS}
        self.peak_entry = {}
        self.added = {a: False for a in ASSETS}
        self.peak_local = 1.0  # equity peak (BTC) while invested
        self.last_t = None
        self.first_t = None

    def pending_buy_spend(self):
        return sum(p[1] for p in self.pending.values()
                   if p is not None and p[0] == "buy")

    def pending_sell_qty(self, asset):
        p = self.pending[asset]
        return p[1] if p is not None and p[0] == "sell" else 0

    def equity(self):
        e = self.cash
        for a in ASSETS:
            if self.latest[a] is not None and self.qty[a]:
                e += self.qty[a] * self.latest[a] // PBTC
        return e

    def decide(self, line):
        try:
            c = json.loads(line)
        except (ValueError, RecursionError):
            return HOLD
        if not isinstance(c, dict):
            return HOLD
        asset, t, open_, close = c.get("asset"), c.get("t"), c.get("open"), c.get("close")
        if asset not in ASSETS or type(t) is not int:
            return HOLD
        if not (isinstance(open_, str) and open_.isascii() and open_.isdigit()
                and isinstance(close, str) and close.isascii() and close.isdigit()):
            return HOLD
        if len(open_) > 20 or len(close) > 20:
            return HOLD
        o, k = int(open_), int(close)
        if o <= 0 or k <= 0:
            return HOLD

        if self.first_t is None:
            self.first_t = t
        # Once per step, refresh the local equity peak (equity as of last step's closes).
        if self.last_t != t:
            self.last_t = t
            eq = self.equity() / PBTC
            if any(self.held.values()):
                self.peak_local = max(self.peak_local, eq)
            else:
                self.peak_local = eq

        # Settle this asset's pending order: it fills at this candle's open only
        # when this is the very next step; a later line means no candle next step.
        pend = self.pending[asset]
        if pend is not None:
            if t == pend[2] + STEP_MS:
                if pend[0] == "buy":
                    spend = pend[1]
                    q = (spend * 9970 // 10000) * PBTC // o
                    if q > 0:
                        self.cash -= spend
                        self.qty[asset] += q
                else:
                    q = pend[1]
                    gross = q * o // PBTC
                    self.cash += gross * 9970 // 10000
                    self.qty[asset] -= q
            self.pending[asset] = None

        self.latest[asset] = k
        self.hist[asset].append(math.log(k))
        if asset not in self.ema:
            self.ema[asset] = self.hist[asset][-1]
        else:
            a = 2 / (SLOW + 1)
            self.ema[asset] += a * (self.hist[asset][-1] - self.ema[asset])
        mom = math.exp(self.hist[asset][-1] - self.ema[asset]) - 1

        E = self.equity()

        # Initial diversified entry on the first step.
        if t == self.first_t and not self.held[asset]:
            self.held[asset] = True
            self.peak_entry[asset] = k
            return self._buy(asset, E, INIT_PCT[asset])

        if self.held[asset]:
            self.peak_entry[asset] = max(self.peak_entry[asset], k)
            eq = self.equity() / PBTC
            if eq / self.peak_local < 1 - STOP_DD:
                return self._exit(asset, E)
            if k < self.peak_entry[asset] * (1 - TRAIL):
                return self._exit(asset, E)
            exp_now = self.qty[asset] * k // PBTC / E * 100 if E else 0
            if not self.added[asset] and mom > ADD_THR and exp_now < MAX_EXPOSURE:
                self.added[asset] = True
                return self._buy(asset, E, ADD_PCT)
            return HOLD

        # Not held: re-enter on strong momentum.
        if mom > REENTER_THR:
            self.held[asset] = True
            self.peak_entry[asset] = k
            return self._buy(asset, E, 20)
        return HOLD

    def _buy(self, asset, E, pct):
        spend = E * pct // 100
        if spend <= 0 or spend > self.cash - self.pending_buy_spend():
            return HOLD
        self.pending[asset] = ("buy", spend, self.last_t)
        return {"action": "buy", "pct": pct}

    def _exit(self, asset, E):
        self.held[asset] = False
        self.added[asset] = False
        want = E * 100 // 100
        q = want * PBTC // self.latest[asset]
        avail = self.qty[asset] - self.pending_sell_qty(asset)
        if q >= avail:
            q = avail
        if q <= 0:
            return HOLD
        self.pending[asset] = ("sell", q, self.last_t)
        return {"action": "sell", "pct": 100}


def main():
    bot = Bot()
    src = sys.stdin.buffer
    out = sys.stdout
    while True:
        raw = src.readline()
        if not raw:
            return
        line = raw.decode("utf-8", errors="replace").rstrip("\r\n")
        out.write(json.dumps(bot.decide(line), separators=(",", ":")) + "\n")
        out.flush()


main()
