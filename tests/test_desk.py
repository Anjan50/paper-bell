import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from paperbell import broker, engine, learning, news
from paperbell import config as C
from paperbell import market as M
from paperbell import strategies as S


def bar(t, o, h, l, c, v=1000):
    return {"t": t, "o": o, "h": h, "l": l, "c": c, "v": v}


class Calendar(unittest.TestCase):
    def test_experiment_is_21_trading_days(self):
        days = M.trading_days(C.FIRST_DAY, C.LAST_DAY)
        self.assertEqual(len(days), 21)
        self.assertNotIn("2027-01-01", days)
        self.assertNotIn("2027-01-18", days)

    def test_new_york_clock(self):
        self.assertEqual(M.at("2026-12-30", "09:30"), 1798641000)

    def test_unfinished_candle_is_dropped(self):
        self.assertEqual(len(M.finished([bar(0, 1, 1, 1, 1), bar(300, 1, 1, 1, 1)], 300, 599)), 1)


class Broker(unittest.TestCase):
    def test_size_never_risks_more_than_the_budget(self):
        q = broker.size(10_000, 10_000, 100, 95, 0.01)
        self.assertEqual(q, 20)
        self.assertLessEqual(broker.size(10_000, 10_000, 100, 99.9, 0.01) * 100, 2_500)
        self.assertEqual(broker.size(10_000, 50, 100, 95, 0.01), 0)
        self.assertEqual(broker.size(10_000, 10_000, 100, 101, 0.01), 0)

    def test_limit_never_fills_before_it_was_placed_or_above_its_price(self):
        o = {"placed": 100, "expires": 1000, "limit": 50}
        self.assertIsNone(broker.fill_limit_buy(o, [bar(40, 49, 49, 48, 48)]))
        self.assertIsNone(broker.fill_limit_buy(o, [bar(160, 51, 52, 50.5, 51)]))
        self.assertIsNone(broker.fill_limit_buy(o, [bar(1000, 49, 49, 48, 48)]))
        self.assertEqual(broker.fill_limit_buy(o, [bar(160, 51, 52, 49, 51)]), (160, 50))
        self.assertEqual(broker.fill_limit_buy(o, [bar(160, 48, 52, 47, 51)]), (160, 48))

    def test_exits(self):
        p = {"checked": 100, "stop": 95, "target": 110}
        self.assertIsNone(broker.find_exit(p, [bar(40, 90, 120, 80, 100), bar(100, 100, 105, 96, 101)]))
        both = broker.find_exit(p, [bar(100, 100, 111, 94, 100)])
        self.assertEqual(both[2], "stop")
        self.assertAlmostEqual(broker.find_exit(p, [bar(100, 90, 91, 89, 90)])[1], 90 * (1 - C.SLIPPAGE))
        self.assertEqual(broker.find_exit(p, [bar(100, 109, 111, 108, 110)])[1:], (110, "target"))
        self.assertEqual(broker.find_exit({**p, "exit_at": 160}, [bar(160, 100, 101, 99, 100)])[2], "time")


class Strategies(unittest.TestCase):
    def opening(self):
        return [bar(0, 100, 101, 99.8, 100.5, 5000), bar(300, 100.5, 101, 100, 100.6, 5000), bar(600, 100.6, 101, 100.2, 100.7, 5000)]

    def test_opening_breakout_fires_once_on_the_first_close_above(self):
        b = self.opening() + [bar(900, 100.7, 101.4, 100.6, 101.2)]
        p = S.orb(b, 100, 5000, 9999)
        self.assertAlmostEqual(p["stop"], 100.4)
        self.assertIsNone(S.orb(b + [bar(1200, 101.2, 101.5, 101, 101.3)], 100, 5000, 9999))
        self.assertIsNone(S.orb(b, 100, 50_000, 9999), "quiet opening")
        self.assertIsNone(S.orb(b, 100, 5000, 1000), "too late in the day")

    def test_sleepy_stock_is_ignored(self):
        b = [bar(i, 100, 100.1, 99.9, 100) for i in range(250)]
        self.assertTrue(S.asleep(b))
        self.assertTrue(all(f(b) is None for f in S.SWING.values()))

    def test_every_reason_reads_without_error(self):
        facts = {"range_high": 1, "range_low": 1, "volume": 2, "gap": 3, "vwap": 1, "rsi": 4, "above200": 5, "fall5": -6, "day": 1, "gain3m": 30, "from20": .2}
        for k in S.INFO:
            self.assertGreater(len(S.why(k, facts)), 40)


class Learning(unittest.TestCase):
    def rows(self, results, strategy="dip", per_day=1, real=True):
        return [{"day": f"2027-01-{4 + i // per_day:02d}", "symbol": f"S{i}", "strategy": strategy, "kind": "swing", "mood": 1, "tone": 0, "sector": "Energy",
                 "confidence": 55, "r": r, "pnl": r * 100, "w": 1.0 if real else 0.5, "real": real} for i, r in enumerate(results)]

    def belief(self, rows):
        with tempfile.TemporaryDirectory() as d, mock.patch.object(C, "DATA", Path(d)):
            (Path(d) / "backtest-swing.json").write_text(json.dumps({"dip": {"trades": 100, "win_rate": 0.6, "avg_r": 0.03, "period": "x"}}))
            return learning.beliefs(rows)["dip"]

    def test_bad_results_shrink_then_pause_and_good_ones_recover(self):
        self.assertEqual(self.belief([])["status"], "full")
        self.assertEqual(self.belief(self.rows([-1] * 2))["status"], "half")
        bad = self.belief(self.rows([-1] * 9))
        self.assertEqual(bad["status"], "paused")
        self.assertLess(bad["win_chance"], 0.6)
        self.assertNotEqual(self.belief(self.rows([-1] * 9 + [1.5] * 12))["status"], "paused")

    def test_one_wild_day_cannot_pause_a_strategy(self):
        crash = self.belief(self.rows([-1] * 40, per_day=40))
        self.assertEqual(crash["status"], "half")
        self.assertLess(crash["own"], 0.25)

    def test_own_record_outweighs_the_backtest(self):
        self.assertGreater(self.belief(self.rows([1] * 15))["own"], 0.5)

    def test_patterns_need_several_days_before_they_count(self):
        strat = {"dip": {"win_chance": 0.5}}
        self.assertEqual({p["points"] for p in learning.patterns(self.rows([1] * 12, per_day=12), strat)}, {0})
        self.assertTrue(all(0 < p["points"] <= 6 for p in learning.patterns(self.rows([1] * 12), strat)))

    def test_a_trade_is_not_counted_twice(self):
        t = {"day": "2027-01-04", "symbol": "A", "bought": 1, "r": 1}
        self.assertEqual(len(learning.evidence([t], [{"day": "2027-01-04", "symbol": "A", "r": 1}, {"day": "2027-01-04", "symbol": "B", "r": -1}, {"day": "2027-01-04", "symbol": "C"}])), 2)

    def test_confidence_adds_up_and_is_capped(self):
        c, parts = engine.confidence({"win_chance": 0.5}, 1, -1, 99, [("My own record: rising market", 4)])
        self.assertEqual(c, sum(p[1] for p in parts))
        self.assertEqual(c, 64)


class News(unittest.TestCase):
    def test_tone(self):
        self.assertEqual((news.tone("Acme beats estimates"), news.tone("Acme sinks on probe"), news.tone("Acme holds event")), (1, -1, 0))


class Reasons(unittest.TestCase):
    def test_reason_matches_whole_words(self):
        self.assertIn("rates", news.reason("Fed holds rates steady").lower())
        self.assertIn("Chip", news.reason("New AI model launched"))
        self.assertIsNone(news.reason("Airline names a new chair"))


if __name__ == "__main__":
    unittest.main()
