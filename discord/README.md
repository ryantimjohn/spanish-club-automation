# Discord weekly post

Every Friday at about 9 AM Eastern, `discord/weekly.py` reads Luma and posts next week's events in **#announcements** on the club's Discord server, through a webhook (no bot):
- **A usual week:** "Next week at Spanish Club", then one line per night (day, time, place, RSVP link). A regular night that's off gets its own line, e.g. "No Online session Wed Nov 25."
- **The Friday before a week with no events:** one break note, e.g. "No Spanish Club Dec 21 – Jan 3. We're back Mon Jan 4 at St. Stephen's!" Nothing is posted the Friday after.
- **Nothing on Luma ahead:** no post, and one notice asking for the next season's events.

It never posts the Zoom link, never pings anyone (no @everyone), shows no link previews, and never mentions the conversation guides.

**Live from Fri Nov 13, 2026**, after the organizer approved a sample in #server-bots on Nov 10.

## What keeps it safe
- Nothing is posted until `LIVE_FROM` is set at the top of `weekly.py`, and never before that Friday.
- It posts only through a webhook that belongs to #announcements (`CHANNEL_ID`, not secret).
- Each Friday is posted once. `discord/posted.json` marks it "posting" before the message goes out, so a crash can't cause a double post. It's reported instead. If Discord turns the post down, the next run that morning tries again.

## Secrets (Settings → Secrets and variables → Actions)
- `DISCORD_ANNOUNCEMENTS_WEBHOOK`: the full webhook link for #announcements (Discord → #announcements → Edit Channel → Integrations → Webhooks).
- `DISCORD_SERVER_BOTS_WEBHOOK`: the full link of a test webhook in the private #server-bots, used only for samples.
- `LUMA_API_KEY`.

A webhook link works like a password for posting in its channel. Never paste it anywhere else. If one leaks, delete that webhook in Discord, make a new one and save the new link as the secret.

## Running it by hand (Actions → Discord → Run workflow)
- `test`: shows the coming Friday's post. Posts nothing. Put a date in `as_of` to see another Friday's.
- `sample`: posts the coming Friday's message (or `as_of`'s) to #server-bots, to see how it looks.
- `check-webhook`: checks the #announcements webhook without posting.
- `post-due`: a real run now. It still posts only on a Friday from 9 AM, and only once.

On the organizer's PC, `python discord/weekly.py run --as-of 2026-12-18T09:05` shows any Friday's post (it needs `LUMA_API_KEY`).

## How you'll hear about it
A comment on the **"Discord log"** issue after each post and for any problem. GitHub emails it to you.
- **"PROBLEM … may or may not have gone out"**: look in #announcements. It isn't retried, to avoid a double post.
- **"Discord says the webhook doesn't exist any more"**: the webhook was deleted or reset. Make a new one and save it as `DISCORD_ANNOUNCEMENTS_WEBHOOK`.

## To pause
Actions → Discord → "…" → Disable workflow. Or set `LIVE_FROM = None` in `weekly.py`.

# Discord conversation starter

Every Saturday at about 10 AM Eastern, `discord/starters.py` posts one **"Pregunta de la semana"** in **#general-español**, through its own webhook:
- **Which guide:** it reads the coming week's in-person events on Luma and takes the conversation guide linked on them. It matches on the guide's Google Doc ID, not on a week count, so an added or skipped night can't put the wrong starter out.
- **What it posts:** the starter written for that guide in `discord/starters.json`: one easy question with its English line, a harder follow-up ("Para ir más lejos"), three useful words, and a link to the guide at the bottom.
- **No post** before a week with no in-person night (breaks, Online-only weeks). It never takes a guide from an Online event.

The 52 starters (one per guide, reused every year) were approved by the organizer on Dec 4, 2026. The review doc is https://claude.ai/artifact/6u3gk17eG9scWAj5ekZWc7. To change a starter, edit its line in `starters.json`. Every line except #43's question is taken from the guide itself.

Discord is the club's own community, not social media, so the starter may link the guide (organizer, Dec 4, 2026). The Friday #announcements post still doesn't mention guides.

## What keeps it safe
- Nothing is posted until `LIVE_FROM` is set at the top of `starters.py`, and never before that Saturday.
- It posts only through a webhook in the club's own Discord server that isn't the #announcements or #server-bots one. Since Dec 5, 2026 it is locked to one channel: `CHANNEL_ID` in `starters.py` (not secret), taken from the saved webhook with `check-webhook`. If the webhook is ever replaced with one in another channel, nothing is posted and the "Discord log" issue says so. (With `CHANNEL_ID = None` it would lock to the channel of the first post, kept as `_channel_id` in `discord/starters-posted.json`.)
- If the webhook secret isn't saved yet, it says so once on the "Discord log" issue and keeps trying every hour that day.
- Each Saturday is posted once. `discord/starters-posted.json` marks it "posting" before the message goes out, so a crash can't cause a double post.

**Live from Sat Dec 5, 2026**, with the organizer's OK on Dec 4 after two samples in #server-bots.

## Moving one week's post to another day
`MOVED` at the top of `starters.py` lists one-off changes: `{the usual Saturday: the day its starter goes out instead}`. Nothing is posted on that Saturday. The other day's post is still for the same week and is recorded under the Saturday's date. The workflow only runs on Saturdays, so the other day also needs its own schedule line in `.github/workflows/discord-starters.yml`.

The first starter was moved this way: the webhook wasn't saved on Sat Dec 5, 2026, so it goes out on **Sun Dec 6, 2026** at 10 AM (organizer, Dec 5). Saturdays are unchanged from Dec 12. The Dec 6 entry in `MOVED` and the Dec 6 schedule line do nothing after that day and can be removed.

## Secrets
- `DISCORD_GENERAL_ESPANOL_WEBHOOK`: the full webhook link for #general-español.
- `DISCORD_SERVER_BOTS_WEBHOOK`: the test webhook in #server-bots, for samples.
- `LUMA_API_KEY`.

## Running it by hand (Actions → Discord starters → Run workflow)
- `test`: shows the coming Saturday's post. Posts nothing. Put a date in `as_of` to see another Saturday's.
- `sample`: posts a starter to #server-bots. Put a guide number (1–52) in `guide`, or leave it empty for the coming Saturday's.
- `check-webhook`: checks the #general-español webhook without posting.
- `post-due`: a real run now. It still posts only on a Saturday (or a day listed in `MOVED`) from 10 AM, and only once.

## How you'll hear about it
A comment on the **"Discord log"** issue after each post and for any problem:
- **"next week's in-person night has no conversation guide link"**: add the guide to that Luma event.
- **"no starter is written for the guide"**: a new guide was linked on Luma. Add its starter to `starters.json`.

## To pause
Actions → Discord starters → "…" → Disable workflow. Or set `LIVE_FROM = None` in `starters.py`.
