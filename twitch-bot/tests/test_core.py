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



import json  # noqa: E402
import tempfile  # noqa: E402


class StoreTests(unittest.TestCase):
    def store(self):
        d = tempfile.mkdtemp()
        return core.CommandStore(Path(d) / "commands.json", reserved={"uptime", "song"})

    def test_add_edit_delete_roundtrip(self):
        s = self.store()
        self.assertEqual(s.add("discord", "Join: https://discord.gg/x"), "")
        self.assertEqual(s.get("discord"), "Join: https://discord.gg/x")
        self.assertEqual(json.loads(s.path.read_text())["discord"], "Join: https://discord.gg/x")
        self.assertIn("already exists", s.add("discord", "again"))
        self.assertEqual(s.edit("discord", "new"), "")
        self.assertEqual(core.CommandStore(s.path).get("discord"), "new")
        self.assertEqual(s.delete("discord"), "")
        self.assertIn("doesn't exist", s.delete("discord"))
        self.assertIn("doesn't exist", s.edit("discord", "x"))

    def test_slash_and_dot_refused(self):
        s = self.store()
        for bad in ("/ban someone", ".timeout x 600", "  /mod x"):
            self.assertIn("/ or .", s.add("evil", bad), bad)
        self.assertIsNone(s.get("evil"))

    def test_names_and_reserved(self):
        s = self.store()
        self.assertIn("built in", s.add("uptime", "x"))
        for bad in ("", "has space", "UPPER", "x" * 21, "a-b"):
            self.assertTrue(s.add(bad, "x"), bad)

    def test_text_limits(self):
        s = self.store()
        self.assertTrue(s.add("a", ""))
        self.assertTrue(s.add("a", "x" * 401))
        self.assertTrue(s.add("a", "line1\nline2"))
        self.assertEqual(s.add("a", "x" * 400), "")

    def test_broken_file_is_empty_not_a_crash(self):
        d = Path(tempfile.mkdtemp()) / "commands.json"
        d.write_text("{not json")
        self.assertEqual(core.CommandStore(d).data, {})


class HelperTests(unittest.TestCase):
    def test_cooldown(self):
        c = core.Cooldowns(5)
        self.assertEqual([c.ready("a", 0), c.ready("a", 4), c.ready("b", 4), c.ready("a", 5.1)], [True, False, True, True])

    def test_human_duration(self):
        self.assertEqual(core.human_duration(30), "under a minute")
        self.assertEqual(core.human_duration(61), "1 minute")
        self.assertEqual(core.human_duration(3 * 3600 + 5 * 60), "3 hours 5 minutes")
        self.assertEqual(core.human_duration(2 * 86400 + 3600), "2 days 1 hour")
        self.assertEqual(core.human_duration(-5), "under a minute")

    def test_now_playing(self):
        np = core.parse_np('window.NP={"on": true, "title": "Dirt", "artist": "Key Glock", "pos": 1};')
        self.assertEqual(core.song_line(np), "🎵 Now playing: Dirt by Key Glock")
        self.assertEqual(core.song_line(core.parse_np('window.NP={"on": false};')), "🎵 Nothing is playing right now.")
        self.assertEqual(core.song_line(core.parse_np("garbage")), "🎵 Nothing is playing right now.")
        self.assertEqual(core.song_line({"on": True, "title": "Solo"}), "🎵 Now playing: Solo")


class HelpTests(unittest.TestCase):
    ALL = set(core.BUILTINS)

    def test_viewer_list_hides_mod_commands(self):
        line = core.help_line(self.ALL, ["discord", "socials"])
        for n in ("discord", "socials", "song", "rank", "uptime", "followage", "sr"):
            self.assertIn("!" + n, line)
        for n in ("addcom", "delcom", "editcom", "skip", "commands"):
            self.assertNotIn("!" + n, line)
        self.assertTrue(line.startswith("📋 Commands: "))
        self.assertNotIn("\n", line)

    def test_mod_list(self):
        line = core.help_line(self.ALL, ["discord"], mods=True)
        self.assertTrue(line.startswith("🛡️ Mod commands: "))
        for n in ("addcom", "editcom", "delcom", "skip"):
            self.assertIn("!" + n, line)
        self.assertNotIn("!discord", line)

    def test_only_available_commands_listed(self):
        line = core.help_line({"help", "uptime"}, [])
        self.assertIn("!uptime", line)
        self.assertNotIn("!song", line)

    def test_custom_names_cannot_shadow_builtins_in_list(self):
        self.assertEqual(core.help_line({"uptime"}, ["uptime"]).count("!uptime"), 1)

    def test_always_one_capped_line(self):
        many = [f"cmd{i}" for i in range(300)]
        line = core.help_line(self.ALL, many)
        self.assertLessEqual(len(line), core.HELP_MAX + 40)
        self.assertIn("more)", line)
        self.assertNotIn("\n", line)

    def test_help_for(self):
        self.assertIn("mods only", core.help_for("!addcom"))
        self.assertTrue(core.help_for("SR").startswith("!sr:"))
        self.assertEqual(core.help_for("discord", {"discord": "Join us"}), "!discord: Join us")
        self.assertIn("don't know", core.help_for("nope"))


class SongStaleTest(unittest.TestCase):
    def test_stale_and_fresh(self):
        np = {"on": True, "title": "T", "artist": "A", "ts": 1_000_000}
        self.assertEqual(core.song_line(np, now_ms=1_010_000), "🎵 Now playing: T by A")
        self.assertEqual(core.song_line(np, now_ms=1_100_000), "🎵 Nothing is playing right now.")


class AlertTests(unittest.TestCase):
    def test_follow_sub_gift_raid(self):
        self.assertEqual(core.alert_from_event("channel.follow", {"user_name": "A"}), {"type": "follow", "name": "A", "extra": ""})
        self.assertIsNone(core.alert_from_event("channel.subscribe", {"user_name": "A", "is_gift": True}))
        self.assertEqual(core.alert_from_event("channel.subscription.message", {"user_name": "A", "cumulative_months": 3})["extra"], "3 months")
        self.assertEqual(core.alert_from_event("channel.subscription.gift", {"user_name": "A", "total": 5})["extra"], "5 subs")
        self.assertEqual(core.alert_from_event("channel.subscription.gift", {"is_anonymous": True, "total": 1})["name"], "Anonymous")
        self.assertEqual(core.alert_from_event("channel.raid", {"from_broadcaster_user_name": "R", "viewers": 1})["extra"], "1 viewer")
        self.assertIsNone(core.alert_from_event("channel.unknown", {}))


class FunTests(unittest.TestCase):
    def test_roll(self):
        self.assertEqual(core.parse_roll([]), 6)
        self.assertEqual(core.parse_roll(["d20"]), 20)
        self.assertEqual(core.parse_roll(["20"]), 20)
        for bad in (["1"], ["1001"], ["x"], ["-5"]):
            self.assertIsNone(core.parse_roll(bad))

    def test_login(self):
        self.assertTrue(core.LOGIN_RE.match("some_user1"))
        self.assertFalse(core.LOGIN_RE.match("a b"))
        self.assertFalse(core.LOGIN_RE.match("../x"))


if __name__ == "__main__":
    unittest.main()
