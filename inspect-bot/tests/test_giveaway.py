"""Offline tests for giveaway.py's rules."""
import datetime as dt
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import giveaway as gw  # noqa: E402
from announce import UK  # noqa: E402

NOW = dt.datetime(2026, 12, 1, 18, 0, tzinfo=UK)
T = int(NOW.timestamp())


class Length(unittest.TestCase):
    def test_durations(self):
        self.assertEqual(gw.parse_length("30m", NOW), T + 1800)
        self.assertEqual(gw.parse_length("2h", NOW), T + 7200)
        self.assertEqual(gw.parse_length("1h 30m", NOW), T + 5400)
        self.assertEqual(gw.parse_length("1d", NOW), T + 86400)
        self.assertEqual(gw.parse_length("2 days", NOW), T + 2 * 86400)
        self.assertEqual(gw.parse_length("90 mins", NOW), T + 5400)

    def test_times(self):
        self.assertEqual(gw.parse_length("fri 9pm", NOW), int(dt.datetime(2026, 12, 4, 21, tzinfo=UK).timestamp()))

    def test_refused(self):
        for t in ("soon", "0m", "15d", "", "2h and a bit"):
            self.assertIsNone(gw.parse_length(t, NOW), t)


class Pick(unittest.TestCase):
    def test_only_members_no_repeats(self):
        here = {1, 2, 3}.__contains__
        for _ in range(50):
            won = gw.pick([1, 2, 2, 3, 4], 2, here)
            self.assertEqual(len(won), 2)
            self.assertEqual(len(set(won)), 2)
            self.assertTrue(set(won) <= {1, 2, 3})

    def test_fewer_entries_than_winners_and_reroll(self):
        self.assertEqual(sorted(gw.pick([5, 6], 3, lambda u: True)), [5, 6])
        self.assertEqual(gw.pick([5, 6], 1, lambda u: True, exclude=[5]), [6])
        self.assertEqual(gw.pick([], 1, lambda u: True), [])


class Card(unittest.TestCase):
    base = {"n": 1, "prize": "KTM", "details": "", "ends": T + 60, "winners": 1, "host": 7, "entries": [1, 2]}

    def test_states(self):
        live = gw.card(dict(self.base))
        self.assertEqual((live.author.name, live.colour.value), ("🎉 GIVEAWAY", gw.COLOUR))
        self.assertIn("2", [f.value for f in live.fields])
        ended = gw.card(dict(self.base, ended=True, won=[1]))
        self.assertEqual(ended.author.name, "🎉 GIVEAWAY · ENDED")
        self.assertEqual(ended.fields[-1].value, "<@1>")
        self.assertTrue(gw.view(dict(self.base, ended=True)).children[0].disabled)
        self.assertEqual(gw.card(dict(self.base, cancelled=True)).author.name, "🎉 GIVEAWAY · CANCELLED")
