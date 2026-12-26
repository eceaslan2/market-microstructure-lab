"""Paired synthetic experiment: inventory-neutral vs inventory-skewed quotes.

Reference mid and external flow are generated independently of the maker's
policy; both policies replay the same immutable sequence. No live trading.
"""
from dataclasses import dataclass
from random import Random
from math import sqrt
from statistics import mean, stdev
import argparse
import csv
from orderbook import Order, OrderBook, Side


@dataclass(frozen=True)
class Event:
    mid: int
    next_mid: int
    bid_depth: int
    ask_depth: int
    aggressor: Side
    qty: int


@dataclass(frozen=True)
class Config:
    half_spread: int = 2
    lot: int = 3
    max_inventory: int = 15
    fee_ticks: float = 0.1
    skew_per_lot: float = 0.2
    impact_probability: float = 0.65

    def __post_init__(self):
        if (type(self.half_spread) is not int or type(self.lot) is not int
            or type(self.max_inventory) is not int or self.half_spread < 1
            or not 1 <= self.lot <= self.max_inventory or self.fee_ticks < 0
            or self.skew_per_lot < 0 or not 0 <= self.impact_probability <= 1):
            raise ValueError("invalid configuration")


@dataclass(frozen=True)
class Result:
    pnl: float
    inventory_rms: float
    max_abs_inventory: int
    final_inventory: int
    maker_lots: int
    fill_rate: float
    drawdown: float
    mean_markout: float


def generate_events(seed: int, n: int, impact_probability: float = .65) -> tuple[Event, ...]:
    """Synthetic unit-tick price path; aggressor direction predicts next move
    with configured probability, giving the maker an adverse-selection stress.
    """
    if n < 1 or not 0 <= impact_probability <= 1:
        raise ValueError("invalid number of events or impact probability")
    rng = Random(seed)
    mid = 10000
    events = []
    for _ in range(n):
        side = rng.choice((Side.BUY, Side.SELL))
        direction = 1 if side == Side.BUY else -1
        bid_depth, ask_depth = rng.randint(1, 5), rng.randint(1, 5)
        qty = rng.randint(1, 8)
        magnitude = rng.choices((0, 1, 2, 4), weights=(2, 5, 2, 1))[0]
        move = magnitude * direction * (1 if rng.random() < impact_probability else -1)
        next_mid = max(100, mid + move)
        events.append(Event(mid, next_mid, bid_depth, ask_depth, side, qty))
        mid = next_mid
    return tuple(events)


def run(events: tuple[Event, ...], config: Config, skewed: bool) -> Result:
    if not events:
        raise ValueError("events cannot be empty")
    cash = 0.0
    inventory = 0
    peak = 0.0
    drawdown = 0.0
    inventories = []
    maker_lots = quoted_lots = 0
    markout_sum = 0.0
    for event in events:
        book = OrderBook()
        # External queue is present before the maker arrives; its baseline
        # quotes define competition, independent of the maker policy.
        b, a = event.mid - config.half_spread, event.mid + config.half_spread
        book.submit(Order("ext-bid", "external", Side.BUY, b, event.bid_depth))
        book.submit(Order("ext-ask", "external", Side.SELL, a, event.ask_depth))
        # Long inventory lowers the reservation price, favouring sells.
        # Clamp shift so neither quote crosses the standing external market.
        shift = round(config.skew_per_lot * inventory) if skewed else 0
        shift = max(-(config.half_spread - 1), min(config.half_spread - 1, shift))
        bid, ask = b - shift, a - shift
        buy_qty = min(config.lot, config.max_inventory - inventory)
        sell_qty = min(config.lot, config.max_inventory + inventory)
        if buy_qty:
            book.submit(Order("mm-bid", "maker", Side.BUY, bid, buy_qty))
        if sell_qty:
            book.submit(Order("mm-ask", "maker", Side.SELL, ask, sell_qty))
        quoted_lots += buy_qty + sell_qty
        for fill in book.submit(Order("flow", "flow", event.aggressor, None, event.qty)):
            if fill.maker != "maker":
                continue
            sign = 1 if fill.taker_side == Side.SELL else -1
            inventory += sign * fill.qty
            cash -= sign * fill.qty * fill.price + config.fee_ticks * fill.qty
            maker_lots += fill.qty
            markout_sum += sign * (event.next_mid - fill.price) * fill.qty
        # Mark immediately after the exogenous price move.
        assert abs(inventory) <= config.max_inventory
        inventories.append(inventory)
        equity = cash + inventory * event.next_mid
        peak = max(peak, equity)
        drawdown = max(drawdown, peak - equity)
    # Force-close remaining position at external half-spread + fees;
    # assume enough external depth for this final stress liquidation.
    final_mark = cash + inventory * events[-1].next_mid
    pnl = final_mark - abs(inventory) * (config.half_spread + config.fee_ticks)
    drawdown = max(drawdown, peak - pnl)
    return Result(pnl, sqrt(mean(q*q for q in inventories)),
                  max(abs(q) for q in inventories), inventory, maker_lots,
                  maker_lots / quoted_lots, drawdown,
                  markout_sum / maker_lots if maker_lots else 0.0)


def experiment(seeds: int, events_per_seed: int, config: Config):
    if seeds < 2:
        raise ValueError("at least two independent seeds required")
    rows = []
    for seed in range(seeds):
        path = generate_events(seed, events_per_seed, config.impact_probability)
        for label, skewed in (("symmetric", False), ("inventory_skewed", True)):
            result = run(path, config, skewed)
            rows.append({"seed": seed, "policy": label, **result.__dict__})
    return rows


def summary(rows):
    a = [r for r in rows if r["policy"] == "symmetric"]
    b = [r for r in rows if r["policy"] == "inventory_skewed"]
    assert [r["seed"] for r in a] == [r["seed"] for r in b]
    metrics = ["pnl", "inventory_rms", "max_abs_inventory", "maker_lots",
               "fill_rate", "drawdown", "mean_markout"]
    result = []
    for metric in metrics:
        diffs = [y[metric] - x[metric] for x, y in zip(a, b)]
        delta = mean(diffs)
        # Normal-approximation CI across independent paired simulation seeds.
        half = 1.96 * stdev(diffs) / sqrt(len(diffs))
        result.append(dict(metric=metric, symmetric=mean(x[metric] for x in a),
                           inventory_skewed=mean(y[metric] for y in b),
                           paired_delta=delta, ci_low=delta-half, ci_high=delta+half))
    return result


def write_csv(path, rows):
    with open(path, "w", newline="", encoding="utf-8") as out:
        writer = csv.DictWriter(out, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seeds", type=int, default=100)
    parser.add_argument("--events", type=int, default=1000)
    parser.add_argument("--fee", type=float, default=.1)
    parser.add_argument("--impact", type=float, default=.65)
    parser.add_argument("--prefix", default="results")
    args = parser.parse_args()
    cfg = Config(fee_ticks=args.fee, impact_probability=args.impact)
    rows = experiment(args.seeds, args.events, cfg)
    stats = summary(rows)
    write_csv(args.prefix + "_runs.csv", rows)
    write_csv(args.prefix + "_summary.csv", stats)
    print(f"{args.seeds} paired paths × {args.events} events; fee={cfg.fee_ticks} ticks/lot")
    print(f"{'metric':22} {'symmetric':>12} {'skewed':>12} {'delta':>12} {'95% CI':>26}")
    for s in stats:
        print(f"{s['metric']:22} {s['symmetric']:12.3f} {s['inventory_skewed']:12.3f} "
              f"{s['paired_delta']:12.3f} [{s['ci_low']:10.3f}, {s['ci_high']:10.3f}]")


if __name__ == "__main__":
    main()
