"""Dip Rider: a long-only BTC 1-minute dip-buying bot for make.fun bars-replay/v1.

Strategy in one paragraph
-------------------------
The bot trades only CBBTC/USDC, long only, starting from 1,000 USDC of paper
money. It watches the close of every 1-minute bar and buys a fixed $100 clip
when two conditions hold at once: the last 10 closes fell at least DIP_BPS
(a short, sharp dip) while the last 60 closes did not fall more than
-TREND_BPS (the medium-term trend is not collapsing). Each $100 buy becomes
its own tracked lot inside the single open position. A lot is sold as soon as
any of its exits triggers: it gained TAKE_PROFIT_BPS, it lost
-STOP_LOSS_BPS, or it has been held for MAX_HOLD_BARS bars. At most one new
buy is sent per batch, and every lot that is due an exit is sold in the same
reply, so exits never queue behind each other.

Why this shape fits this market
-------------------------------
A full-size round trip pays about 26 bps in fees, slippage and pool impact,
so a trade must catch a move clearly larger than that. Small $100 clips keep
the pool-impact leg of that cost near 1.5 bps instead of 7 bps, and the
take-profit of 80 bps is roughly three times the round-trip cost of a clip.
One-minute closes on this window jitter with a ~7 bps standard deviation, so
a 10-bar dip of 22 bps is a real pullback, not noise, and in a window that
trends up the dips are the cheap entries. The 60-bar trend guard exists for
windows that do not trend up: when the last hour fell more than 100 bps the
bot stops adding exposure and lets the stop-losses do their work. The
240-bar hold cap stops a lot from sitting through a whole regime change.

All arithmetic is integer arithmetic on the protocol's integer prices and
micro-USDC amounts. There is no clock, no network, no randomness and no
floating point anywhere, so two runs on the same data answer every batch
with the same orders, byte for byte.

Parameters were chosen by sweeping them on the dev window and checking the
same values on two other recorded windows (the previous 24-hour window and
a 4-hour window). The chosen point sits inside a flat, profitable plateau:
moving the dip threshold, the take-profit or the stop-loss one step in either
direction keeps every window profitable. See VALIDATION.md for the numbers.
"""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "vendor"))

import makefun_bars

SYMBOL = "CBBTC"

# --- strategy parameters (all in basis points unless noted) -----------------
DIP_BPS = 22            # buy when the 10-bar close-to-close return <= -DIP_BPS
DIP_LEN = 10            # bars in the dip window
TREND_BPS = -100        # buy only when the 60-bar return >= TREND_BPS
TREND_LEN = 60          # bars in the trend window
TAKE_PROFIT_BPS = 80    # sell a lot once it is up this much from its fill
STOP_LOSS_BPS = -100    # sell a lot once it is down this much from its fill
MAX_HOLD_BARS = 240     # sell a lot once it has been held this many bars
CLIP_QUOTE_UNITS = 100_000_000   # $100 per buy, in micro-USDC (quote scale 6)
MAX_LOTS = 10           # at most ten $100 lots: never more than the $1,000 start
MAX_SLIPPAGE_BPS = 500  # 5%: far above any 1-minute gap, guards only against freak opens

BPS = 10_000


class Lot:
    """One $100 buy, tracked from its fill until its sell fills.

    ``uid`` is a counter that only grows, so a lot keeps its identity even
    while other lots are added or removed. ``qty`` and ``entry`` come from
    the fill the harness reports, never from an estimate: the entry price is
    the price the buy actually paid at the next bar's open. ``born`` is the
    seq of the batch that reported the fill, so the hold age counts bars
    since the lot really existed. ``exiting`` is set the moment a sell for
    this lot is sent, so the same lot is never sold twice while its sell is
    still travelling to the next bar's open.
    """

    __slots__ = ("uid", "qty", "entry", "born", "exiting")

    def __init__(self, uid, qty, entry, born):
        self.uid = uid
        self.qty = qty
        self.entry = entry
        self.born = born
        self.exiting = False

    def return_bps(self, price):
        """The lot's mark-to-market return against ``price``, in bps."""
        return (price - self.entry) * BPS // self.entry

    def age_bars(self, seq):
        """Bars held, counting from the batch that reported the fill."""
        return seq - self.born


class Book:
    """The bot's whole memory: close history plus the open lots.

    Everything here is rebuilt from the batches the harness sends, in the
    order they arrive. Close history is a plain list of integer closes, so
    the dip and trend returns below are exact integer ratios. Lots are kept
    in a list in fill order; a sell removes its lot by uid, never by
    position, so removing one lot can never disturb another.
    """

    def __init__(self):
        self.closes = []
        self.lots = []
        self.next_uid = 1
        # client_id -> uid, for sells that have been sent but not yet filled.
        self.pending_sells = {}

    def record_close(self, close):
        self.closes.append(close)

    def dip_bps(self):
        """Close-to-close return over the last DIP_LEN bars, in bps."""
        if len(self.closes) <= DIP_LEN:
            return None
        now = self.closes[-1]
        then = self.closes[-1 - DIP_LEN]
        return (now - then) * BPS // then

    def trend_bps(self):
        """Close-to-close return over the last TREND_LEN bars, in bps."""
        if len(self.closes) <= TREND_LEN:
            return None
        now = self.closes[-1]
        then = self.closes[-1 - TREND_LEN]
        return (now - then) * BPS // then

    def apply_fills(self, fills, seq):
        """Fold this batch's fills into the lots.

        A filled buy opens a lot at its fill price and quantity. A filled
        sell closes the lot its client_id was mapped to. A rejected sell
        frees its lot again: the lot is still held, only its ``exiting``
        flag clears, so it can be sold again on a later bar. A rejected buy
        changes nothing. Fills for client ids this bot never sent (the
        harness's own _flatten_ closes) are ignored.
        """
        for fill in fills:
            if fill.get("status") != "filled" and fill.get("status") != "rejected":
                continue
            side = fill.get("side")
            cid = fill.get("client_id")
            if side == "buy" and fill.get("status") == "filled":
                qty = int(fill["qty"])
                price = int(fill["price"])
                if qty > 0 and price > 0:
                    self.lots.append(Lot(self.next_uid, qty, price, seq))
                    self.next_uid += 1
            elif side == "sell":
                uid = self.pending_sells.pop(cid, None)
                if uid is None:
                    continue
                if fill.get("status") == "filled":
                    self.lots = [lot for lot in self.lots if lot.uid != uid]
                else:
                    for lot in self.lots:
                        if lot.uid == uid:
                            lot.exiting = False

    def open_lots(self):
        """Lots currently held (every lot in the list is open)."""
        return self.lots

    def due_exits(self, price, seq):
        """Lots whose take-profit, stop-loss or hold cap has triggered."""
        due = []
        for lot in self.lots:
            if lot.exiting:
                continue
            ret = lot.return_bps(price)
            if ret >= TAKE_PROFIT_BPS or ret <= STOP_LOSS_BPS:
                due.append(lot)
            elif lot.age_bars(seq) >= MAX_HOLD_BARS:
                due.append(lot)
        return due

    def can_buy(self, cash):
        """Room for one more $100 clip: fewer than MAX_LOTS and cash to pay."""
        return len(self.lots) < MAX_LOTS and cash >= CLIP_QUOTE_UNITS


BOOK = Book()


def on_batch(state, batch):
    """Decide the orders for one batch; the hello, batch, orders and bar flow.

    The shim has already folded this batch's bars and account into ``state``
    before this runs, so ``state.close`` is this bar's close and
    ``state.cash`` is the cash on hand. The orders returned here fill at the
    next bar's open, which is why every decision is made against the close
    just received and never against a price that has not happened yet.

    Order of work in each batch:
    1. Fold the fills the harness reports into the lot book, so the book
       always matches the account the harness just sent.
    2. Record this bar's close for the dip and trend windows.
    3. Sell every lot whose exit triggered, one sell order per lot.
    4. If no lot needed selling, there is room for another clip, the cash
       is there, the dip is deep enough and the trend is not collapsing,
       buy one $100 clip.
    5. Otherwise send nothing: holding cash is a legal answer, and a batch
       with no signal is a batch to sit out, not a batch to force a trade.
    """
    if state.warming_up:
        return []

    BOOK.apply_fills(batch.get("fills", []), state.seq)

    close = state.close(SYMBOL)
    if close is None:
        return []
    BOOK.record_close(close)

    orders = []

    # Exits first: a lot that has earned its take-profit or hit its stop is
    # sold now, at whatever the next open brings, rather than left to drift.
    # Every due lot is sold in this one reply; sells are independent orders
    # and the cap of 16 orders per reply is far above the 10 lots at most.
    for lot in BOOK.due_exits(close, state.seq):
        cid = state.client_id()
        BOOK.pending_sells[cid] = lot.uid
        lot.exiting = True
        orders.append(
            {
                "side": "sell",
                "client_id": cid,
                "symbol": SYMBOL,
                "qty": lot.qty,
                "max_slippage_bps": MAX_SLIPPAGE_BPS,
            }
        )
    if orders:
        return orders

    # Entries: one $100 clip, only on a fresh dip inside a survivable trend.
    # The dip is measured over the last 10 closes and the trend over the
    # last 60; both need enough history, which the None checks enforce.
    # The buy is skipped while any lot is mid-exit (orders above already
    # returned), so a batch never mixes a fresh buy with a pending sell.
    # Note the buy carries no client_id: the shim assigns one (o1, o2, ...),
    # and the fill that comes back is recognised as a buy by its side, so
    # every filled buy opens a lot without any id bookkeeping. Sells, by
    # contrast, name their client_id explicitly, because the fill of a sell
    # must be matched back to the exact lot it closes.
    dip = BOOK.dip_bps()
    trend = BOOK.trend_bps()
    if dip is None or trend is None:
        return []
    if dip > -DIP_BPS:
        return []
    if trend < TREND_BPS:
        return []
    if not BOOK.can_buy(state.cash):
        return []
    if state.weight_room(SYMBOL) < CLIP_QUOTE_UNITS:
        return []
    return [
        {
            "side": "buy",
            "symbol": SYMBOL,
            "notional_quote_units": CLIP_QUOTE_UNITS,
            "max_slippage_bps": MAX_SLIPPAGE_BPS,
        }
    ]


def on_hello(state):
    """Nothing to seed from hello: the strategy reads only bars and fills."""
    return None


def on_done(state, done):
    """Nothing to do at the end: the harness flattens the position itself."""
    return None


makefun_bars.run(on_batch, on_hello=on_hello, on_done=on_done)
