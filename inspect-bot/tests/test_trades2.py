"""Offline tests for trades2.py's rules (no Discord connection). Examples are real posts from #trades-old."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import trades2 as t2  # noqa: E402

NOW = 1_800_000_000.0


class ThreadName(unittest.TestCase):
    def test_one_liners(self):
        self.assertEqual(t2.thread_name("Trading Jason", "Oxvrj"), "Jason · Oxvrj")
        self.assertEqual(t2.thread_name("Lf terri", "Bandit"), "terri · Bandit")
        self.assertEqual(t2.thread_name("Penny 125 who wanna trade?", "Jdot"), "Penny 125 who wanna trade? · Jdot")
        self.assertEqual(t2.thread_name("Looking for chrome hearts surron", "Classqs"), "chrome hearts surron · Classqs")

    def test_header_then_list(self):
        post = "Trading\n\nJASON\nNEW SCREAM\nROSE KIT\nRM85\n\nTell me what you've got"
        self.assertEqual(t2.thread_name(post, "RGB"), "JASON, NEW SCREAM, ROSE KIT, RM85, Tell me what you've got · RGB")

    def test_first_line_wins_when_it_has_content(self):
        self.assertEqual(t2.thread_name("Trading Jason, Terri\nLF 60th 450", "Jdot"), "Jason, Terri · Jdot")

    def test_markdown_mentions_and_emoji_stripped(self):
        self.assertEqual(t2.thread_name("**Trading:** <:ez:000000000000000000> Freddy <@000000000000000000>", "x"),
                         "Freddy · x")

    def test_empty_or_image_only(self):
        self.assertEqual(t2.thread_name("", "Jdot"), "Trade · Jdot")
        self.assertEqual(t2.thread_name("Trading", "Jdot"), "Trade · Jdot")

    def test_roblox_suffix_dropped(self):
        self.assertEqual(t2.thread_name("Anyone have winco", "Jdot (@Jscott12230)"), "Anyone have winco · Jdot")

    def test_fits_discord_limit(self):
        name = t2.thread_name("Trading " + ", ".join(["Ghostface StarkVarg"] * 20), "A very long display name here")
        self.assertLessEqual(len(name), 100)
        self.assertTrue(name.endswith(" · A very long display name here"))
        self.assertIn("…", name)
        self.assertLessEqual(len(t2.done_name(name)), 100)


class Board(unittest.TestCase):
    def st(self):
        return {"posts": {
            "1": {"msg": 1, "by": 10, "status": "open", "at": NOW - 8 * t2.DAY},
            "2": {"msg": 2, "by": 10, "status": "replaced", "at": NOW - 2 * t2.DAY},
            "3": {"msg": 3, "by": 11, "status": "done", "at": NOW - 7 * t2.DAY},
            "4": {"msg": 4, "by": 11, "status": "open", "at": NOW - 1 * t2.DAY},
        }}

    def test_open_posts(self):
        self.assertEqual([p["msg"] for p in t2.open_posts(self.st(), 10)], [1])
        self.assertEqual([p["msg"] for p in t2.open_posts(self.st(), 11)], [4])
        self.assertEqual(t2.open_posts(self.st(), 99), [])

    def test_due_after_seven_days_open_or_done(self):
        self.assertEqual(sorted(p["msg"] for p in t2.due(self.st(), NOW)), [1, 3])


if __name__ == "__main__":
    unittest.main()
