"""Tests for the Discord conversation starter. Run: python -m unittest -v discord/test_starters.py"""
import pathlib
import sys
import unittest
from datetime import date, datetime, timezone

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import starters  # noqa: E402
from starters import TZ, guide_id, is_due, load_starters, message, next_saturday, week_guide  # noqa: E402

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
    def test_due_only_on_saturday_from_10(self):
        live = date(2026, 12, 5)
        self.assertTrue(is_due(datetime(2026, 12, 5, 10, 7, tzinfo=TZ), {}, live))
        self.assertTrue(is_due(datetime(2026, 12, 5, 16, 7, tzinfo=TZ), {}, live))
        self.assertFalse(is_due(datetime(2026, 12, 5, 9, 7, tzinfo=TZ), {}, live))
        self.assertFalse(is_due(datetime(2026, 12, 4, 10, 7, tzinfo=TZ), {}, live))
        self.assertFalse(is_due(datetime(2026, 12, 6, 10, 7, tzinfo=TZ), {}, live))

    def test_not_before_live_from_or_when_off(self):
        self.assertFalse(is_due(datetime(2026, 12, 5, 10, 7, tzinfo=TZ), {}, date(2026, 12, 12)))
        self.assertFalse(is_due(datetime(2026, 12, 5, 10, 7, tzinfo=TZ), {}, None))

    def test_never_twice(self):
        for status in ("posted", "posting", "skipped", "unknown"):
            self.assertFalse(is_due(datetime(2026, 12, 5, 11, 7, tzinfo=TZ),
                                    {"2026-12-05": {"status": status}}, date(2026, 12, 5)))

    def test_next_saturday(self):
        self.assertEqual(next_saturday(date(2026, 12, 4)), date(2026, 12, 5))
        self.assertEqual(next_saturday(date(2026, 12, 5)), date(2026, 12, 5))
        self.assertEqual(next_saturday(date(2026, 12, 6)), date(2026, 12, 12))


if __name__ == "__main__":
    unittest.main()
