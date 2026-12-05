"""Tests for the Discord conversation starter. Run: python -m unittest -v discord/test_starters.py"""
import contextlib
import io
import os
import pathlib
import sys
import unittest
from datetime import date, datetime, timedelta, timezone
from unittest import mock

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import starters  # noqa: E402
from starters import (TZ, channel_problem, guide_id, is_due, load_starters, message, next_saturday,  # noqa: E402
                      post_saturday, week_guide)

INTERNACIONALISMO = "1B9LqRp9Pb4GpLVbMjMV43bSmFBNz_VD5EHp5kg4_SSM"
ASILO = "14pe_J2ZhK_kuuQ597tK-TjmheVaVODyWY20yodLfA1E"


def ev(day, doc_id=None, online=False, hour=19):
    """A Luma event on an Eastern date, with its description as Luma returns it."""
    start = datetime(*day, hour, 0, tzinfo=TZ).astimezone(timezone.utc)
    md = "Free Spanish conversation practice."
    if doc_id:
        md = (f"This week's conversation guide:  \n[A guide title](https://docs.google.com/document/d/{doc_id}/edit)"
              "\n\nHaven't read it? Come anyway.")
    return {"id": f"evt-{day}-{online}", "start_at": start.strftime("%Y-%m-%dT%H:%M:%S.000Z"),
            "meeting_url": "https://zoom.us/j/1?pwd=x" if online else None, "description_md": md}


class GuideId(unittest.TestCase):
    def test_reads_the_doc_id_from_the_guide_link(self):
        self.assertEqual(guide_id(ev((2026, 12, 14), INTERNACIONALISMO)["description_md"]), INTERNACIONALISMO)

    def test_none_without_a_guide(self):
        self.assertIsNone(guide_id("Free Spanish conversation practice. https://luma.com/x"))
        self.assertIsNone(guide_id(None))


class WeekGuide(unittest.TestCase):
    def test_takes_the_coming_weeks_in_person_guide(self):
        events = [ev((2026, 12, 7), ASILO), ev((2026, 12, 9), ASILO), ev((2026, 12, 9), online=True),
                  ev((2026, 12, 14), INTERNACIONALISMO), ev((2026, 12, 16), online=True)]
        self.assertEqual(week_guide(events, date(2026, 12, 5)), ("guide", ASILO))
        self.assertEqual(week_guide(events, date(2026, 12, 12)), ("guide", INTERNACIONALISMO))

    def test_online_only_week_has_no_starter(self):
        events = [ev((2027, 1, 20), online=True), ev((2027, 1, 25), INTERNACIONALISMO)]
        self.assertEqual(week_guide(events, date(2027, 1, 16)), ("no-in-person", None))

    def test_never_takes_a_guide_from_an_online_event(self):
        events = [ev((2027, 1, 20), INTERNACIONALISMO, online=True)]
        self.assertEqual(week_guide(events, date(2027, 1, 16)), ("no-in-person", None))

    def test_break_week_has_no_starter(self):
        events = [ev((2026, 12, 14), INTERNACIONALISMO), ev((2027, 1, 4), ASILO)]
        self.assertEqual(week_guide(events, date(2026, 12, 19)), ("no-in-person", None))
        self.assertEqual(week_guide(events, date(2026, 12, 26)), ("no-in-person", None))
        self.assertEqual(week_guide(events, date(2027, 1, 2)), ("guide", ASILO))

    def test_in_person_night_without_a_guide_link_is_reported(self):
        self.assertEqual(week_guide([ev((2026, 12, 14))], date(2026, 12, 12)), ("no-guide-link", None))

    def test_sunday_events_belong_to_the_coming_week(self):
        self.assertEqual(week_guide([ev((2026, 12, 20), ASILO, hour=14)], date(2026, 12, 12)), ("guide", ASILO))
        self.assertEqual(week_guide([ev((2026, 12, 13), ASILO, hour=14)], date(2026, 12, 12)), ("no-in-person", None))


class Message(unittest.TestCase):
    def test_matches_the_approved_sample(self):
        s = load_starters()[INTERNACIONALISMO]
        self.assertEqual(message(s), "**Pregunta de la semana**\n"
                         "¿Qué significa \"solidaridad\" para ti?\n"
                         "*What does \"solidarity\" mean to you?*\n\n"
                         "Para ir más lejos: ¿Qué diferencia ves entre la caridad y la solidaridad?\n\n"
                         "Palabras útiles: apoyar (to support) · la lucha (the struggle) · juntos/as/es (together)\n\n"
                         "Guía de la semana: [El Internacionalismo]"
                         "(https://docs.google.com/document/d/1B9LqRp9Pb4GpLVbMjMV43bSmFBNz_VD5EHp5kg4_SSM/edit)")


class Data(unittest.TestCase):
    def setUp(self):
        self.all = load_starters()

    def test_one_starter_per_guide(self):
        self.assertEqual(sorted(s["guide"] for s in self.all.values()), list(range(1, 53)))
        self.assertEqual(len(self.all), 52)

    def test_every_field_is_filled_and_safe_for_discord(self):
        for s in self.all.values():
            for field in ("title", "question", "english", "more", "words"):
                value = s[field]
                self.assertTrue(value.strip(), (s["guide"], field))
                self.assertEqual(value, value.strip(), (s["guide"], field))
                for bad in "*_`@|[]<>\n":
                    self.assertNotIn(bad, value, (s["guide"], field))
            self.assertIn("?", s["question"], s["guide"])
            self.assertEqual(s["words"].count(" · "), 2, s["guide"])
            self.assertRegex(s["doc_id"], r"^[\w-]{30,}$")
            self.assertLess(len(message(s)), 1500, s["guide"])

    def test_never_mentions_zoom_or_pings(self):
        for s in self.all.values():
            text = message(s).lower()
            self.assertNotIn("zoom", text)
            self.assertNotIn("@everyone", text)


class Due(unittest.TestCase):
    """The usual schedule, with no one-off changes (moved={})."""

    def test_due_only_on_saturday_from_10(self):
        live = date(2026, 12, 5)
        self.assertTrue(is_due(datetime(2026, 12, 5, 10, 7, tzinfo=TZ), {}, live, {}))
        self.assertTrue(is_due(datetime(2026, 12, 5, 16, 7, tzinfo=TZ), {}, live, {}))
        self.assertFalse(is_due(datetime(2026, 12, 5, 9, 7, tzinfo=TZ), {}, live, {}))
        self.assertFalse(is_due(datetime(2026, 12, 4, 10, 7, tzinfo=TZ), {}, live, {}))
        self.assertFalse(is_due(datetime(2026, 12, 6, 10, 7, tzinfo=TZ), {}, live, {}))

    def test_not_before_live_from_or_when_off(self):
        self.assertFalse(is_due(datetime(2026, 12, 5, 10, 7, tzinfo=TZ), {}, date(2026, 12, 12), {}))
        self.assertFalse(is_due(datetime(2026, 12, 5, 10, 7, tzinfo=TZ), {}, None, {}))

    def test_never_twice(self):
        for status in ("posted", "posting", "skipped", "unknown"):
            self.assertFalse(is_due(datetime(2026, 12, 5, 11, 7, tzinfo=TZ),
                                    {"2026-12-05": {"status": status}}, date(2026, 12, 5), {}))

    def test_next_saturday(self):
        self.assertEqual(next_saturday(date(2026, 12, 4)), date(2026, 12, 5))
        self.assertEqual(next_saturday(date(2026, 12, 5)), date(2026, 12, 5))
        self.assertEqual(next_saturday(date(2026, 12, 6)), date(2026, 12, 12))

    def test_waiting_for_the_webhook_is_still_due(self):
        self.assertTrue(is_due(datetime(2026, 12, 5, 13, 7, tzinfo=TZ),
                               {"2026-12-05": {"status": "waiting"}}, date(2026, 12, 5), {}))

    def test_the_channel_record_does_not_count_as_a_post(self):
        self.assertTrue(is_due(datetime(2026, 12, 12, 10, 7, tzinfo=TZ),
                               {"_channel_id": "111", "2026-12-05": {"status": "posted"}}, date(2026, 12, 5), {}))


class Moved(unittest.TestCase):
    """A one-off change: the Sat Dec 5 starter goes out on Sun Dec 6 instead."""
    MOVED = {date(2026, 12, 5): date(2026, 12, 6)}
    LIVE = date(2026, 12, 5)

    def test_posting_day(self):
        self.assertIsNone(post_saturday(date(2026, 12, 5), self.MOVED))
        self.assertEqual(post_saturday(date(2026, 12, 6), self.MOVED), date(2026, 12, 5))
        self.assertEqual(post_saturday(date(2026, 12, 12), self.MOVED), date(2026, 12, 12))
        self.assertIsNone(post_saturday(date(2026, 12, 13), self.MOVED))

    def test_not_due_on_the_saturday_it_moved_from(self):
        self.assertFalse(is_due(datetime(2026, 12, 5, 19, 7, tzinfo=TZ),
                                {"2026-12-05": {"status": "waiting"}}, self.LIVE, self.MOVED))

    def test_due_on_the_sunday_from_10_and_only_once(self):
        waiting = {"2026-12-05": {"status": "waiting"}}
        self.assertFalse(is_due(datetime(2026, 12, 6, 9, 7, tzinfo=TZ), waiting, self.LIVE, self.MOVED))
        self.assertTrue(is_due(datetime(2026, 12, 6, 10, 7, tzinfo=TZ), waiting, self.LIVE, self.MOVED))
        self.assertTrue(is_due(datetime(2026, 12, 6, 10, 7, tzinfo=TZ), {}, self.LIVE, self.MOVED))
        self.assertFalse(is_due(datetime(2026, 12, 6, 11, 7, tzinfo=TZ),
                                {"2026-12-05": {"status": "posted"}}, self.LIVE, self.MOVED))

    def test_the_next_saturday_is_back_to_normal(self):
        self.assertTrue(is_due(datetime(2026, 12, 12, 10, 7, tzinfo=TZ),
                               {"2026-12-05": {"status": "posted"}}, self.LIVE, self.MOVED))

    def test_the_real_setting_only_moves_whole_days_forward_in_the_same_week(self):
        for saturday, other_day in starters.MOVED.items():
            self.assertEqual(saturday.weekday(), 5)
            self.assertTrue(saturday < other_day <= saturday + timedelta(days=1), "it must stay before Monday")


GENERAL = {"channel_id": "1570000000000000001", "guild_id": starters.GUILD_ID, "name": "weekly_post"}


class Channel(unittest.TestCase):
    def test_first_post_accepts_a_new_channel_in_the_clubs_server(self):
        self.assertIsNone(channel_problem(GENERAL, None))

    def test_first_post_refuses_the_other_two_webhooks(self):
        for channel, name in starters.OTHER_CHANNELS.items():
            self.assertIn(name, channel_problem(dict(GENERAL, channel_id=channel), None))

    def test_first_post_refuses_another_server(self):
        self.assertIn("server", channel_problem(dict(GENERAL, guild_id="999"), None))

    def test_later_posts_must_use_the_same_channel(self):
        self.assertIsNone(channel_problem(GENERAL, GENERAL["channel_id"]))
        self.assertIn("not #general-español", channel_problem(dict(GENERAL, channel_id="1570000000000000002"),
                                                                GENERAL["channel_id"]))


class LiveRun(unittest.TestCase):
    """The live run on Sat Dec 5, 2026, with Luma, Discord, GitHub and the record file replaced."""

    def setUp(self):
        self.posted = {}
        self.notices = []
        self.sent = []
        self.picked = []
        starter = load_starters()[ASILO]
        for target, value in (
                ("IN_ACTIONS", True), ("LIVE_FROM", date(2026, 12, 5)), ("CHANNEL_ID", None), ("MOVED", {}),
                ("load_posted", lambda: self.posted), ("save_posted", lambda posted, msg: None),
                ("notify", self.notices.append),
                ("pick", lambda saturday: self.picked.append(saturday) or ("guide", starter, ASILO))):
            p = mock.patch.object(starters, target, value)
            p.start()
            self.addCleanup(p.stop)
        for target, value in (("webhook", lambda name: "https://discord.com/api/webhooks/1/x"),
                              ("webhook_info", lambda url: dict(self.info)),
                              ("send", lambda url, text: self.sent.append(text) or "999")):
            p = mock.patch.object(starters.weekly, target, value)
            p.start()
            self.addCleanup(p.stop)
        self.info = dict(GENERAL)

    def run_at(self, hour, secret, day="2026-12-05"):
        env = {starters.WEBHOOK_SECRET: "set"} if secret else {}
        with mock.patch.dict(os.environ, env, clear=False):
            if not secret:
                os.environ.pop(starters.WEBHOOK_SECRET, None)
            with contextlib.redirect_stdout(io.StringIO()):   # keep the test log free of "LIVE at ..." lines
                return starters.run(True, f"{day}T{hour:02d}:07")

    def test_moved_starter_posts_on_sunday_for_the_same_week(self):
        """What really happened: no webhook on Sat Dec 5, so its starter was moved to Sun Dec 6."""
        with mock.patch.object(starters, "MOVED", {date(2026, 12, 5): date(2026, 12, 6)}):
            self.posted["2026-12-05"] = {"status": "waiting"}       # left by Saturday's run
            self.assertEqual(self.run_at(19, secret=True), 0)        # Saturday evening: the secret is saved
            self.assertEqual(self.run_at(9, secret=True, day="2026-12-06"), 0)
            self.assertEqual(self.sent, [])
            self.assertEqual(self.run_at(10, secret=True, day="2026-12-06"), 0)
            self.assertEqual(len(self.sent), 1)
            self.assertEqual(self.picked, [date(2026, 12, 5)])       # the week of Mon Dec 7, as on Saturday
            self.assertEqual(self.posted["2026-12-05"]["status"], "posted")
            self.assertEqual(self.run_at(11, secret=True, day="2026-12-06"), 0)
            self.assertEqual(len(self.sent), 1)
            self.assertEqual(self.run_at(10, secret=True, day="2026-12-12"), 0)   # next Saturday as usual
            self.assertEqual(self.picked, [date(2026, 12, 5), date(2026, 12, 12)])
            self.assertEqual(len(self.sent), 2)

    def test_waits_quietly_until_the_secret_is_saved_then_posts_once(self):
        self.assertEqual(self.run_at(10, secret=False), 0)
        self.assertEqual(self.run_at(11, secret=False), 0)
        self.assertEqual(self.posted["2026-12-05"]["status"], "waiting")
        self.assertEqual(len(self.notices), 1)          # one notice, not one per hour
        self.assertIn("isn't saved yet", self.notices[0])
        self.assertEqual(self.sent, [])

        self.assertEqual(self.run_at(12, secret=True), 0)
        self.assertEqual(len(self.sent), 1)
        self.assertTrue(self.sent[0].startswith("**Pregunta de la semana**\n¿Qué lugar es seguro para ti?"))
        self.assertEqual(self.posted["2026-12-05"]["status"], "posted")
        self.assertEqual(self.posted["_channel_id"], GENERAL["channel_id"])
        self.assertIn("Posted the conversation starter", self.notices[-1])

        self.assertEqual(self.run_at(13, secret=True), 0)   # later runs that day do nothing
        self.assertEqual(len(self.sent), 1)

    def test_refuses_the_announcements_webhook(self):
        self.info["channel_id"] = "1568234951642452000"
        with self.assertRaises(starters.Problem):
            self.run_at(10, secret=True)
        self.assertEqual(self.sent, [])
        self.assertNotIn("2026-12-05", self.posted)

    def test_refuses_a_different_channel_after_the_first_post(self):
        self.posted["_channel_id"] = "1570000000000000009"
        with self.assertRaises(starters.Problem):
            self.run_at(10, secret=True)
        self.assertEqual(self.sent, [])


if __name__ == "__main__":
    unittest.main()
