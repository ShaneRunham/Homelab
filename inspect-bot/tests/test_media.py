"""Offline tests for media.py (no Discord connection)."""
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace as NS

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import media as md  # noqa: E402

IMG, VID = NS(content_type="image/png"), NS(content_type="video/mp4")


class Kind(unittest.TestCase):
    def test_uploads(self):
        self.assertEqual(md.kind("", [IMG]), "photo")
        self.assertEqual(md.kind("look", [IMG, VID]), "video")
        self.assertEqual(md.kind("", [NS(content_type="image/gif")]), "photo")  # uploaded gif = a photo post

    def test_clip_links(self):
        for u in ("https://vm.tiktok.com/ZNabc/", "https://www.tiktok.com/@x/video/1", "https://youtu.be/abc",
                  "https://www.youtube.com/shorts/abc", "https://medal.tv/games/x/clips/1",
                  "https://clips.twitch.tv/Abc", "https://www.twitch.tv/dpgs/clip/Abc", "https://kick.com/x/clips/1"):
            self.assertEqual(md.kind(f"this jump 😂 {u}", []), "clip", u)

    def test_not_clips(self):
        self.assertEqual(md.kind("I'm live https://twitch.tv/dpgs", []), "chat")
        self.assertEqual(md.kind("https://kick.com/dpgs", []), "chat")
        self.assertEqual(md.kind("https://notyoutube.com/x", []), "chat")
        self.assertEqual(md.kind("nice bike", []), "chat")
        self.assertEqual(md.kind("", [NS(content_type="application/pdf")]), "chat")

    def test_gifs(self):
        self.assertEqual(md.kind("https://klipy.com/gifs/abc", []), "gif")
        self.assertEqual(md.kind("https://tenor.com/view/x", []), "gif")
        self.assertEqual(md.kind("", [], stickers=True), "gif")
        self.assertEqual(md.kind("lol https://example.com https://tenor.com/view/x", []), "chat")


class Burst(unittest.TestCase):
    def test_dump_groups_uncaptioned_uploads(self):
        self.assertTrue(md.grouped("photo", "", 30))
        self.assertFalse(md.grouped("photo", "", md.BURST + 1))

    def test_caption_or_clip_gets_its_own(self):
        self.assertFalse(md.grouped("photo", "second bike", 30))
        self.assertFalse(md.grouped("clip", "https://vm.tiktok.com/x", 30))
        self.assertFalse(md.grouped("clip", "https://vm.tiktok.com/x PROD BY <@5>", 30))


class Names(unittest.TestCase):
    def test_mentions_become_names(self):
        msg = NS(mentions=[NS(id=5, display_name="❄️")], role_mentions=[NS(id=9, name="Rideouts")])
        c = md.names("https://vm.tiktok.com/x PROD BY <@5> for <@&9> <@!5>", msg)
        self.assertEqual(md.thread_name(c, "clip", "ShowTime"), "PROD BY ❄️ for Rideouts ❄️ · ShowTime")

    def test_caption(self):
        self.assertEqual(md.thread_name("**Night run** on the R1 https://vm.tiktok.com/x\nmore", "clip", "Jdot"),
                         "Night run on the R1 · Jdot")

    def test_no_caption(self):
        self.assertEqual(md.thread_name("", "video", "Jdot"), "🎬 Video · Jdot")
        self.assertEqual(md.thread_name("https://youtu.be/x", "clip", "Jdot"), "🎬 Clip · Jdot")
        self.assertEqual(md.thread_name("<@123> <:dpgs:1>", "photo", "Jdot"), "📸 Photo · Jdot")
        self.assertEqual(md.thread_name("https://vm.tiktok.com/x PROD BY <@5>", "clip", "ShowTime"), "PROD BY · ShowTime")

    def test_roblox_suffix_dropped(self):
        self.assertEqual(md.thread_name("", "video", "Jdot (@Jscott12230)"), "🎬 Video · Jdot")

    def test_length(self):
        n = md.thread_name("x" * 200, "photo", "Jdot")
        self.assertEqual(len(n), 100)
        self.assertTrue(n.endswith("… · Jdot"))


if __name__ == "__main__":
    unittest.main()
