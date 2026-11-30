"""Offline tests for traderank.py and the trades v3 text in trades2.py."""
import asyncio
import datetime as dt
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import traderank as tr  # noqa: E402
import trades2 as t2  # noqa: E402

DAY0 = dt.datetime(2026, 12, 1, 12, 0, tzinfo=tr.UK).timestamp()


def trade(a, b, day=0, hour=0, status="confirmed", **kw):
    at = DAY0 + day * 86400 + hour * 3600
    return {"id": "1", "a": a, "b": b, "at": at, "done_at": at, "status": status, **kw}


class Counting(unittest.TestCase):
    def test_counts_both_sides(self):
        ts = [trade(1, 2), trade(3, 1, day=1)]
        self.assertEqual(tr.stats(ts, 1), (2, 2))
        self.assertEqual(tr.stats(ts, 2), (1, 1))

    def test_same_pair_once_a_day(self):
        ts = [trade(1, 2), trade(2, 1, hour=3), trade(1, 2, day=1)]
        self.assertEqual(tr.stats(ts, 1), (2, 1))

    def test_only_confirmed(self):
        ts = [trade(1, 2, status="pending"), trade(1, 3, status="declined"), trade(1, 4, status="expired")]
        self.assertEqual(tr.stats(ts, 1), (0, 0))

    def test_frozen_stops_the_count(self):
        ts = [trade(1, 2), trade(1, 3, day=2)]
        self.assertEqual(tr.stats(ts, 1, frozen_at=DAY0 + 86400), (1, 1))


class Ranks(unittest.TestCase):
    def test_needs_both_numbers(self):
        self.assertEqual(tr.tier(9, 9), -1)
        self.assertEqual(tr.tier(10, 4), -1)
        self.assertEqual(tr.tier(10, 5), 0)
        self.assertEqual(tr.tier(30, 6), 0)  # lots of trades, too few people
        self.assertEqual(tr.tier(25, 10), 1)
        self.assertEqual(tr.tier(50, 15), 2)
        self.assertEqual(tr.tier(500, 100), 2)

    def test_next_step(self):
        self.assertEqual(tr.next_step(12, 6), "⚪ Pro Trader · 13 more trades, 4 more people")
        self.assertEqual(tr.next_step(9, 5), "🟤 Certi Trader · 1 more trade")
        self.assertEqual(tr.next_step(10, 4), "🟤 Certi Trader · 1 more person")
        self.assertIsNone(tr.next_step(60, 20))

    def test_expiry(self):
        t = trade(1, 2, status="pending")
        self.assertFalse(tr.expired(t, t["at"] + 47 * 3600))
        self.assertTrue(tr.expired(t, t["at"] + 48 * 3600))
        self.assertFalse(tr.expired(trade(1, 2), DAY0 + 99 * 86400))


class Text(unittest.TestCase):
    def test_v3_starter(self):
        p = {"msg": 5, "by": 7, "at": DAY0, "status": "open", "v3": True}
        s = t2.starter_text(p, "🟤 **Certi Trader** · 12 trades")
        self.assertTrue(s.startswith("🟤 **Certi Trader** · 12 trades\n💬 **Offers here or in DMs.**"))
        self.assertIn("📸 Screenshot the offer screen", s)
        labels = [b.label for b in t2.starter_view(p).children]
        self.assertEqual(labels, ["Traded with someone", "All gone", "Report"])

    def test_old_listings_keep_done(self):
        p = {"msg": 5, "by": 7, "at": DAY0, "status": "open"}
        self.assertIn("press **✅ Done**", t2.starter_text(p))
        self.assertEqual([b.label for b in t2.starter_view(p).children], ["Done", "Report"])

    def test_trade_lines(self):
        t = trade(1, 2, status="pending", what="Jason")
        self.assertIn("Waiting for <@2> to confirm", t2.trade_text(t))
        self.assertEqual([b.label for b in t2.trade_view(t).children], ["Confirm trade", "Didn't happen"])
        t["status"] = "confirmed"
        self.assertEqual(t2.trade_text(t, "A: 1 trade · B: 3 trades"),
                         "✅ **Trade confirmed** · <@1> ↔ <@2> · Jason\n-# A: 1 trade · B: 3 trades")
        self.assertIsNone(t2.trade_view(t))
        t["status"] = "declined"
        self.assertIn("didn't happen", t2.trade_text(t))
        t["status"] = "expired"
        self.assertIn("within 48 h", t2.trade_text(t))


class FormLimits(unittest.TestCase):
    def test_new_forms_fit_discord(self):
        async def build():
            box, member = object(), type("M", (), {"display_name": "x"})()
            return [t2.TradeForm(box, "1"), t2.ReportForm(box, "1"), t2.UpholdForm(box, "1", 5),
                    t2.BanForm(box, member, True), t2.BanForm(box, member, False)]
        for form in asyncio.run(build()):
            self.assertLessEqual(len(form.title), 45)
            for item in form.walk_children():
                for attr in ("label", "text", "placeholder"):
                    v = getattr(item, attr, None)
                    if isinstance(v, str):
                        self.assertLessEqual(len(v), 100 if attr == "placeholder" else 45, (attr, v))


if __name__ == "__main__":
    unittest.main()
