// Tests for the timer's schedule. Run: node --test cloudflare/timer/test/schedule.test.mjs
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync, readdirSync } from "node:fs";
import { dueAt, eastern, easternDate, SCHEDULE } from "../src/index.js";

const names = (d) => dueAt(new Date(d)).map((j) => `${j.workflow} ${j.action}`);

test("Eastern time in winter and summer", () => {
  assert.deepEqual(eastern(new Date("2026-11-13T14:07:00Z")), { day: 5, time: "09:07" });
  assert.deepEqual(eastern(new Date("2026-07-03T13:07:00Z")), { day: 5, time: "09:07" });
  assert.deepEqual(eastern(new Date("2026-11-14T04:37:00Z")), { day: 5, time: "23:37" });
});

test("Friday 9:07 AM starts Instagram and Discord", () => {
  assert.deepEqual(names("2026-11-13T14:07:00Z"), ["instagram.yml post-due", "discord.yml post-due"]);
  assert.deepEqual(names("2026-07-03T13:07:00Z"), ["instagram.yml post-due", "discord.yml post-due"]);
});

test("Discord only on Fridays, invites at 10:07, syncs at 10:37", () => {
  assert.deepEqual(names("2026-11-12T14:07:00Z"), ["instagram.yml post-due"]);
  assert.deepEqual(names("2026-11-12T15:07:00Z"), ["instagram.yml post-due", "luma-invites.yml send-due"]);
  assert.deepEqual(names("2026-11-12T15:37:00Z"), ["eventbrite.yml sync-now", "meetup.yml sync-now"]);
});

test("9 PM night Stories: Instagram at 9:07, 9:37 and 10:07 PM", () => {
  assert.deepEqual(names("2026-11-17T02:07:00Z"), ["instagram.yml post-due"]); // Mon 9:07 PM, winter
  assert.deepEqual(names("2026-11-17T02:37:00Z"), ["instagram.yml post-due"]);
  assert.deepEqual(names("2026-11-17T03:07:00Z"), ["instagram.yml post-due"]);
  assert.deepEqual(names("2026-07-07T01:07:00Z"), ["instagram.yml post-due"]); // Mon 9:07 PM, summer
});

test("the check-in at 9:37 AM, 11:37 AM and 1:37 PM", () => {
  assert.deepEqual(names("2026-11-24T14:37:00Z"), ["checkin.yml check"]); // Tue 9:37 AM, winter
  assert.deepEqual(names("2026-11-24T16:37:00Z"), ["checkin.yml check"]);
  assert.deepEqual(names("2026-11-24T18:37:00Z"), ["checkin.yml check"]);
  assert.deepEqual(names("2026-07-07T13:37:00Z"), ["checkin.yml check"]); // Tue 9:37 AM, summer
});

test("Discord starters on Saturdays at 10:07, 12:07 and 3:07 PM", () => {
  const starters = (d) => names(d).filter((n) => n.startsWith("discord-starters.yml"));
  assert.deepEqual(starters("2026-12-12T15:07:00Z"), ["discord-starters.yml post-due"]); // Sat 10:07 AM
  assert.deepEqual(starters("2026-12-12T17:07:00Z"), ["discord-starters.yml post-due"]);
  assert.deepEqual(starters("2026-12-12T20:07:00Z"), ["discord-starters.yml post-due"]);
  assert.deepEqual(starters("2026-12-12T14:07:00Z"), []); // 9:07 AM, before the 10 AM post
  assert.deepEqual(starters("2026-12-11T15:07:00Z"), []); // Friday
});

test("a one-off date: this week's starter on Sun Dec 6 at 10:07 and 12:07", () => {
  const starters = (d) => names(d).filter((n) => n.startsWith("discord-starters.yml"));
  assert.deepEqual(starters("2026-12-06T15:07:00Z"), ["discord-starters.yml post-due"]); // Sun 10:07 AM
  assert.deepEqual(starters("2026-12-06T17:07:00Z"), ["discord-starters.yml post-due"]); // Sun 12:07 PM
  assert.deepEqual(starters("2026-12-06T20:07:00Z"), []); // 3:07 PM isn't in the one-off
  assert.deepEqual(starters("2026-12-13T15:07:00Z"), []); // other Sundays: nothing
  assert.equal(easternDate(new Date("2026-12-07T04:30:00Z")), "2026-12-06"); // 11:30 PM Eastern, Sunday
});

test("nothing overnight or in the early evening", () => {
  assert.deepEqual(names("2026-11-13T07:07:00Z"), []);
  assert.deepEqual(names("2026-11-14T01:07:00Z"), []); // 8:07 PM Eastern
  assert.deepEqual(names("2026-11-17T03:37:00Z"), []); // 10:37 PM Eastern
});

test("every time is on the cron's :07 or :37", () => {
  const toml = readFileSync(new URL("../wrangler.toml", import.meta.url), "utf8");
  assert.match(toml, /crons = \["7,37 \* \* \* \*"\]/);
  for (const j of SCHEDULE) for (const t of j.times) assert.match(t, /^\d\d:(07|37)$/, `${j.workflow} ${t}`);
});

test("each job is a real workflow with that action", () => {
  const dir = new URL("../../../.github/workflows/", import.meta.url);
  const files = new Set(readdirSync(dir));
  for (const j of SCHEDULE) {
    assert.ok(files.has(j.workflow), j.workflow);
    const yml = readFileSync(new URL(j.workflow, dir), "utf8");
    assert.match(yml, new RegExp(`options: \\[[^\\]]*\\b${j.action}\\b`), `${j.workflow} has ${j.action}`);
  }
});
