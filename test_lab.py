import unittest
from orderbook import Order, OrderBook, Side
from simulation import Config, Event, experiment, generate_events, run, summary


class BookTests(unittest.TestCase):
    def setUp(self):
        self.book = OrderBook()

    def test_best_price_then_fifo_and_partial_fill(self):
        for oid, px, qty in [("a", 102, 3), ("b", 101, 2), ("c", 101, 5)]:
            self.book.submit(Order(oid, oid, Side.SELL, px, qty))
        fills = self.book.submit(Order("t", "t", Side.BUY, 102, 4))
        self.assertEqual([(f.maker_id, f.price, f.qty) for f in fills],
                         [("b", 101, 2), ("c", 101, 2)])
        self.assertEqual(self.book.remaining("c"), 3)
        self.assertEqual(self.book.best(Side.SELL), 101)

    def test_bid_priority(self):
        self.book.submit(Order("a", "a", Side.BUY, 98, 3))
        self.book.submit(Order("b", "b", Side.BUY, 99, 2))
        self.book.submit(Order("c", "c", Side.BUY, 99, 3))
        fills = self.book.submit(Order("t", "t", Side.SELL, None, 4))
        self.assertEqual([(f.maker_id, f.qty) for f in fills], [("b", 2), ("c", 2)])

    def test_limit_remainder_resting_and_cancel(self):
        self.book.submit(Order("a", "a", Side.SELL, 101, 2))
        fills = self.book.submit(Order("t", "t", Side.BUY, 101, 4))
        self.assertEqual(sum(f.qty for f in fills), 2)
        self.assertEqual(self.book.best(Side.BUY), 101)
        self.assertEqual(self.book.cancel("t"), 2)
        self.assertIsNone(self.book.best(Side.BUY))
        self.assertEqual(self.book.cancel("t"), 0)

    def test_market_remainder_does_not_rest(self):
        self.book.submit(Order("a", "a", Side.SELL, 101, 1))
        self.assertEqual(sum(f.qty for f in self.book.submit(
            Order("t", "t", Side.BUY, None, 7))), 1)
        self.assertIsNone(self.book.best(Side.BUY))

    def test_non_crossing_limits(self):
        self.book.submit(Order("a", "a", Side.SELL, 101, 3))
        self.assertEqual(self.book.submit(Order("b", "b", Side.BUY, 100, 2)), [])
        self.assertEqual(self.book.depth(Side.BUY, 100), 2)

    def test_invalid_and_duplicate(self):
        for price, qty in [(0, 1), (100, 0), (100.5, 1), (100, 1.5)]:
            with self.assertRaises(ValueError):
                self.book.submit(Order("x", "x", Side.BUY, price, qty))
        self.book.submit(Order("x", "x", Side.BUY, 100, 1))
        with self.assertRaises(ValueError):
            self.book.submit(Order("x", "y", Side.BUY, 100, 1))

    def test_self_cross_is_atomic(self):
        self.book.submit(Order("a", "x", Side.SELL, 101, 3))
        with self.assertRaises(ValueError):
            self.book.submit(Order("b", "x", Side.BUY, None, 1))
        self.assertEqual(self.book.remaining("a"), 3)


class SimulationTests(unittest.TestCase):
    def test_reproducibility_and_prefix(self):
        self.assertEqual(generate_events(11, 10), generate_events(11, 20)[:10])
        self.assertEqual(experiment(2, 10, Config()), experiment(2, 10, Config()))

    def test_inventory_limit(self):
        for skewed in (False, True):
            for seed in range(10):
                result = run(generate_events(seed, 100), Config(max_inventory=5), skewed)
                self.assertLessEqual(result.max_abs_inventory, 5)
                self.assertGreaterEqual(result.fill_rate, 0)
                self.assertLessEqual(result.fill_rate, 1)

    def test_cash_pnl_fee_and_markout(self):
        # Bid at 998; one unit of external liquidity ahead, two maker lots
        # fill. Next mid 999; final liquidation at 997 with fee.
        result = run((Event(1000, 999, 1, 1, Side.SELL, 3),),
                     Config(fee_ticks=.25), False)
        self.assertEqual(result.maker_lots, 2)
        self.assertEqual(result.final_inventory, 2)
        self.assertAlmostEqual(result.mean_markout, 1)
        self.assertAlmostEqual(result.pnl, -3.0)

    def test_no_fill_with_queue_ahead(self):
        result = run((Event(1000, 1001, 5, 5, Side.BUY, 1),), Config(), False)
        self.assertEqual(result.maker_lots, 0)
        self.assertEqual(result.pnl, 0)

    def test_zero_skew_identical_paired_metrics(self):
        rows = experiment(5, 100, Config(skew_per_lot=0))
        for row in summary(rows):
            self.assertEqual(row["paired_delta"], 0)


if __name__ == "__main__":
    unittest.main()
