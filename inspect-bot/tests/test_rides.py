"""Offline tests for rides.py and garage.py."""
import asyncio
import sys
import time
import unittest
from pathlib import Path
from types import SimpleNamespace as NS
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import garage as gm  # noqa: E402
import rides as rm  # noqa: E402


def member(uid, name="x"):
    return NS(id=uid, display_name=name, bot=False)


class FakeGuild:
    def __init__(self, vc_members=()):
        self.vcm = list(vc_members)
        self.text_channels, self.voice_channels, self.roles, self.channels = [], [NS(name="🏍️・Rideout VC", members=self.vcm)], [], []

    def get_member(self, uid):
        return member(uid, f"m{uid}")

    def get_channel(self, _):
        return None


def box():
    b = rm.Rides.__new__(rm.Rides)
    b.st = {"next": 1, "rides": {}, "last_call": {}, "count": {}, "sessions": {}}
    b.save = lambda: None
    return b


class Calls(unittest.TestCase):
    def test_embed_states(self):
        g = FakeGuild(); now = time.time()
        r = {"n": 1, "by": 1, "where": "Docks", "made": now, "start": now, "in": [1], "cant": [], "status": "open"}
        self.assertIn("1/3", rm.call_embed(g, r).description)
        self.assertEqual([b.label for b in rm.call_view(r).children], ["I'm in · 1", "Can't", "Cancel"])
        r["status"], r["in"] = "on", [1, 2, 3]
        self.assertEqual(rm.call_embed(g, r).author.name, "🏍️ RIDE'S ON")
        self.assertEqual(len(rm.call_view(r).children), 2)
        r["status"] = "expired"
        self.assertIsNone(rm.call_view(r))

    def test_expires_after_two_hours(self):
        b = box(); g = FakeGuild()
        b.st["rides"]["1"] = {"n": 1, "by": 1, "made": 0, "start": time.time() - 3 * 3600, "in": [1], "cant": [],
                              "status": "open", "channel": 5, "msg": 6}
        asyncio.run(b.tick(g))
        self.assertEqual(b.st["rides"]["1"]["status"], "expired")


class Recaps(unittest.TestCase):
    def test_counts_riders_after_vc_empties(self):
        b = box()
        b.begin_session("ride:1", 5, 6, time.time() - 60, "Jdot's ride")
        asyncio.run(b.tick(FakeGuild([member(1), member(2), member(3)])))
        b.st["sessions"]["ride:1"]["last_busy"] -= rm.EMPTY_MIN * 60 + 1  # VC empty for a while
        recaps = []
        async def fake(g, s):
            recaps.append(s); [b.st["count"].__setitem__(str(u), b.st["count"].get(str(u), 0) + 1) for u in s["seen"]]
        b.recap = fake
        asyncio.run(b.tick(FakeGuild([])))
        self.assertEqual(len(recaps), 1)
        self.assertEqual(sorted(recaps[0]["seen"]), [1, 2, 3])
        self.assertEqual(b.rides_of(2), 1)
        self.assertEqual(b.st["sessions"], {})

    def test_duration(self):
        self.assertEqual(rm.duration(84 * 60), "1 h 24 min")
        self.assertEqual(rm.duration(9 * 60), "9 min")


class Garage(unittest.TestCase):
    def test_add_remove_find(self):
        g = gm.Garage.__new__(gm.Garage); g.st = {}; g.save = lambda: None
        said = []
        it = lambda uid: NS(user=member(uid), response=NS(send_message=lambda m, **k: said.append(m) or asyncio.sleep(0)))
        asyncio.run(g.add(it(1), "  terri "))
        asyncio.run(g.add(it(1), "TERRI"))  # duplicate, ignored
        asyncio.run(g.add(it(2), "terri"))
        self.assertEqual(g.bikes(1), ["terri"])
        self.assertEqual(g.all_bikes(), ["terri"])
        asyncio.run(g.remove(it(1), "Terri"))
        self.assertEqual(g.bikes(1), [])
        self.assertIn("already", said[1])


class Forms(unittest.TestCase):
    def test_ride_form_fits(self):
        async def build():
            return rm.RideForm(None)
        f = asyncio.run(build())
        self.assertLessEqual(len(f.title), 45)
        for item in f.walk_children():
            for attr in ("label", "text", "placeholder"):
                v = getattr(item, attr, None)
                if isinstance(v, str):
                    self.assertLessEqual(len(v), 100 if attr == "placeholder" else 45)


if __name__ == "__main__":
    unittest.main()
