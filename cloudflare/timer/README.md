# Spanish Club timer (Cloudflare)

GitHub's own schedule ran hours late, or not at all, on Nov 11 to 13, 2026. A job started through GitHub's API ("Run workflow"), though, starts within seconds. So this small Cloudflare Worker is the club's timer. It wakes at :07 and :37 past every hour, and starts the GitHub jobs due at that Eastern time. Each start uses the same live action the job's GitHub schedule runs. The jobs still check the time themselves and do each thing only once, so an extra start never double-posts.

| Job | Started at (Eastern) |
| --- | --- |
| Instagram (`post-due`) | every hour at :07, 8:07 AM to 6:07 PM, then 9:07, 9:37 and 10:07 PM for the night Stories (posted at 9 PM the evening before) |
| Luma invites (`send-due`) | 10:07 AM, 12:07 PM, 3:07 PM |
| Discord (`post-due`) | Fridays 9:07 AM, 10:07 AM, 12:07 PM |
| Eventbrite (`sync-now`) | 10:37 AM |
| Meetup (`sync-now`) | 10:37 AM (live since Nov 17, 2026) |
| Check-in (`check`) | 9:37 AM, 11:37 AM, 1:37 PM (since Nov 28, 2026) |
| Discord starters (`post-due`) | Saturdays 10:07 AM, 12:07 PM, 3:07 PM (since Dec 5, 2026); once on Sun Dec 6, 2026 at 10:07 AM and 12:07 PM |

A job can run on weekdays (`days`) or, for a one-off, only on Eastern dates (`dates: ["2026-12-06"]`).

There are three backups:
- **GitHub's own schedules** still run, late. The extra runs are harmless, and Eventbrite and Meetup skip once that day's sync has run.
- **The daily check-in** (`run-check/catch_up.py`) runs on GitHub as the Check-in workflow, which this timer starts at 9:37 AM, 11:37 AM and 1:37 PM, with GitHub's own schedule as a late backup. It starts anything that still hasn't gone out, including a night Story that didn't post the evening before. It also warns if this timer's last two Instagram starts didn't happen, so a stopped timer gets noticed. Until Nov 28, 2026 it ran on the organizer's computer.
- **The Sunday Instagram key check** stays on GitHub's schedule.

## The GitHub key

The Worker's secret `GITHUB_TOKEN` is a fine-grained GitHub personal access token. It has access to this repository only, with **Actions: Read and write** and nothing else. It can start the repo's workflows, but it can't read their secrets or change code. It's never printed or logged.
- **Make it:** github.com → Settings → Developer settings → Fine-grained tokens.
- **When it expires:** starts fail with a 401, and the check-in reports the misses. Make a new key, then run `npx wrangler@4 secret put GITHUB_TOKEN` in this folder and paste it.

## Deploying (from this folder)

```bash
npx wrangler@4 login                      # the organizer signs in to Cloudflare in the browser
npx wrangler@4 deploy                     # uploads src/index.js and the cron
npx wrangler@4 secret put GITHUB_TOKEN    # the organizer pastes the GitHub key at the prompt
npx wrangler@4 tail                       # optional: watch its log live
```

`workers_dev = false`, so the Worker has no public web address. It only runs on its timer.

**To change a time,** edit `SCHEDULE` in `src/index.js` (times must be at :07 or :37), run the tests, then deploy again. **To pause it,** go to the Cloudflare dashboard → Workers → spanish-club-timer → Settings → Triggers, and delete the cron. Or run `npx wrangler@4 delete`.

## Tests

```bash
node --test cloudflare/timer/test/schedule.test.mjs
```
