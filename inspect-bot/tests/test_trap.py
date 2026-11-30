"""Offline tests for trap.py."""
import os
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace as NS
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import trap  # noqa: E402


def msg(name="🪤・trap", bot=False, webhook=None, staff=False):
    import discord
    ch = mock.MagicMock(spec=discord.TextChannel); ch.name = name
    author = mock.MagicMock(spec=discord.Member); author.bot = bot
    return NS(channel=ch, author=author, webhook_id=webhook), staff


class Catch(unittest.TestCase):
    def check(self, want, **kw):
        m, staff = msg(**kw)
        with mock.patch.dict(os.environ, {"TRAP": "on"}), mock.patch.object(trap, "is_staff", return_value=staff):
            self.assertEqual(trap.should_catch(m), want, kw)

    def test_member_in_trap_is_caught(self):
        self.check(True)

    def test_not_caught(self):
        self.check(False, name="🗨・main-chat")
        self.check(False, bot=True)
        self.check(False, webhook=123)
        self.check(False, staff=True)

    def test_off_by_default(self):
        m, _ = msg()
        with mock.patch.dict(os.environ, {"TRAP": "off"}):
            self.assertFalse(trap.should_catch(m))

    def test_snippet_defuses_links_and_pings(self):
        s = trap.snippet("free nitro https://x.y @everyone")
        self.assertNotIn("https://", s)
        self.assertNotIn("@everyone", s)
        self.assertEqual(len(trap.snippet("a" * 500)), 301)


if __name__ == "__main__":
    unittest.main()
