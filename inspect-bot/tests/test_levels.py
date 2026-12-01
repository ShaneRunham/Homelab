"""Offline tests for levels.py."""
import asyncio
import os
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace as NS
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import levels as lv  # noqa: E402


class Curve(unittest.TestCase):
    def test_matches_arcane_mee6(self):
        self.assertEqual([lv.need(n) for n in range(4)], [100, 155, 220, 295])
        self.assertEqual(lv.total_for(1), 100)
        self.assertEqual(lv.total_for(10), 4675)

    def test_level_of(self):
        self.assertEqual(lv.level_of(0), (0, 0, 100))
        self.assertEqual(lv.level_of(99), (0, 99, 100))
        self.assertEqual(lv.level_of(100), (1, 0, 155))
        self.assertEqual(lv.level_of(lv.total_for(12) + 7)[:2], (12, 7))

    def test_badges(self):
        self.assertEqual([lv.badge_for(n) for n in (0, 4, 5, 9, 10, 19, 20, 30, 99)], [-1, -1, 0, 0, 1, 1, 2, 3, 3])

    def test_formatting(self):
        self.assertEqual([lv.short(n) for n in (950, 1000, 31240)], ["950", "1k", "31.2k"])
        self.assertEqual(lv.plain("Jdot (@Jscott12230)"), "Jdot")
        self.assertEqual(lv.bare("🌇 BlackiChan69 🌆"), "BlackiChan69")
        self.assertEqual(lv.bare("Backwheel bandit 👨🏻\u200d🦽🌬"), "Backwheel bandit")
        self.assertEqual(lv.bare("𝕾𝖍𝖔𝖜𝕿𝖎𝖒𝖊♛"), "𝕾𝖍𝖔𝖜𝕿𝖎𝖒𝖊")
        self.assertEqual(lv.bare("❄️"), "❄️")  # nothing left: keep the name as it is


class Earning(unittest.TestCase):
    def box(self):
        b = lv.Levels.__new__(lv.Levels)
        b.st = {"xp": {}, "week": {}, "media_day": {}, "badge_roles": [], "daily": {}}
        b.last, b.dirty = {}, False
        return b

    def msg(self, uid=7, channel="🗨・main-chat"):
        import discord
        m = mock.MagicMock(spec=discord.Member); m.id = uid; m.bot = False
        ch = mock.MagicMock(spec=discord.TextChannel); ch.name = channel
        return NS(author=m, webhook_id=None, channel=ch, content="hi", attachments=[], stickers=[], message_snapshots=[])

    def test_cooldown_and_no_xp_channels(self):
        b = self.box()
        with mock.patch.dict(os.environ, {"LEVELS": "silent"}):
            asyncio.run(b.on_message(self.msg()))
            first = b.xp(7)
            asyncio.run(b.on_message(self.msg()))  # inside the minute: nothing
            asyncio.run(b.on_message(self.msg(uid=8, channel="🤖・bot-cmds")))
        self.assertTrue(15 <= first <= 25)
        self.assertEqual((b.xp(7), b.xp(8)), (first, 0))

    def test_media_bonus_capped(self):
        b = self.box()
        with mock.patch.dict(os.environ, {"LEVELS": "silent"}), \
                mock.patch.object(lv.media.Media, "is_media", return_value=True), \
                mock.patch.object(lv.media, "kind", return_value="photo"):
            for _ in range(5):
                b.last.clear()
                asyncio.run(b.on_message(self.msg()))
        self.assertEqual(b.st["media_day"]["7"][1], 3)

    def test_recent_counts_last_30_days(self):
        import datetime as dt
        b = self.box()
        today = dt.datetime.now(lv.UK).date()
        b.st["daily"] = {(today - dt.timedelta(days=d)).isoformat(): {"7": 100} for d in (0, 10, 29, 30, 40)}
        self.assertEqual(b.recent(7), 300)
        self.assertEqual(b.counting_since(), (today - dt.timedelta(days=40)).isoformat())

    def test_off_does_nothing(self):
        b = self.box()
        with mock.patch.dict(os.environ, {"LEVELS": "off"}):
            asyncio.run(b.on_message(self.msg()))
        self.assertEqual(b.xp(7), 0)


if __name__ == "__main__":
    unittest.main()
