"""Offline tests for stafflog.py and modlog.py."""
import asyncio
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace as NS

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import modlog  # noqa: E402
import stafflog  # noqa: E402


class Fallback(unittest.TestCase):
    def guild(self, *names):
        return NS(text_channels=[NS(name=n) for n in names])

    def test_old_channels_until_staff_log_exists(self):
        g = self.guild("⚠️・strike-log", "🧾・trade-log", "🧪・bot-testing")
        got = lambda k: asyncio.run(stafflog.target(None, g, k))
        self.assertEqual(got("strikes").name, "⚠️・strike-log")
        self.assertEqual(got("trades").name, "🧾・trade-log")
        self.assertEqual(got("trap").name, "🧪・bot-testing")
        self.assertIsNone(got("mod"))  # the mod log only exists in #staff-log

    def test_every_key_has_a_thread_and_fallback(self):
        self.assertEqual(set(stafflog.THREADS), set(stafflog.FALLBACK))


class Text(unittest.TestCase):
    def test_quote_defuses_pings_and_trims(self):
        q = modlog.quote("@everyone " + "x" * 2000, 100)
        self.assertTrue(q.startswith(">>> @​everyone"))
        self.assertTrue(q.endswith("…"))
        self.assertEqual(modlog.quote(""), ">>> (no text)")


if __name__ == "__main__":
    unittest.main()
