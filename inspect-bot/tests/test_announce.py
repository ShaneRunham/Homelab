"""Offline tests for announce.py's text (no Discord connection)."""
import datetime as dt
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace as NS

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import announce as an  # noqa: E402

NOW = dt.datetime(2026, 12, 1, 18, 0, tzinfo=an.UK)  # a Tuesday
def at(y, mo, d, h, mi=0):
    return int(dt.datetime(y, mo, d, h, mi, tzinfo=an.UK).timestamp())


class When(unittest.TestCase):
    def test_forms(self):
        self.assertEqual(an.parse_when("fri 9pm", NOW), at(2026, 12, 4, 21))
        self.assertEqual(an.parse_when("Friday at 21:00", NOW), at(2026, 12, 4, 21))
        self.assertEqual(an.parse_when("tomorrow 20:30", NOW), at(2026, 12, 2, 20, 30))
        self.assertEqual(an.parse_when("21:00", NOW), at(2026, 12, 1, 21))
        self.assertEqual(an.parse_when("tonight 9pm", NOW), at(2026, 12, 1, 21))
        self.assertEqual(an.parse_when("4 dec 20:30", NOW), at(2026, 12, 4, 20, 30))
        self.assertEqual(an.parse_when("4th December 8pm", NOW), at(2026, 12, 4, 20))
        self.assertEqual(an.parse_when("4/1 21:00", NOW), at(2027, 1, 4, 21))

    def test_rolls_forward(self):
        self.assertEqual(an.parse_when("17:00", NOW), at(2026, 12, 2, 17))  # already past today
        self.assertEqual(an.parse_when("tue 5pm", NOW), at(2026, 12, 8, 17))  # today's already gone: next week
        self.assertEqual(an.parse_when("tue 9pm", NOW), at(2026, 12, 1, 21))

    def test_unknown_stays_text(self):
        for t in ("after the meeting", "soon", "fri", "31/2 21:00", "25:00"):
            self.assertIsNone(an.parse_when(t, NOW), t)
        self.assertEqual(an.when_text("after school", NOW), "after school")
        self.assertTrue(an.when_text("fri 9pm", NOW).startswith("<t:"))


class Text(unittest.TestCase):
    role, host = NS(mention="<@&5>"), NS(mention="<@7>")

    def test_post_a(self):
        d = {"type": "news", "style": "a", "title": "Trades v2 is live!", "body": "Intro\n- one\n  - sub\n- two",
             "links": "Rules: #rules"}
        t = an.post_text(d, self.role, None, NOW)
        self.assertEqual(t.split("\n")[:2], ["# 📢 Trades v2 is live!", "[<@&5>]"])
        self.assertIn("- one\n  - sub\n- two", t)
        self.assertTrue(t.endswith("## 🔗 Resources:\n- Rules: #rules"))

    def test_post_b_numbers_and_emoji(self):
        d = {"type": "news", "style": "b", "title": "X", "body": "- one\n  - sub\n- two :dpgs_live:", "links": ""}
        t = an.post_text(d, None, None, NOW)
        self.assertTrue(t.startswith(f"# {an.EMOJI['dpgs']} X\n"))
        self.assertIn(f"- {an.EMOJI['dpgs_1']} one\n  - sub\n- {an.EMOJI['dpgs_2']} two {an.EMOJI['dpgs_live']}", t)
        self.assertNotIn("Resources", t)

    def test_event_post(self):
        d = {"type": "rideout", "style": "b", "title": "Friday", "body": "", "when": "fri 9pm", "where": "Docks"}
        t = an.post_text(d, self.role, self.host, NOW)
        self.assertIn(f"- {an.EMOJI['dpgs_1']} **When:** <t:{at(2026, 12, 4, 21)}:F>", t)
        self.assertIn(f"- {an.EMOJI['dpgs_3']} **Host:** <@7>", t)
        self.assertTrue(t.endswith(f"React {an.EMOJI['dpgs_yes']} if you're coming!"))

    def test_poll_heading_is_not_the_question(self):
        d = {"type": "poll", "style": "a", "title": "Where to?", "body": "Vote below"}
        self.assertEqual(an.post_text(d, None, None, NOW), "# 🗳️ Poll\n\nVote below")

    def test_everyone_replaces_role(self):
        d = {"type": "news", "style": "a", "title": "X", "body": "y", "everyone": True}
        self.assertEqual(an.post_text(d, self.role, None, NOW).split("\n")[1], "[@everyone]")

    def test_emojify_leaves_full_form(self):
        full = an.EMOJI["dpgs_1"]
        self.assertEqual(an.emojify(f"{full} :dpgs_2: :nope:"), f"{full} {an.EMOJI['dpgs_2']} :nope:")

    def test_card(self):
        d = {"type": "rideout", "style": "card", "title": "Friday", "body": "Bring a bike", "when": "fri 9pm",
             "where": "Docks"}
        e = an.card_embed(d, self.host, NOW)
        self.assertEqual((e.author.name, e.colour.value, [f.name for f in e.fields]),
                         ("🏍️ RIDEOUT", 0x9664FF, ["When", "Where", "Host"]))
        self.assertIn("000000000000000000", e.thumbnail.url)


class RideoutEvents(unittest.TestCase):
    d = {"type": "rideout", "style": "b", "title": "Friday", "body": "Bring a bike :dpgs_1:", "when": "fri 9pm",
         "where": "Docks"}
    url = "https://discord.com/events/1/2"

    def test_event_time(self):
        self.assertEqual(an.event_time(self.d, NOW), at(2026, 12, 4, 21))
        self.assertIsNone(an.event_time({**self.d, "when": "sometime friday"}, NOW))
        self.assertIsNone(an.event_time({**self.d, "type": "battle"}, NOW))  # rideouts only
        self.assertIsNone(an.event_time({**self.d, "when": "18:00"}, NOW))  # today, but under a minute away

    def test_post_links_event_instead_of_react(self):
        t = an.post_text(self.d, None, None, NOW, self.url)
        self.assertTrue(t.endswith("Tap **Interested** on the event so you get a reminder:\n" + self.url))
        self.assertNotIn("React", t)

    def test_card_gets_link_button(self):
        out = an.Announce.render(NS(role=lambda g, d: None), None, {**self.d, "style": "card", "ping": False},
                                 NS(mention="<@7>"), self.url)
        (b,) = out["view"].children
        self.assertEqual((b.url, b.style), (self.url, an.discord.ButtonStyle.link))

    def test_desc_is_plain(self):
        self.assertEqual(an.event_desc({**self.d, "body": "Bring a bike <:dpgs_1:123>"}, "Shane"),
                         "Bring a bike\n\n📍 Docks\n🧑‍✈️ Host: Shane")

    def test_cancelled_text(self):
        t = an.post_text(self.d, None, None, NOW, self.url)
        c = an.cancelled_text(t)
        self.assertEqual(c.split("\n")[1], "### ❌ This rideout is cancelled.")
        self.assertNotIn(self.url, c)
        self.assertNotIn("Interested", c)


class FormLimits(unittest.TestCase):
    def test_every_form_fits_discord(self):
        """Discord refuses the whole form if a label is over 45 or a placeholder over 100 characters."""
        import asyncio

        async def build():
            for k, t in an.TYPES.items():
                f = an.AnnounceForm(an.Announce.__new__(an.Announce), {"type": k, "style": t["style"], "ping": True})
                self.assertLessEqual(len(f.title), 45, k)
                self.assertLessEqual(len(f.children), 5, k)
                for box in f.inputs.values():
                    self.assertLessEqual(len(box.label), 45, (k, box.label))
                    self.assertLessEqual(len(box.placeholder or ""), 100, (k, box.label))
        asyncio.run(build())


if __name__ == "__main__":
    unittest.main()


class EventGone(unittest.TestCase):
    """A rideout event cancelled in Discord itself marks its post; the bot's own ends don't."""
    def box(self, events):
        b = an.Announce.__new__(an.Announce)
        b.st, b.marked = {"events": events}, []
        b.save = lambda: None
        async def mark(g, mid, e):
            b.marked.append(mid)
        b.mark_cancelled = mark
        return b

    def test_marks_known_event_once(self):
        import asyncio
        b = self.box({"11": {"event": 99, "channel": 1, "style": "b", "start": 0}})
        asyncio.run(b.event_gone(None, 99))
        asyncio.run(b.event_gone(None, 99))  # Discord can send update then delete
        self.assertEqual((b.marked, b.st["events"]), (["11"], {}))

    def test_ignores_other_events(self):
        import asyncio
        b = self.box({"11": {"event": 99, "channel": 1, "style": "b", "start": 0}})
        asyncio.run(b.event_gone(None, 5))
        self.assertEqual(b.marked, [])

    def test_tick_end_forgets_before_ending(self):
        import asyncio
        b = self.box({"11": {"event": 99, "channel": 1, "style": "b", "start": 0, "started": True}})
        class Ev:
            status = an.discord.EventStatus.active
            async def end(self, reason=None):
                await b.event_gone(None, 99)  # what Discord's update would trigger
        class G:
            async def fetch_scheduled_event(self, i):
                return Ev()
        asyncio.run(b.tick(G()))
        self.assertEqual((b.marked, b.st["events"]), ([], {}))
