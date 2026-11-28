"""Offline tests for trades.py's rules (no Discord connection)."""
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace as NS

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import trades as tr  # noqa: E402

NOW = 1_800_000_000.0


def member(id=1, verified=True):
    return NS(id=id, roles=[NS(name="Verified")] if verified else [])


class Items(unittest.TestCase):
    def test_lines_bullets_repeats(self):
        self.assertEqual(tr.items("- Ducati V4\n\n• yamaha r1\n  Yamaha R1 \n*  KTM  Duke"), ["Ducati V4", "yamaha r1", "KTM Duke"])

    def test_empty(self):
        self.assertEqual(tr.items(""), [])


class Check(unittest.TestCase):
    def test_ok(self):
        self.assertIsNone(tr.check("swap", ["R1"], ["H2"]))
        self.assertIsNone(tr.check("swap", ["R1"], []))  # open to offers
        self.assertIsNone(tr.check("buy", [], ["H2"]))

    def test_needs_items(self):
        self.assertIn("have", tr.check("sell", [], ["x"]))
        self.assertIn("want", tr.check("buy", ["x"], []))

    def test_limits(self):
        self.assertIn("Up to 10", tr.check("sell", [f"b{i}" for i in range(11)], []))
        self.assertIn("too long", tr.check("sell", ["x" * 61], []))

    def test_same_both_sides(self):
        self.assertIn("both lists", tr.check("swap", ["R1"], ["r1"]))


class Limits(unittest.TestCase):
    def st(self, n_open):
        return {"items": {str(i): {"by": 1, "status": "open"} for i in range(n_open)}}

    def test_verified_and_three(self):
        self.assertIn("Verify", tr.can_post(self.st(0), member(verified=False), False))
        self.assertIsNone(tr.can_post(self.st(2), member(), False))
        self.assertIn("3 open", tr.can_post(self.st(3), member(), False))
        self.assertIsNone(tr.can_post(self.st(3), member(), True))  # staff skip the cap

    def test_due(self):
        st = {"items": {"1": {"status": "open", "since": NOW - 6.5 * tr.DAY},
                        "2": {"status": "open", "since": NOW - 7.1 * tr.DAY},
                        "3": {"status": "open", "since": NOW - 6.5 * tr.DAY, "warned": True},
                        "4": {"status": "done", "since": NOW - 30 * tr.DAY}}}
        warn, gone = tr.due(st, NOW)
        self.assertEqual([t["since"] for t in warn], [NOW - 6.5 * tr.DAY])
        self.assertEqual(len(gone), 1)


class Card(unittest.TestCase):
    def test_card_and_buttons(self):
        t = {"n": 4, "by": 1, "name": "Nikko", "kind": "swap", "has": ["R1", "V4"], "wants": [], "notes": "",
             "status": "open", "since": NOW}
        e = tr.card(t, None)
        self.assertIn("Open to offers", e.fields[1].value)
        self.assertEqual(len(tr.card_view(t).children), 5)
        t["status"] = "done"
        self.assertIsNone(tr.card_view(t))

    def test_panel_fits(self):
        self.assertLess(len(tr.PANEL_TEXT), 2000)


if __name__ == "__main__":
    unittest.main()
