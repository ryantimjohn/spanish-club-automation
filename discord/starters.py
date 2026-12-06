#!/usr/bin/env python3
"""Spanish Club for Socialists: post a conversation starter to Discord every Saturday.

Every Saturday from 10 AM Eastern (see .github/workflows/discord-starters.yml) this script posts
one "Pregunta de la semana" in #general-español through a Discord webhook. It reads the coming
week's in-person events from Luma, takes the conversation guide linked on them, and posts the
starter written for that guide (discord/starters.json, one per guide, approved by the organizer
on Dec 4, 2026). The post asks one easy question with its English line, adds a harder follow-up
and three useful words, and ends with a link to the guide.

It posts nothing before a week with no in-person night (breaks, Online-only weeks), never takes a
guide from an Online event, never posts the Zoom link and never pings anyone.
Only the Python standard library is used. Shared helpers come from weekly.py in this folder.

Commands:
    python discord/starters.py run                     Dry run: show the coming Saturday's post. Posts nothing.
    python discord/starters.py run --as-of 2026-12-12T10:05
                                                       Dry run, pretending it is that Eastern time.
    python discord/starters.py run --live              Post for real (GitHub Actions does this on Saturdays).
    python discord/starters.py check                   Check the #general-español webhook without posting.
    python discord/starters.py sample [--guide N] [--as-of DATE]
                                                       Post a starter to the test webhook in #server-bots:
                                                       guide number N, or the coming Saturday's.

Safety rules built in:
- Nothing is posted until LIVE_FROM is set, and never before that date.
- It only posts through a webhook in the club's own Discord server that isn't the #announcements or
  #server-bots one. After the first post it only ever posts to that same channel (kept in
  starters-posted.json as "_channel_id"; CHANNEL_ID overrides it).
- If the webhook secret isn't saved yet, it says so once and keeps trying every hour that day.
- Each Saturday is posted once. starters-posted.json marks it "posting" (and is pushed) before the
  message goes out, so a crash can't cause a second post. A run that finds "posting" reports it.
- Reports go to the "Discord log" issue, which GitHub emails to the owner. The webhook link and
  the Luma key are never printed or written to a file.
"""
import argparse
import json
import os
import pathlib
import re
import subprocess
import sys
import time
from datetime import date, datetime, timedelta, timezone

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))  # weekly.py sits next to this file
import weekly  # noqa: E402
from weekly import NotSent, Problem, TZ, day, local, notify, safe  # noqa: E402

# ---------- settings ----------
POST_WEEKDAY = 5        # Saturday (Monday = 0).
POST_HOUR = 10          # Eastern. Posts on the first run at or after this hour.
LIVE_FROM = date(2026, 12, 5)  # First Saturday to post, with the organizer's OK on Dec 4, 2026. None = off.
# One-off changes: {the usual Saturday: the day its starter goes out instead}. It doesn't post on that
# Saturday. The workflow needs a schedule line for the other day too.
MOVED = {date(2026, 12, 5): date(2026, 12, 6)}  # The first starter goes out on Sunday (organizer, Dec 5, 2026).
CHANNEL_ID = "1567008709018779678"  # The channel of the DISCORD_GENERAL_ESPANOL_WEBHOOK (not secret; set Dec 5, 2026). None = the channel of the first post.
GUILD_ID = "1567005705888866446"   # The club's Discord server (not secret).
OTHER_CHANNELS = {"1568234951642452000": "#announcements", "1567012405077221486": "#server-bots"}
WEBHOOK_SECRET = "DISCORD_GENERAL_ESPANOL_WEBHOOK"
TEST_WEBHOOK_SECRET = "DISCORD_SERVER_BOTS_WEBHOOK"

HERE = pathlib.Path(__file__).resolve().parent
REPO = HERE.parent
STARTERS = HERE / "starters.json"
POSTED = HERE / "starters-posted.json"
GUIDE_LINK = re.compile(r"https://docs\.google\.com/document/d/([\w-]+)")
IN_ACTIONS = os.environ.get("GITHUB_ACTIONS") == "true"


# ---------- pure logic (tested) ----------

def load_starters():
    """{guide doc ID: starter} for every conversation guide."""
    return {s["doc_id"]: s for s in json.loads(STARTERS.read_text(encoding="utf-8"))}


def guide_id(description_md):
    """The Google Doc ID of the guide linked in a Luma description, or None."""
    m = GUIDE_LINK.search(description_md or "")
    return m.group(1) if m else None


def week_guide(events, saturday):
    """(what, doc ID) for the week after `saturday` (Monday to Sunday).
    what is 'guide', 'no-in-person' (nothing to post) or 'no-guide-link' (a night without its guide)."""
    monday = saturday + timedelta(days=2)
    in_person = sorted((e for e in events
                        if monday <= local(e).date() < monday + timedelta(days=7) and not e.get("meeting_url")),
                       key=local)
    if not in_person:
        return "no-in-person", None
    for e in in_person:
        doc = guide_id(e.get("description_md"))
        if doc:
            return "guide", doc
    return "no-guide-link", None


def message(starter):
    return (f"**Pregunta de la semana**\n"
            f"{starter['question']}\n"
            f"*{starter['english']}*\n\n"
            f"Para ir más lejos: {starter['more']}\n\n"
            f"Palabras útiles: {starter['words']}\n\n"
            f"Guía de la semana: [{starter['title']}](https://docs.google.com/document/d/{starter['doc_id']}/edit)")


def post_saturday(today, moved=None):
    """The Saturday whose starter goes out on `today`, or None if today isn't a posting day.
    Normally that's today when it's a Saturday; `moved` (default MOVED) sends one Saturday's
    starter out on another day instead."""
    moved = MOVED if moved is None else moved
    for saturday, other_day in moved.items():
        if other_day == today:
            return saturday
    if today.weekday() == POST_WEEKDAY and today not in moved:
        return today
    return None


def is_due(now, posted, live_from, moved=None):
    """Due on a posting day from POST_HOUR, on or after live_from, and only once per Saturday.
    A Saturday that is only "waiting" for the webhook secret is still due."""
    now = now.astimezone(TZ)
    saturday = post_saturday(now.date(), moved)
    if live_from is None or saturday is None or saturday < live_from or now.hour < POST_HOUR:
        return False
    return posted.get(saturday.isoformat(), {}).get("status", "") in ("", "waiting")


def next_saturday(today):
    return today + timedelta(days=(POST_WEEKDAY - today.weekday()) % 7)


def channel_problem(info, expected):
    """Why this webhook must not be used, or None if it's fine. `expected` is the channel it has to
    belong to (CHANNEL_ID, or the channel of the first post); before the first post it only has to be
    in the club's server and not be the #announcements or #server-bots webhook."""
    if expected:
        if info["channel_id"] != str(expected):
            return f"The webhook posts to channel {info['channel_id']}, not #general-español ({expected})"
        return None
    if info["guild_id"] != GUILD_ID:
        return "The webhook isn't in the club's Discord server"
    if info["channel_id"] in OTHER_CHANNELS:
        return f"The webhook posts to {OTHER_CHANNELS[info['channel_id']]}, not #general-español"
    return None


# ---------- Luma ----------

def luma_week(saturday):
    """The coming week's Luma events (Monday to Sunday), each in-person one with its description."""
    def utc(d):
        return datetime(d.year, d.month, d.day, tzinfo=TZ).astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    monday = saturday + timedelta(days=2)
    page = weekly.luma(f"/v1/calendars/events/list?after={utc(monday)}&before={utc(monday + timedelta(days=7))}"
                       "&sort_direction=asc&pagination_limit=100")
    events = [e.get("event", e) for e in page.get("entries", [])]
    for e in events:
        if not e.get("meeting_url"):
            full = weekly.luma(f"/v1/events/get?event_id={e['id']}")
            e["description_md"] = full.get("event", full).get("description_md")
    return events


# ---------- record ----------

def load_posted():
    return json.loads(POSTED.read_text(encoding="utf-8")) if POSTED.exists() else {}


def save_posted(posted, commit_message):
    POSTED.write_text(json.dumps(posted, ensure_ascii=False, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    if not IN_ACTIONS:
        return

    def git(*args):
        subprocess.run(["git", *args], cwd=REPO, check=True, capture_output=True, text=True)

    git("config", "user.name", "github-actions[bot]")
    git("config", "user.email", "41898282+github-actions[bot]@users.noreply.github.com")
    git("add", str(POSTED.relative_to(REPO)))
    if subprocess.run(["git", "diff", "--cached", "--quiet"], cwd=REPO).returncode == 0:
        return
    git("commit", "-m", commit_message)
    for _ in range(3):
        try:
            git("pull", "--rebase", "--quiet")
            git("push", "--quiet")
            return
        except subprocess.CalledProcessError:
            time.sleep(5)
    raise Problem("Couldn't save discord/starters-posted.json to GitHub.")


# ---------- commands ----------

def expected_channel(posted):
    return CHANNEL_ID or posted.get("_channel_id")


def check_channel(url, posted):
    info = weekly.webhook_info(url)
    problem = channel_problem(info, expected_channel(posted))
    if problem:
        raise Problem(problem + ", so nothing was posted.")
    return info


def pick(saturday):
    """(what, starter or None, doc ID or None) for the post on `saturday`, read from Luma."""
    what, doc = week_guide(luma_week(saturday), saturday)
    if what != "guide":
        return what, None, doc
    starter = load_starters().get(doc)
    return ("guide" if starter else "no-starter"), starter, doc


def run(live, as_of=None):
    now = datetime.fromisoformat(as_of).replace(tzinfo=TZ) if as_of else datetime.now(TZ)
    posted = load_posted()
    if live:
        if LIVE_FROM is None:
            print("Not switched on yet (LIVE_FROM isn't set), so nothing was done.")
            return 0
        saturday = post_saturday(now.date())
        week = saturday.isoformat() if saturday else None
        if week and posted.get(week, {}).get("status") == "posting":
            posted[week]["status"] = "unknown"
            save_posted(posted, f"Discord starter: post for {week} interrupted")
            notify(f"PROBLEM: the conversation starter for Sat {week} was interrupted and may or may not have "
                   "gone out. Check #general-español. It won't be retried, to avoid a double post.")
            return 1
        if not is_due(now, posted, LIVE_FROM):
            print(f"Nothing due at {now:%a %Y-%m-%d %H:%M} Eastern.")
            return 0
    else:
        saturday = post_saturday(now.date()) or next_saturday(now.date())
    print(f"{'LIVE' if live else 'DRY RUN'} at {now:%a %Y-%m-%d %H:%M} Eastern, for the post on {day(saturday)}")

    what, starter, doc = pick(saturday)
    text = message(starter) if starter else None
    print(f"Coming week: {what}" + (f" (guide #{starter['guide']})" if starter else ""))
    print("----\n" + (text or "(nothing to post)") + "\n----")
    if not live:
        return 0

    key = saturday.isoformat()
    if text is None:
        posted[key] = {"status": "skipped", "what": what}
        save_posted(posted, f"Discord starter: nothing to post for {key}")
        if what == "no-guide-link":
            notify(f"Skipped the conversation starter for {day(saturday)}: next week's in-person night has no "
                   "conversation guide link on its Luma page.")
        elif what == "no-starter":
            notify(f"Skipped the conversation starter for {day(saturday)}: no starter is written for the guide "
                   f"linked on Luma (https://docs.google.com/document/d/{doc}/edit). Add it to discord/starters.json.")
        return 0

    if IN_ACTIONS and not os.environ.get(WEBHOOK_SECRET, "").strip():
        # The webhook isn't saved yet: say so once, then keep trying every hour today.
        if posted.get(key, {}).get("status") != "waiting":
            posted[key] = {"status": "waiting"}
            save_posted(posted, f"Discord starter: waiting for the webhook secret ({key})")
            notify(f"The conversation starter for {day(saturday)} (guide #{starter['guide']}) is ready, but the "
                   f"{WEBHOOK_SECRET} secret isn't saved yet. Make a webhook in #general-español and save its "
                   "link under that name (Settings → Secrets and variables → Actions). It then posts by itself "
                   "within the hour, until about 6 PM Eastern today.")
        else:
            print("Still waiting for the webhook secret.")
        return 0

    url = weekly.webhook(WEBHOOK_SECRET)
    info = check_channel(url, posted)
    posted[key] = {"status": "posting", "guide": starter["guide"], "at": now.isoformat(timespec="minutes")}
    save_posted(posted, f"Discord starter: posting for {key}")
    try:
        message_id = weekly.send(url, text)
    except NotSent as e:
        del posted[key]
        save_posted(posted, f"Discord starter: post for {key} refused, will retry")
        raise Problem(f"{e} Nothing was posted; the next run today tries again.") from None
    posted[key] = {"status": "posted", "guide": starter["guide"], "message_id": message_id,
                   "at": now.isoformat(timespec="minutes")}
    posted.setdefault("_channel_id", info["channel_id"])  # from now on, only ever post to this channel
    save_posted(posted, f"Discord starter: posted for {key}")
    link = f"https://discord.com/channels/{info['guild_id']}/{info['channel_id']}/{message_id}"
    notify(f"Posted the conversation starter in #general-español (guide #{starter['guide']}, "
           f"{starter['title']}): {link}")
    return 0


def check():
    info = weekly.webhook_info(weekly.webhook(WEBHOOK_SECRET))
    print(f"The webhook works. Its name is \"{info['name']}\". It posts to channel {info['channel_id']} "
          f"in server {info['guild_id']}.")
    expected = expected_channel(load_posted())
    problem = channel_problem(info, expected)
    if problem:
        raise Problem(problem + ".")
    print("That's the channel the starters go to." if expected else
          "It's in the club's server and isn't the #announcements or #server-bots webhook. "
          "The first post goes to its channel, and later posts must use the same one.")
    return 0


def sample(guide=None, as_of=None):
    if guide is not None:
        starter = next((s for s in load_starters().values() if s["guide"] == guide), None)
        if not starter:
            raise Problem(f"There is no starter for guide #{guide}.")
    else:
        saturday = next_saturday(datetime.fromisoformat(as_of).date() if as_of else datetime.now(TZ).date())
        what, starter, _ = pick(saturday)
        if not starter:
            print(f"Nothing would be posted on {day(saturday)} ({what}), so no sample was sent.")
            return 0
    url = weekly.webhook(TEST_WEBHOOK_SECRET)
    info = weekly.webhook_info(url)
    expected = expected_channel(load_posted())
    if expected and info["channel_id"] == str(expected):
        raise Problem("The test webhook points at #general-español. Use one in #server-bots.")
    weekly.send(url, message(starter))
    print(f"Sample for guide #{starter['guide']} sent to channel {info['channel_id']} (the test webhook).")
    return 0


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run")
    r.add_argument("--live", action="store_true")
    r.add_argument("--as-of")
    sub.add_parser("check")
    s = sub.add_parser("sample")
    s.add_argument("--guide", type=int)
    s.add_argument("--as-of")
    a = ap.parse_args()
    try:
        if a.cmd == "check":
            return check()
        if a.cmd == "sample":
            return sample(a.guide, a.as_of)
        return run(a.live, a.as_of)
    except Problem as e:
        if a.cmd == "run" and a.live:
            notify("Problem: " + safe(e))
        else:
            print("Problem:", safe(e))
        return 1


if __name__ == "__main__":
    sys.exit(main())
