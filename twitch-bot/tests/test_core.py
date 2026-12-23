import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import core  # noqa: E402

LINE = ("@badge-info=subscriber/8;badges=moderator/1,subscriber/6;color=#FF4500;display-name=Some\\sOne;id=abc;"
        "mod=1 :someone!someone@someone.tmi.twitch.tv PRIVMSG #shanerunhamofficial :!sr Dirt - Key Glock")


class ParseTests(unittest.TestCase):
    def test_privmsg_fields(self):
        m = core.to_msg(core.parse_irc(LINE))
        self.assertEqual((m.user, m.display, m.channel), ("someone", "Some One", "shanerunhamofficial"))
        self.assertEqual(m.text, "!sr Dirt - Key Glock")
        self.assertEqual(m.badges, {"moderator", "subscriber"})
        self.assertTrue(m.is_mod and not m.is_broadcaster)

    def test_text_keeps_colons(self):
        l = "@badges= :a!a@a.tmi.twitch.tv PRIVMSG #c :hello: world :)"
        self.assertEqual(core.to_msg(core.parse_irc(l)).text, "hello: world :)")

    def test_no_badges(self):
        l = "@badges=;display-name=Viewer :v!v@v.tmi.twitch.tv PRIVMSG #c :hi"
        m = core.to_msg(core.parse_irc(l))
        self.assertEqual(m.badges, set())
        self.assertFalse(m.is_mod)

    def test_broadcaster_counts_as_mod(self):
        m = core.to_msg(core.parse_irc("@badges=broadcaster/1 :b!b@b.tmi.twitch.tv PRIVMSG #b :x"))
        self.assertTrue(m.is_broadcaster and m.is_mod)

    def test_non_privmsg_ignored(self):
        self.assertIsNone(core.to_msg(core.parse_irc("PING :tmi.twitch.tv")))
        self.assertIsNone(core.to_msg(core.parse_irc(":tmi.twitch.tv 001 bot :Welcome, GLHF!")))
        self.assertIsNone(core.to_msg(core.parse_irc("")))

    def test_ping_parsed(self):
        p = core.parse_irc("PING :tmi.twitch.tv\r\n")
        self.assertEqual((p["cmd"], p["trailing"]), ("PING", "tmi.twitch.tv"))


class CommandTests(unittest.TestCase):
    def test_commands(self):
        self.assertEqual(core.parse_command("!SR some song"), ("sr", ["some", "song"]))
        self.assertEqual(core.parse_command("  !uptime "), ("uptime", []))

    def test_not_commands(self):
        for t in ("hello", "!", "! sr", "", "what!sr"):
            self.assertIsNone(core.parse_command(t), t)


class ThrottleTests(unittest.TestCase):
    def test_limit_and_window(self):
        t = core.Throttle(limit=3, window=10)
        self.assertEqual([t.allow(0), t.allow(1), t.allow(2), t.allow(3)], [True, True, True, False])
        self.assertTrue(t.allow(10.5))   # first send aged out of the window
        self.assertFalse(t.allow(10.6))

    def test_default_stays_under_twitch_limit(self):
        t = core.Throttle()
        self.assertLess(t.limit, 20)


class ModeTests(unittest.TestCase):
    def msg(self, badges):
        return core.Msg("u", "U", "!x", "c", set(badges))

    def test_modes(self):
        v, mod, bc = self.msg([]), self.msg(["moderator"]), self.msg(["broadcaster"])
        self.assertEqual([core.may_reply("off", x) for x in (v, mod, bc)], [False] * 3)
        self.assertEqual([core.may_reply("shane", x) for x in (v, mod, bc)], [False, True, True])
        self.assertEqual([core.may_reply("on", x) for x in (v, mod, bc)], [True] * 3)

    def test_unknown_mode_is_off(self):
        self.assertFalse(core.may_reply("typo", self.msg(["broadcaster"])))
        self.assertFalse(core.may_reply(None, self.msg(["broadcaster"])))


if __name__ == "__main__":
    unittest.main()
