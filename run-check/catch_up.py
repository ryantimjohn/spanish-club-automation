"""The daily check-in: did what should have gone out today go out? It starts what GitHub missed.

GitHub's schedule ran hours late or not at all on Nov 11-13, 2026. So since Nov 28 this runs on GitHub
(the "Check-in" workflow, .github/workflows/checkin.yml), started by the Cloudflare timer at 9:37 AM,
11:37 AM and 1:37 PM Eastern; before, it ran on the organizer's computer. For each job it reads the
job's own record on GitHub (what was posted or sent), works out what was due by now, and reports it
with links. For Instagram that includes last night's 9 PM Stories, which can still go out the next
morning if missed. It also warns when the Cloudflare timer seems to have stopped, since then neither
the jobs nor this check-in start on time.

    python -I -X utf8 run-check/catch_up.py           # report only; changes nothing
    python -I -X utf8 run-check/catch_up.py --auto    # also start missed jobs and send the summary

With --auto, when something due hasn't gone out and no run of that job is queued or running, it
starts the job on GitHub with the same live action its schedule runs (post-due, send-due or
sync-now; the organizer's OK, Nov 13, 2026). Each job still decides for itself what is due and does
each thing only once, so starting one never double-posts. From 1 PM, or whenever something needs the
organizer, it also sends the summary to the "Daily check-in" issue through the "Check-in note"
workflow. That comment comes from GitHub's bot, so GitHub emails it to the owner.

It also reads the "Instagram log" and "Facebook log" issues. If Meta refused the club's app key there
(code 190, or the app deleted or not live) and nothing has posted since, it says so plainly, so the
organizer knows to look at the Spanish Club Poster app.

A job whose workflow is turned off on GitHub (paused by hand, such as Instagram from Dec 7, 2026 while
Meta reviews the app) gets one plain "paused" line and is neither checked nor started, so a pause
never raises alarms. The timer check then looks at the jobs that are still on.

Exit code 0 means everything due went out (or is on its way), 1 means something needs the organizer,
and 2 means it couldn't check.
"""
import argparse
import importlib.util
import json
import pathlib
import re
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

REPO_NAME = "ryantimjohn/spanish-club-automation"
ROOT = pathlib.Path(__file__).resolve().parent.parent
TZ = ZoneInfo("America/New_York")
REPORT_FROM = 13  # Eastern hour from which --auto always sends the day's summary
DISCORD_SERVER = "1567005705888866446"  # the club's Discord server id (not secret), for message links


def load_module(name, path):
    spec = importlib.util.spec_from_file_location(name, ROOT / path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


# ---- reading GitHub ----------------------------------------------------------------------

def sh(args, **kw):
    return subprocess.run(args, cwd=ROOT, capture_output=True, text=True, encoding="utf-8", timeout=120, **kw)


_FETCHED = False


def on_github(path, default):
    """A JSON record as it is on GitHub now (the jobs push their records there). The working copy
    is never touched."""
    global _FETCHED
    if not _FETCHED:
        out = sh(["git", "fetch", "-q", "origin", "main"])
        if out.returncode != 0:
            raise RuntimeError(f"git fetch failed: {out.stderr.strip()[:200]}")
        _FETCHED = True
    out = sh(["git", "show", f"origin/main:{path}"])
    return json.loads(out.stdout) if out.returncode == 0 and out.stdout.strip() else default


def runs_today(file, now):
    """Today's (Eastern) runs of a workflow: event, status, conclusion, created_at."""
    start = datetime.combine(now.date(), datetime.min.time(), TZ).astimezone(timezone.utc)
    out = sh(["gh", "run", "list", "-R", REPO_NAME, "-w", file, "-L", "50",
              "--json", "event,status,conclusion,createdAt"])
    if out.returncode != 0:
        raise RuntimeError(f"gh run list failed for {file}: {out.stderr.strip()[:200]}")
    runs = json.loads(out.stdout or "[]")
    return [r for r in runs if datetime.fromisoformat(r["createdAt"].replace("Z", "+00:00")) >= start]


def busy(runs):
    return any(r["status"] != "completed" for r in runs)


def et(stamp):
    """'2026-11-13T09:00' or an ISO time with offset, as Eastern."""
    d = datetime.fromisoformat(str(stamp).replace("Z", "+00:00"))
    return d.replace(tzinfo=TZ) if d.tzinfo is None else d.astimezone(TZ)


def clock(d):
    return d.strftime("%I:%M %p").lstrip("0")


def clock_on(d, now):
    """The time, with "yesterday" when it isn't today."""
    return clock(d) if d.date() == now.date() else f"{clock(d)} yesterday"


# ---- what each job owes today -------------------------------------------------------------
# Each returns (lines, pending, needs_you): report lines, True if something due hasn't gone out and
# can still go out (so starting the job would help), and lines for things the organizer must handle.

def instagram(now, post):
    manifest = on_github("manifest.json", {"items": [], "approved": {}})
    log = on_github("log/posted.json", {})
    approved = manifest.get("approved", {})
    lines, pending, needs = [], False, []
    for item in manifest.get("items", []):
        at = et(item["post_at"])
        # Today's posts, and last night's (a night's Story posts at 9 PM the evening before, and if it was
        # missed it can still go out the next morning, until its night starts).
        last_night = at.date() == now.date() - timedelta(days=1) and at.hour >= 18
        if at.date() != now.date() and not last_night:
            continue
        name = f'"{item.get("what") or item["id"]}"'
        entry = log.get(item["id"])
        if entry:
            st = entry.get("status")
            link = entry.get("permalink", "")
            when = f" at {clock_on(et(entry['at']), now)}" if entry.get("at") else ""
            lines.append(f"Instagram: {name} {st}{when} {link}".rstrip())
            if st not in ("posted", "skipped"):
                needs.append(f"Instagram: {name} is marked {st}. Check Instagram and the Instagram log issue.")
        elif approved.get(item["id"]) != item.get("fingerprint"):
            lines.append(f"Instagram: {name} isn't approved, so it won't post.")
            if now >= at:
                needs.append(f"Instagram: {name} was due at {clock_on(at, now)} but isn't approved.")
        elif now < at:
            lines.append(f"Instagram: {name} is due at {clock(at)}.")
        elif now < post.ig_deadline(item):
            lines.append(f"Instagram: {name} was due at {clock_on(at, now)} and hasn't posted yet.")
            pending = True
        else:
            lines.append(f"Instagram: {name} was due at {clock_on(at, now)} and is now too late to post.")
            needs.append(f"Instagram: {name} didn't post, and it's past its last posting time. Post it by hand "
                         "if it still matters.")
    # Facebook: the Friday feed post, from FB_LIVE_FROM.
    fb_log = log.get("facebook", {})
    for name, entry in fb_log.items():
        if isinstance(entry, dict) and entry.get("status") == "posted" and entry.get("at") \
                and et(entry["at"]).date() == now.date():
            lines.append(f"Facebook: {name} posted at {clock(et(entry['at']))} {entry.get('permalink', '')}".rstrip())
    if post.FB_LIVE_FROM is not None:
        due, missed = post.fb_due(manifest.get("items", []), fb_log, now, post.FB_LIVE_FROM, approved)
        for item in due:
            lines.append(f"Facebook: \"{item.get('what') or item['id']}\" hasn't posted yet.")
            pending = True
        for item in missed:
            needs.append(f"Facebook: \"{item.get('what') or item['id']}\" didn't post in time.")
    return lines, pending, needs


def discord(now, weekly):
    posted = on_github("discord/posted.json", {})
    today = now.date().isoformat()
    if now.weekday() != 4:
        return [], False, []
    if weekly.LIVE_FROM is None or now.date() < weekly.LIVE_FROM:
        return ["Discord: not switched on yet."], False, []
    entry = posted.get(today)
    if entry:
        st = entry.get("status")
        link = (f"https://discord.com/channels/{DISCORD_SERVER}/{weekly.CHANNEL_ID}/{entry['message_id']}"
                if entry.get("message_id") else "")
        when = f" at {clock(et(entry['at']))}" if entry.get("at") else ""
        needs = [] if st in ("posted", "skipped") else [f"Discord: today's post is marked {st}. Check #announcements."]
        return [f"Discord: {st}{when} {link}".rstrip()], False, needs
    if weekly.is_due(now, posted, weekly.LIVE_FROM):
        return ["Discord: today's post hasn't gone out yet."], True, []
    return [f"Discord: due at {weekly.POST_HOUR} AM."], False, []


def invites(now, invite):
    sent = on_github("luma-invites/sent.json", {})
    after = (now - timedelta(days=1)).astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    events = [e.get("event", e) for e in invite.paginate(f"/v1/calendars/events/list?after={after}&sort_direction=asc")]
    names = {e["id"]: f"{e['name']} ({invite.nice(e['start_at'])})" for e in events}
    lines, needs = [], []
    for eid, info in sent.items():
        if info.get("at") and et(info["at"]).date() == now.date():
            what = names.get(eid, eid)
            if info.get("status") == "sent":
                lines.append(f"Luma invites: sent for {what} at {clock(et(info['at']))} "
                             f"({info.get('invited', '?')} invited)")
            else:
                lines.append(f"Luma invites: {what} is marked {info.get('status')}.")
                needs.append(f"Luma invites for {what} were interrupted. Check its guest list on Luma.")
    if invite.LIVE_FROM is None:
        return lines + ["Luma invites: not switched on."], False, needs
    due = [e for e in events if invite.is_due(e, now, sent, invite.LIVE_FROM)]
    if due and now.hour < invite.SEND_HOUR:
        lines.append(f"Luma invites: due at {invite.SEND_HOUR} AM for " + "; ".join(names[e["id"]] for e in due) + ".")
        return lines, False, needs
    for e in due:
        lines.append(f"Luma invites: not sent yet for {names[e['id']]}.")
    if not lines:
        lines.append("Luma invites: nothing due today.")
    return lines, bool(due), needs


def sync_job(label, now, mod, runs, note_off):
    if mod.LIVE_FROM is None or now.date() < mod.LIVE_FROM:
        return [f"{label}: {note_off}"], False, []
    ok = [r for r in runs if r["conclusion"] == "success"]
    if ok:
        first = min(et(r["createdAt"]) for r in ok)
        return [f"{label}: synced at {clock(first)}."], False, []
    failed = [r for r in runs if r["status"] == "completed" and r["conclusion"] not in ("success", "skipped", "cancelled")]
    needs = [f"{label}: today's sync failed. See its log issue."] if failed else []
    return [f"{label}: not synced yet today."], not failed, needs


# ---- Meta app errors ---------------------------------------------------------------------
# Instagram and Facebook both post through one Meta app, "Spanish Club Poster". When Meta refuses its
# key (the app deleted or not live, or the key expired), the jobs comment FAILED with Meta's error on
# their log issues. The usual lines would only say "hasn't posted" or "missed", so this says why.

META_LOGS = {"Instagram": ("Instagram log", "Posted:"), "Facebook": ("Facebook log", "Posted on Facebook:")}
BOT = "github-actions[bot]"  # the repo is public, so only the jobs' own comments count
META_APP_ERROR = re.compile(
    r'"code"\s*:\s*190\b|application has been deleted|error validating (application|access token)|not live', re.I)


def meta_app_error(body):
    """Meta's message when a FAILED notice is a Meta app or key error, else None."""
    if "FAILED" not in body or not META_APP_ERROR.search(body):
        return None
    m = re.search(r'"message"\s*:\s*"([^"]+)"', body)
    return m.group(1) if m else "Meta refused the app's key"


def meta_problems(logs, now):
    """Needs-you lines for each Meta app error that no post has gone through since.
    logs: "Instagram" or "Facebook" -> that log issue's recent comments, oldest first."""
    needs = []
    for label, comments in logs.items():
        posted, problem = META_LOGS[label][1], None
        for c in comments:
            if (c.get("user") or {}).get("login") != BOT:
                continue
            body = c.get("body", "")
            msg = meta_app_error(body)
            if msg:
                problem = (msg, et(c["created_at"]))
            elif posted in body:
                problem = None
        if problem:
            msg, at = problem
            needs.append(f'{label}: Meta refused the app\'s key at {clock_on(at, now)} ("{msg}"). Check that the '
                         "Spanish Club Poster app is still Live at developers.facebook.com, and that its key works.")
    return needs


def meta_log_comments(now):
    """The Instagram and Facebook log issues' comments since 6 PM yesterday (so last night's Stories
    count too), oldest first."""
    since = (datetime.combine(now.date(), datetime.min.time(), TZ) - timedelta(hours=6)).astimezone(timezone.utc)
    out = sh(["gh", "api", f"repos/{REPO_NAME}/issues?state=open&per_page=100", "--jq", "[.[] | {number, title}]"])
    if out.returncode != 0:
        raise RuntimeError(f"gh api failed for the log issues: {out.stderr.strip()[:200]}")
    numbers = {i["title"]: i["number"] for i in json.loads(out.stdout or "[]")}
    logs = {}
    for label, (title, _) in META_LOGS.items():
        if title not in numbers:
            continue
        out = sh(["gh", "api", f"repos/{REPO_NAME}/issues/{numbers[title]}/comments"
                               f"?since={since:%Y-%m-%dT%H:%M:%SZ}&per_page=100"])
        if out.returncode != 0:
            raise RuntimeError(f"gh api failed for the {title} issue: {out.stderr.strip()[:200]}")
        logs[label] = json.loads(out.stdout or "[]")
    return logs


# ---- the Cloudflare timer ----------------------------------------------------------------
# The timer starts the jobs and this check-in. If it stops, GitHub's late backup schedule may still
# start the check-in, so the check-in says so. It looks at the timer's last two start times due by now,
# across every job that's on (a paused job's starts are refused, so they don't count): if no job got
# its start at either time, the timer looks stopped. One missed start alone isn't reported.

def timer_problem(now, runs, cr, paused=frozenset()):
    """A needs-you line if the timer looks stopped. runs: workflow file -> today's runs (gh run list);
    cr: run-check/check_runs.py, which reads the timer's times; paused: workflow files turned off."""
    slots = {}
    for job in cr.JOBS:
        if job.file in paused:
            continue
        for s in cr.timer_slots(job, now.date()):
            if s + cr.TIMER_GRACE <= now:
                slots.setdefault(s, set()).add(job.file)
    due = sorted(slots)[-2:]
    if not due:
        return []
    for s in due:
        for file in slots[s]:
            if any(r["event"] == "workflow_dispatch" and s <= et(r["createdAt"]) < s + cr.TIMER_GRACE
                   for r in runs.get(file, [])):
                return []
    return [f"The Cloudflare timer didn't start anything at {' or '.join(clock(s) for s in due)}, so it may have "
            "stopped. Check the spanish-club-timer Worker on Cloudflare (Workers > spanish-club-timer > Logs)."]


# ---- paused workflows --------------------------------------------------------------------
# Turning a workflow off on GitHub (gh workflow disable, or Actions > the workflow > Disable) pauses
# that job. The check-in then skips it, with one line in the summary, until it's turned back on.

def workflow_states():
    """Workflow file -> its state on GitHub: active, disabled_manually, disabled_inactivity, ..."""
    out = sh(["gh", "workflow", "list", "-R", REPO_NAME, "--all", "--json", "path,state"])
    if out.returncode != 0:
        raise RuntimeError(f"gh workflow list failed: {out.stderr.strip()[:200]}")
    return {pathlib.PurePosixPath(w["path"]).name: w["state"] for w in json.loads(out.stdout or "[]")}


def paused_note(label, file, state):
    """(report line, needs-you lines) for a job whose workflow isn't on. Turned off by hand is a
    pause the organizer chose, so it's only reported. Turned off by GitHub (say, after 60 days
    without activity) wasn't chosen, so it needs the organizer."""
    what = "nothing posts to Instagram or Facebook" if file == "instagram.yml" else "it doesn't run"
    if state == "disabled_manually":
        return f"{label}: paused. Its workflow is turned off on GitHub, so {what}.", []
    return (f"{label}: off ({state}), so {what}.",
            [f"{label}: GitHub turned its workflow off ({state}). To turn it back on: GitHub > Actions > "
             f"{label} > Enable workflow."])


# ---- starting jobs and sending the note ---------------------------------------------------

def start(file, action):
    out = sh(["gh", "workflow", "run", file, "-R", REPO_NAME, "-f", f"action={action}"])
    return out.returncode == 0, (out.stdout or out.stderr).strip()[:200]


def send_note(text):
    out = sh(["gh", "workflow", "run", "checkin-note.yml", "-R", REPO_NAME, "-f", f"text={text}"])
    return out.returncode == 0, (out.stdout or out.stderr).strip()[:200]


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--auto", action="store_true", help="start missed jobs, and send the summary from 1 PM")
    ap.add_argument("--note", action="store_true", help="send the summary now, whatever the time")
    args = ap.parse_args(argv)
    now = datetime.now(TZ)

    post = load_module("ig_post", "post.py")
    weekly = load_module("discord_weekly", "discord/weekly.py")
    invite = load_module("luma_invite", "luma-invites/invite.py")
    eventbrite = load_module("eventbrite_sync", "eventbrite/sync.py")
    meetup = load_module("meetup_sync", "meetup/sync.py")

    jobs = [
        ("Instagram", "instagram.yml", "post-due", lambda r: instagram(now, post)),
        ("Discord", "discord.yml", "post-due", lambda r: discord(now, weekly)),
        ("Luma invites", "luma-invites.yml", "send-due", lambda r: invites(now, invite)),
        ("Eventbrite", "eventbrite.yml", "sync-now",
         lambda r: sync_job("Eventbrite", now, eventbrite, r, "not switched on.")),
        ("Meetup", "meetup.yml", "sync-now",
         lambda r: sync_job("Meetup", now, meetup, r, "not switched on.")),
    ]
    report, needs, started, broken, todays = [], [], [], False, {}
    try:
        states = workflow_states()
    except Exception as e:  # noqa: BLE001 - report and keep going, as if every job were on
        report.append(f"Paused jobs: COULDN'T CHECK ({str(e)[:200]})")
        broken, states = True, {}
    paused = {f for f, st in states.items() if st != "active"}
    for label, file, action, check in jobs:
        if file in paused:
            line, need = paused_note(label, file, states[file])
            report.append(line)
            needs += need
            continue
        try:
            runs = todays[file] = runs_today(file, now)
            lines, pending, need = check(runs)
        except Exception as e:  # noqa: BLE001 - report and keep going
            report.append(f"{label}: COULDN'T CHECK ({str(e)[:200]})")
            broken = True
            continue
        report += lines
        needs += need
        if pending and busy(runs):
            report.append(f"{label}: a run is already going, so nothing was started.")
        elif pending and args.auto:
            ok, msg = start(file, action)
            started.append(f"{label} ({action})" if ok else f"{label} (couldn't start: {msg})")
            if not ok:
                needs.append(f"{label}: something is due but the check-in couldn't start the job: {msg}")
        elif pending:
            report.append(f"{label}: would start {action} (run with --auto).")
    try:
        # Instagram and Facebook both post from instagram.yml; while it's paused, the app's errors are known.
        if "instagram.yml" not in paused:
            needs += meta_problems(meta_log_comments(now), now)
    except Exception as e:  # noqa: BLE001 - report and keep going
        report.append(f"Meta app check: COULDN'T CHECK ({str(e)[:200]})")
        broken = True
    try:
        cr = load_module("check_runs", "run-check/check_runs.py")
        runs = {j.file: todays[j.file] if j.file in todays else runs_today(j.file, now)
                for j in cr.JOBS if j.file not in paused}
        needs += timer_problem(now, runs, cr, paused)
    except Exception as e:  # noqa: BLE001 - report and keep going
        report.append(f"Timer check: COULDN'T CHECK ({str(e)[:200]})")
        broken = True

    head = f"Check-in for {now:%a %b %d} at {clock(now)} Eastern"
    text = "\n".join([head] + [f"- {line}" for line in report]
                     + ([f"Started now because GitHub hadn't run them: {', '.join(started)}. "
                         "Each job comments on its own log issue when it posts or sends."] if started else [])
                     + (["Needs you:"] + [f"- {n}" for n in needs] if needs else []))
    print(text)
    if args.note or (args.auto and (now.hour >= REPORT_FROM or needs or broken)):
        ok, msg = send_note(text)
        print("Summary sent to the Daily check-in issue." if ok else f"Couldn't send the summary: {msg}")
    return 2 if broken else 1 if needs else 0


if __name__ == "__main__":
    sys.exit(main())
