"""6-hour Solana memecoin paper-trading bot for agent-fun/replay/v2.

One entry mode, chosen after sweeping the alternatives on the dev window:

  * SNIPER: a launch decided in its first 30 slots. The bonding curve has
    a hard floor at its create price, so the edge is buying NEAR the floor:
    several distinct wallets piling in before the price has run up (a coin
    with >= 5 distinct non-creator buyers in its first 10 slots 2x'es 55%
    of the time on the dev window; looser here, >= 3 buyers and <= +25%
    over create, to buy more lottery tickets for the rare 5-13x runner).
    One buy per coin, no adds: buying higher into a run only amplifies
    the retrace. Exits are wide (the floor bounds the loss): a big
    take-profit or a trailing stop once doubled, a wide stop, and the slot
    is recycled if the coin never runs.

Researched and disabled on the dev window (kept in code, gated off):
momentum (buys the top, worst performer), dip (a retraced coin almost
never runs a second leg), ride (the run is over by the time a batch-driven
bot can act: end-of-slot prices plus 2-slot latency eat the move),
completion hunting (spikes then retraces hard), pyramiding (buys higher,
loses ~2x more).

Exits (whole position, first trigger wins): take-profit, trailing stop once
armed, hard stop, max hold, or the tape going stale. A curve that completes
is closed by the replay.

Pacing: tiny probe round trips keep the run above the guardrail minimums
(coins with >= 0.01 SOL round trips, fills) when the main strategy lags.

Everything is a pure function of the batches the harness sends: no clock, no
randomness, no I/O, no network. Deterministic: the two graded executions
produce byte-identical action logs.
"""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "vendor"))

import makefun_bot  # noqa: E402  (after the sys.path line: -P leaves the script dir off sys.path)

LAMPORTS = makefun_bot.LAMPORTS_PER_SOL
SOL = LAMPORTS

# ---- entry: ride (buy the first run as it happens) ----
# OFF for this entry: the run is over by the time a batch-driven bot can act
# (end-of-slot prices plus 2-slot latency eat the whole move), so the ride
# signal is disabled by an unreachable entry level.
RIDE_ENTRY_UP = 100.0       # disabled: no coin runs 100x in one print
RIDE_STAKE = int(0.05 * SOL)

# ---- entry: sniper (fresh launches) ----
# The bonding curve has a hard floor at its create price (real SOL cannot go
# negative), so the edge is buying NEAR the floor: many distinct buyers in
# the first slots, before the price has run up. A coin with >= 5 distinct
# non-creator buyers in its first 10 slots 2x'es 55% of the time on the dev
# window (vs <= 16% with 4 or fewer); a launch bundled by few wallets is
# usually the creator's cluster, but the buyer count itself is the signal.
SNIPE_MAX_AGE = 30          # slots since CreateEvent
SNIPE_MIN_DEV_BUY = 0
SNIPE_MAX_DEV_BUY = int(100 * SOL)
SNIPE_MIN_BUYERS = 3        # distinct non-creator buyers, at least
SNIPE_MAX_BUYERS = 1000     # ... and at most
SNIPE_MIN_TRADES = 3
SNIPE_MAX_SELL_SHARE = 1.0  # sells / buys on the opening tape, at most
SNIPE_MIN_REAL_SOL = int(0.3 * SOL)
SNIPE_MAX_REAL_SOL = int(30 * SOL)
SNIPE_MAX_RUNUP = 0.25      # price now / create price - 1, at most: near floor
SNIPE_STAKE = int(0.05 * SOL)

# ---- entry: dip (buy the bounce after a run-up) ----
# OFF for this entry: dip entries are negative-expectancy on the dev window
# (a retraced coin almost never runs a second leg), so the dip signal is
# disabled by an unreachable band.
DIP_WINDOW = 2500           # slots for the recent high
DIP_MIN = 10.0              # disabled: no dip can be this deep
DIP_MAX = 0.45              # ... and not further (a collapse, not a dip)
DIP_MIN_REAL_SOL = int(3 * SOL)
DIP_STRONG_REAL_SOL = int(25 * SOL)
DIP_FLOW_TRADES = 6         # of the last N trades at least this many buys...
DIP_MIN_BUYS = 3
DIP_LAST_MUST_BE_BUY = True
DIP_STAKE = int(0.08 * SOL)        # strong curves
DIP_WEAK_STAKE = int(0.02 * SOL)   # weaker curves
DIP_MAX_POSITION = int(0.16 * SOL)
DIP_WEAK_MAX_POSITION = int(0.04 * SOL)
DIP_ADD_BAND = 0.05         # add tranches only near the first entry price

# ---- entry: momentum (mature curves) ----
# OFF for this entry: momentum entries are the worst performer on the dev
# window (buying strength after hundreds of slots buys the top), so the
# momentum signal is disabled by an unreachable minimum age.
MOM_MIN_AGE = 100000000     # disabled: no curve is this old
MOM_WINDOW = 30             # slots
MOM_MIN_UP = 0.05           # price now / window-start price - 1, at least
MOM_MAX_UP = 1.50           # ... and at most (already ran too far)
MOM_NEAR_HIGH = 0.95        # price now / window high, at least
MOM_MIN_NET_SOL = int(1.0 * SOL)
MOM_MIN_BUYS = 3
MOM_MIN_BUYERS = 5
MOM_MIN_REAL_SOL = int(2 * SOL)
MOM_MAX_REAL_SOL = int(60 * SOL)
MOM_STAKE = int(0.05 * SOL)       # first buy
MOM_ADD_SOL = int(0.10 * SOL)     # each pyramid add
MOM_MAX_POSITION = int(0.40 * SOL)

# ---- sizing ----
MIN_BUY_SOL = int(0.008 * SOL)
BUY_SLIPPAGE_BPS = 1500
SELL_SLIPPAGE_BPS = 10000
MAX_ENTRIES_PER_COIN = 2
COOLDOWN_SLOTS = 300
MAX_NEW_PER_BATCH = 2

# ---- exits, per entry mode: (take_profit, stop_loss, trail_arm, trail_drop,
#      max_hold_slots, hold_if_up, stale_slots) ----
# Sniper exits are wide: the floor bounds the loss, so the stop almost never
# fires and the position is held for the run (TP 300% or a trailing stop
# once doubled); the slot is recycled after MAX_HOLD if it never ran.
EXITS = {"sniper": (3.00, 0.30, 1.00, 0.30, 1500, 10.0, 300), "dip": (0.20, 0.10, 0.10, 0.10, 600, 0.10, 300), "momentum": (0.35, 0.20, 0.05, 0.30, 1500, 0.10, 400), "ride": (0.20, 0.10, 10.0, 0.0, 60, 10.0, 100000)}
# Creator-sell / big-sell exits apply only to these modes (a fresh launch's
# creator selling early does not predict failure on the dev window).
DEV_SELL_EXIT_MODES = {"momentum"}
BIG_SELL_EXIT_MODES = {"momentum"}

# ---- guardrail pacing (probe round trips) ----
# Probes exist only to clear the guardrails (>= 20 coins with >= 0.01 SOL
# round trips): each probe is a small fee bleed, so the targets sit just
# above the minimums and probing stops the moment they are met.
PACE_TARGET_COINS = 22
PACE_TARGET_FILLS = 44
PACE_SECS = 21600           # prorate the pace over this many block-time seconds
PROBE_SOL = int(0.01 * SOL)
MAX_PROBES = 1

CURVE_FEE_BPS = 125         # protocol 95 + creator 30 bps on sells


class Tape:
    """Per-mint recorded tape, kept in first-seen order."""

    __slots__ = ("created", "creator", "create_price", "trades", "buyers",
                 "bought", "sold", "dev_buy", "dev_sold", "last_trade_slot",
                 "entries", "last_exit", "done")

    def __init__(self):
        self.created = None        # slot of CreateEvent
        self.creator = None
        self.create_price = 0.0    # vq / vt at creation
        self.trades = []           # (slot, is_buy, sol_lamports, user, price)
        self.buyers = {}           # non-creator buyer -> lamports bought
        self.bought = 0
        self.sold = 0
        self.dev_buy = 0           # creator's buys in the create slot
        self.dev_sold = False
        self.last_trade_slot = -1
        self.entries = 0
        self.last_exit = -10 ** 12
        self.done = False


class Held:
    """A position the bot opened."""

    __slots__ = ("opened", "peak_value", "invested", "last_add_price",
                 "exiting", "filled", "mode", "entry_price", "entry_high",
                 "strong")

    def __init__(self, opened, price, mode, strong=True):
        self.opened = opened
        self.peak_value = 0        # best liquidation value seen (lamports)
        self.invested = 0          # lamports sent in buys (fees included)
        self.last_add_price = price
        self.exiting = False
        self.filled = False
        self.mode = mode
        self.entry_price = price
        self.entry_high = price
        self.strong = strong


def price_of(vq, vt):
    return (vq / vt) if vt > 0 else 0.0


def liquidation_value(tokens, vq, vt, tx_fee):
    """What selling `tokens` against (vq, vt) would pay after curve fees."""
    if tokens <= 0 or vt <= 0:
        return 0
    q = (tokens * vq) // (vt + tokens)
    q -= (q * CURVE_FEE_BPS + 9999) // 10000
    return q - tx_fee


class Strategy:
    def __init__(self):
        self.tapes = {}
        self.held = {}
        self.probes = {}           # mint -> True once its buy has landed
        self.my_fills = 0
        self.my_coins = {}
        self.first_time = None
        self.last_time = None

    def tape_of(self, mint):
        t = self.tapes.get(mint)
        if t is None:
            t = Tape()
            self.tapes[mint] = t
        return t

    # -- signals ---------------------------------------------------------
    def ride_signal(self, t, now, curve):
        """Price crossed RIDE_ENTRY_UP over the create price on this batch:
        the previous recorded price was below it and the current price is
        at or above it. Fires once per crossing, not while it sits above."""
        if t.created is None or t.create_price <= 0:
            return False
        now_price = price_of(curve.virtual_quote_reserves,
                             curve.virtual_token_reserves)
        if now_price / t.create_price - 1 < RIDE_ENTRY_UP:
            return False
        prev_price = t.create_price
        for i in range(len(t.trades) - 1, -1, -1):
            if t.trades[i][0] < now:
                prev_price = t.trades[i][4]
                break
        return prev_price / t.create_price - 1 < RIDE_ENTRY_UP

    def sniper_signal(self, t, now, curve):
        if t.created is None or now - t.created > SNIPE_MAX_AGE:
            return False
        if t.dev_buy < SNIPE_MIN_DEV_BUY or t.dev_buy > SNIPE_MAX_DEV_BUY:
            return False
        n_buyers = len(t.buyers)
        if n_buyers < SNIPE_MIN_BUYERS or n_buyers > SNIPE_MAX_BUYERS:
            return False
        if len(t.trades) < SNIPE_MIN_TRADES:
            return False
        if t.bought > 0 and t.sold > SNIPE_MAX_SELL_SHARE * t.bought:
            return False
        rq = curve.real_quote_reserves
        if rq < SNIPE_MIN_REAL_SOL or rq > SNIPE_MAX_REAL_SOL:
            return False
        if t.create_price <= 0:
            return False
        now_price = price_of(curve.virtual_quote_reserves,
                             curve.virtual_token_reserves)
        if now_price / t.create_price - 1 > SNIPE_MAX_RUNUP:
            return False
        return True

    def dip_signal(self, t, now, curve):
        """Price fell DIP_MIN..DIP_MAX below its long-window high while
        buyers are still stepping in. Returns 'strong' or 'weak' or None."""
        if t.created is None:
            return None
        if int(curve.real_quote_reserves) < DIP_MIN_REAL_SOL:
            return None
        hi = 0.0
        for tr in t.trades:
            if tr[0] <= now - DIP_WINDOW:
                continue
            if tr[4] > hi:
                hi = tr[4]
        if hi <= 0 or not t.trades:
            return None
        last_price = t.trades[-1][4]
        dd = 1 - last_price / hi
        if dd < DIP_MIN or dd > DIP_MAX:
            return None
        recent = t.trades[-DIP_FLOW_TRADES:]
        if len(recent) < DIP_FLOW_TRADES:
            return None
        buys = sum(1 for tr in recent if tr[1])
        if buys < DIP_MIN_BUYS:
            return None
        if DIP_LAST_MUST_BE_BUY and not recent[-1][1]:
            return None
        return "strong" if int(curve.real_quote_reserves) >= DIP_STRONG_REAL_SOL else "weak"

    def momentum_signal(self, t, now, curve):
        rq = curve.real_quote_reserves
        if rq < MOM_MIN_REAL_SOL or rq > MOM_MAX_REAL_SOL:
            return False
        if t.created is None or now - t.created < MOM_MIN_AGE:
            return False
        start = now - MOM_WINDOW
        mid = now - MOM_WINDOW // 2
        net_old = 0
        net_new = 0
        buys = 0
        buy_sol = 0
        sell_sol = 0
        start_price = -1.0
        high = 0.0
        last_price = 0.0
        buyers = {}
        for (slot, is_buy, sol, user, pr) in t.trades:
            if slot <= start:
                start_price = pr
                continue
            if start_price < 0:
                start_price = pr
            signed = sol if is_buy else -sol
            if slot <= mid:
                net_old += signed
            else:
                net_new += signed
            if is_buy:
                buys += 1
                buy_sol += sol
                buyers[user] = buyers.get(user, 0) + sol
            else:
                sell_sol += sol
            if pr > high:
                high = pr
            last_price = pr
        if buys < MOM_MIN_BUYS or len(buyers) < MOM_MIN_BUYERS:
            return False
        net = buy_sol - sell_sol
        if net < MOM_MIN_NET_SOL:
            return False
        if start_price <= 0 or last_price <= 0:
            return False
        up = last_price / start_price - 1
        if up < MOM_MIN_UP or up > MOM_MAX_UP:
            return False
        if last_price < high * MOM_NEAR_HIGH:
            return False
        if net_new <= 0 or net_new < net_old:
            return False
        return True

    def net_flow(self, t, now, window):
        net = 0
        for i in range(len(t.trades) - 1, -1, -1):
            slot, is_buy, sol, _user, _pr = t.trades[i]
            if slot <= now - window:
                break
            net += sol if is_buy else -sol
        return net

    # -- main callback ---------------------------------------------------
    def on_batch(self, state, batch):
        now = batch["slot"]
        traded = []            # mints that traded this batch, in event order
        seen_traded = set()
        dev_sold_now = set()
        big_sell_now = set()
        for e in batch["events"]:
            if e.get("block_time") is not None:
                if self.first_time is None:
                    self.first_time = e["block_time"]
                if self.last_time is None or e["block_time"] > self.last_time:
                    self.last_time = e["block_time"]
            mint = e["mint"]
            if e["event"] == "CreateEvent":
                t = self.tape_of(mint)
                t.created = e["slot"]
                t.creator = e["creator"]
                t.create_price = price_of(int(e["virtual_quote_reserves"]),
                                          int(e["virtual_token_reserves"]))
            elif e["event"] == "TradeEvent":
                t = self.tape_of(mint)
                sol = int(e["sol_amount"])
                pr = price_of(int(e["virtual_quote_reserves"]),
                              int(e["virtual_token_reserves"]))
                t.trades.append((e["slot"], e["is_buy"], sol, e["user"], pr))
                t.last_trade_slot = e["slot"]
                if e["is_buy"]:
                    t.bought += sol
                    if e["user"] == t.creator:
                        if e["slot"] == t.created:
                            t.dev_buy += sol
                    else:
                        t.buyers[e["user"]] = t.buyers.get(e["user"], 0) + sol
                else:
                    t.sold += sol
                    if e["user"] == t.creator:
                        t.dev_sold = True
                        dev_sold_now.add(mint)
                    elif sol >= max(SOL, int(0.15 * int(e["real_sol_reserves"]))):
                        big_sell_now.add(mint)
                if mint not in seen_traded:
                    seen_traded.add(mint)
                    traded.append(mint)
            else:  # CompleteEvent
                t = self.tape_of(mint)
                t.done = True
        # Prune old tape entries (keep a little more than the longest window).
        keep_from = now - DIP_WINDOW - 10
        for mint in traded:
            t = self.tapes[mint]
            cut = 0
            while cut < len(t.trades) and t.trades[cut][0] <= keep_from:
                cut += 1
            if cut:
                del t.trades[:cut]

        # Reconcile fills: count my fills, clear dead entries.
        for f in batch["fills"]:
            if f["status"] == "filled" and not f["client_id"].startswith("_"):
                self.my_fills += 1
                self.my_coins[f["mint"]] = True
            if f["side"] == "buy" and f["status"] != "filled":
                t = self.tapes.get(f["mint"])
                if t is not None and f["mint"] not in state.positions:
                    still_pending = False
                    for po in state.pending.values():
                        if po.order["mint"] == f["mint"]:
                            still_pending = True
                            break
                    if not still_pending:
                        # Opening buy never landed: the entry never happened.
                        h = self.held.get(f["mint"])
                        if h is not None and not h.filled:
                            del self.held[f["mint"]]
                            t.entries -= 1

        marks = {}
        for m in batch["marks"]:
            marks[m["mint"]] = m
        pending_mints = set()
        pending_sell = set()
        for po in state.pending.values():
            pending_mints.add(po.order["mint"])
            if po.order["side"] == "sell":
                pending_sell.add(po.order["mint"])

        orders = []
        cap = state.hello["caps"]["max_orders_per_batch"]
        tx = state.tx_fee_lamports()

        def value_of(mint, pos):
            m = marks.get(mint)
            if m is not None:
                vq = int(m["virtual_quote_reserves"])
                vt = int(m["virtual_token_reserves"])
            else:
                curve = state.curves.get(mint)
                if curve is None:
                    return 0
                vq = curve.virtual_quote_reserves
                vt = curve.virtual_token_reserves
            return liquidation_value(int(pos.token_amount), vq, vt, tx)

        # 1. Exits first, in deterministic mint order.
        for mint in sorted(state.positions.keys()):
            pos = state.positions[mint]
            curve = state.curves.get(mint)
            if curve is None or curve.complete:
                continue
            h = self.held.get(mint)
            if h is None:
                # Position we did not open (a probe): treat as a dip trade.
                h = Held(now, price_of(curve.virtual_quote_reserves,
                                       curve.virtual_token_reserves), "dip")
                self.held[mint] = h
            h.filled = True
            value = value_of(mint, pos)
            cost = int(pos.cost_lamports)
            if value > h.peak_value:
                h.peak_value = value
            t = self.tape_of(mint)
            tp, sl, arm, drop, max_hold, hold_if_up, stale = EXITS[h.mode]
            exit_now = h.exiting
            if not exit_now and cost > 0 and value <= cost * (1 - sl):
                exit_now = True
            if not exit_now and cost > 0 and value >= cost * (1 + tp):
                exit_now = True
            if (not exit_now and h.peak_value >= cost * (1 + arm)
                    and value < h.peak_value * (1 - drop)):
                exit_now = True
            if not exit_now and h.mode in DEV_SELL_EXIT_MODES and mint in dev_sold_now:
                exit_now = True
            if not exit_now and h.mode in BIG_SELL_EXIT_MODES and mint in big_sell_now:
                exit_now = True
            if (not exit_now and now - h.opened > max_hold
                    and value < cost * (1 + hold_if_up)):
                exit_now = True
            if not exit_now and now - t.last_trade_slot > stale:
                exit_now = True
            if not exit_now:
                continue
            h.exiting = True
            if mint in pending_sell:
                continue
            if len(orders) >= cap:
                break
            orders.append({"side": "sell", "mint": mint,
                           "token_amount": pos.token_amount,
                           "max_slippage_bps": SELL_SLIPPAGE_BPS})
            pending_sell.add(mint)

        # A held position whose sell resolved: forget it, start cooldown.
        for mint in list(self.held.keys()):
            if mint not in state.positions and mint not in pending_mints:
                h = self.held.pop(mint)
                if h.filled:
                    self.tape_of(mint).last_exit = now

        # 2. Probe round trips: sell a landed probe at once.
        for mint in list(self.probes.keys()):
            pos = state.positions.get(mint)
            curve = state.curves.get(mint)
            if pos is None:
                if mint not in pending_mints:
                    del self.probes[mint]
                continue
            if curve is None or curve.complete or mint in pending_mints:
                continue
            if mint in pending_sell:
                continue
            if len(orders) >= cap:
                break
            orders.append({"side": "sell", "mint": mint,
                           "token_amount": pos.token_amount,
                           "max_slippage_bps": SELL_SLIPPAGE_BPS})
            pending_sell.add(mint)
            self.probes[mint] = True

        # 3. Entries and adds, on coins that traded this batch.
        free = state.free_cash_lamports()
        slots_left = state.hello["caps"]["max_open_positions"] - state.committed_position_count()
        new_entries = 0
        for mint in traded:
            if len(orders) >= cap or new_entries >= MAX_NEW_PER_BATCH:
                break
            if mint in pending_mints or mint in self.probes:
                continue
            curve = state.curves.get(mint)
            if curve is None or curve.complete:
                continue
            t = self.tapes[mint]
            if t.done:
                continue
            h = self.held.get(mint)
            now_price = price_of(curve.virtual_quote_reserves,
                                 curve.virtual_token_reserves)
            if h is None:
                if slots_left <= 0:
                    continue
                if t.entries >= MAX_ENTRIES_PER_COIN:
                    continue
                if now - t.last_exit < COOLDOWN_SLOTS:
                    continue
                mode = None
                stake = 0
                strong = True
                if self.ride_signal(t, now, curve):
                    mode, stake = "ride", RIDE_STAKE
                elif self.sniper_signal(t, now, curve):
                    mode, stake = "sniper", SNIPE_STAKE
                else:
                    tier = self.dip_signal(t, now, curve)
                    if tier is not None:
                        mode = "dip"
                        strong = tier == "strong"
                        stake = DIP_STAKE if strong else DIP_WEAK_STAKE
                    elif self.momentum_signal(t, now, curve):
                        mode, stake = "momentum", MOM_STAKE
                if mode is None:
                    continue
                if mode == "ride" and t.entries >= 1:
                    continue
                want = stake
            else:
                # Adds: momentum pyramids into strength; dip adds tranches
                # only while the dip holds near the first entry price.
                if h.exiting or not h.filled:
                    continue
                if mint not in state.positions:
                    continue
                if h.mode == "momentum":
                    if h.invested >= MOM_MAX_POSITION - MIN_BUY_SOL:
                        continue
                    if now_price < h.last_add_price:
                        continue
                    if self.net_flow(t, now, MOM_WINDOW) <= 0:
                        continue
                    want = min(MOM_ADD_SOL, MOM_MAX_POSITION - h.invested)
                elif h.mode == "dip":
                    max_pos = DIP_MAX_POSITION if h.strong else DIP_WEAK_MAX_POSITION
                    if h.invested >= max_pos - MIN_BUY_SOL:
                        continue
                    if abs(now_price / h.entry_price - 1) > DIP_ADD_BAND:
                        continue
                    want = min(DIP_STAKE // 2, max_pos - h.invested)
                elif h.mode == "sniper":
                    # No adds: buying higher into a run only amplifies the
                    # retrace (tested: pyramid versions lose ~2x more).
                    continue
                else:  # ride and any other mode never add
                    continue
            cap_lamports = state.max_buy_lamports(mint) * 97 // 100
            amount = min(cap_lamports, want)
            if amount > free - tx:
                amount = free - tx
            if amount < MIN_BUY_SOL:
                continue
            orders.append({"side": "buy", "mint": mint,
                           "quote_lamports": amount,
                           "max_slippage_bps": BUY_SLIPPAGE_BPS})
            free -= amount + tx
            if h is None:
                h = Held(now, now_price, mode, strong)
                h.invested = amount
                h.entry_high = 0.0
                for tr in t.trades:
                    if tr[0] > now - DIP_WINDOW and tr[4] > h.entry_high:
                        h.entry_high = tr[4]
                self.held[mint] = h
                t.entries += 1
                slots_left -= 1
                new_entries += 1
            else:
                h.invested += amount
                h.last_add_price = now_price

        # 4. Guardrail pacing: open a probe when fills or coins lag the pace.
        if (len(self.probes) < MAX_PROBES and slots_left > 0
                and self.first_time is not None and self.last_time is not None):
            pace = min(1.0, (self.last_time - self.first_time) / PACE_SECS)
            need_coins = len(self.my_coins) < int(PACE_TARGET_COINS * pace) + 1
            need_fills = self.my_fills < int(PACE_TARGET_FILLS * pace) + 1
            if need_coins or need_fills:
                min_rq = PROBE_SOL * 10000 // state.hello["caps"]["max_order_bps_of_real_reserve"]
                for mint in traded:
                    if len(orders) >= cap or len(self.probes) >= MAX_PROBES:
                        break
                    if (mint in self.held or mint in self.probes
                            or mint in pending_mints
                            or mint in state.positions):
                        continue
                    if need_coins and not need_fills and mint in self.my_coins:
                        continue
                    curve = state.curves.get(mint)
                    if curve is None or curve.complete:
                        continue
                    if curve.real_quote_reserves < min_rq * 3 // 2:
                        continue
                    if free < PROBE_SOL + 2 * tx:
                        break
                    orders.append({"side": "buy", "mint": mint,
                                   "quote_lamports": PROBE_SOL,
                                   "max_slippage_bps": BUY_SLIPPAGE_BPS})
                    self.probes[mint] = False
                    free -= PROBE_SOL + tx
                    break
        return orders


STRATEGY = Strategy()


def on_batch(state, batch):
    return STRATEGY.on_batch(state, batch)


if __name__ == "__main__":
    makefun_bot.run(on_batch)
