# NOTES.md — cron-explain

## Status
Seeded: 2026-06-07 (Sunday seed work)
Test suite: 2026-06-08 (Monday build — 63 tests, then 88 tests after alias + hour-range work)
Polish build: 2026-06-10 (Wednesday — 89 tests passing)
Ship-ready check: 2026-06-11 (Thursday — full CLI exercise, symlink confirmed, ship-ready)
Week 14 — ship target Friday 2026-06-12 (one day early)

---

## Design

### Problem
Cron expressions are universally used and universally misread. Even experienced developers
google `0 9 * * 1-5` every time. This tool eliminates the lookup: one command, plain English.

### Interface

```
cron-explain "0 9 * * 1-5"
→ Every weekday at 9:00 AM

cron-explain "*/15 * * * *"
→ Every 15 minutes

cron-explain "0 0 1 * *"
→ On the 1st of every month at midnight

cron-explain "30 4 1,15 * *"
→ On the 1st and 15th of every month at 4:30 AM

cron-explain "0 9 * * 1-5" --next 3
→ Every weekday at 9:00 AM
  Next runs:
    Mon 2026-06-09 09:00
    Tue 2026-06-10 09:00
    Wed 2026-06-11 09:00

cron-explain --stdin  (reads one expression per line from stdin)
```

### Args
- `expression` — positional, the cron string (5 fields)
- `--next N` — print the next N scheduled run times from now
- `--stdin` — read expressions from stdin (one per line)
- `--json` — output as JSON (`{"expression": ..., "description": ..., "next": [...]}`)
- `--quiet` — suppress description, only print next runs (requires `--next`)

### Field Order
Standard 5-field: `minute hour day-of-month month day-of-week`
- minute: 0–59
- hour: 0–23
- day-of-month: 1–31
- month: 1–12 (also accepts JAN–DEC)
- day-of-week: 0–7 (0 and 7 = Sunday; also accepts SUN–SAT)

Special values: `*` (any), `,` (list), `-` (range), `/` (step), `?` (treated as `*`)

---

## English Generation Strategy

Build description from parts:
1. Time part: "at 9:00 AM" / "at the top of every hour" / "every 15 minutes"
2. Day-of-week part: "every weekday" / "on Monday, Wednesday, Friday" / "every day"
3. Day-of-month part: "on the 1st" / "on the 1st and 15th"
4. Month part: "in January" / "every month"

Combine with precedence:
- If minute is step (`*/N`): lead with "Every N minutes"
- If hour is step (`*/N`): lead with "Every N hours"
- Otherwise: lead with frequency + time

### Known Phrases
| Pattern | English |
|---------|---------|
| `* * * * *` | Every minute |
| `*/N * * * *` | Every N minutes |
| `0 * * * *` | Every hour (at :00) |
| `0 */N * * *` | Every N hours (at :00) |
| `0 H * * *` | Every day at H:00 AM/PM |
| `M H * * *` | Every day at H:MM AM/PM |
| `M H * * 1-5` | Every weekday at H:MM AM/PM |
| `M H * * 0,6` | Every weekend day at H:MM AM/PM |
| `M H D * *` | On the Dth of every month at H:MM |
| `0 0 1 * *` | On the 1st of every month at midnight |
| `0 0 * * 0` | Every Sunday at midnight |
| `@reboot` | (bonus: on system reboot) |

---

## --next Implementation

Parse each field into a set of valid integers.
From `now`, iterate forward minute by minute until:
  (minute in minute_set) and (hour in hour_set) and (dom in dom_set)
  and (month in month_set) and (dow in dow_set)
Collect N matches, format as `Day YYYY-MM-DD HH:MM`.

Optimization: skip ahead by whole hours/days when minute doesn't match.

---

## Validation

Invalid expressions should print a clear error:
```
Error: field 1 (minute) value '75' is out of range (0–59)
Error: expression has 4 fields; expected 5
```

---

## Test Plan

- Basic single-field wildcards (`* * * * *`)
- Step values (`*/5`, `*/15`, `*/2`)
- Ranges (`1-5`, `0-6`)
- Lists (`1,3,5`, `1,15`)
- Mixed (`0,30 9-17 * * 1-5` → "Every weekday from 9:00 AM to 5:00 PM at :00 and :30")
- Named months/days (`0 9 * JAN MON`)
- `--next` correctness against known future dates
- `--json` output shape
- `--stdin` multi-line input
- Invalid expressions (field count, range overflow, bad chars)

Target: 40+ tests, stdlib only.

---

## Decisions Log

2026-06-07: 5-field only (no seconds field, no @reboot macro in v0.1.0).
  Rationale: standard crontab format. Macros and 6-field are v0.2 if there's demand.

2026-06-07: Month/day names normalized to ints during parse.
  Rationale: simpler than dual-tracking strings; display can re-derive from int.

---

## Final Ship Check (2026-06-11)

All CLI paths exercised manually:
- `cron-explain "expr"` — plain text output ✓
- `--next N` — correct future dates ✓
- `--json` with and without `--next` ✓
- `--quiet --next N` — next-only output ✓
- `--stdin` — multi-line, mixed valid/invalid ✓
- Invalid expression error message and exit 1 ✓
- `@alias` forms all working ✓
- Symlink to `~/.local/bin/cron-explain` confirmed ✓

Known v0.1.0 limitation (v0.2 candidate): multi-minute + hour-range
combinations (e.g. `0,30 9-17 * * 1-5`) list all times individually
rather than producing "at :00 and :30 from 9 AM to 5 PM". Correct, not
compact.

---

## Bugs Fixed (2026-06-10)

- `describe()` produced "On the 1st of every month in January" when month was restricted — "every month in January" is self-contradictory. Fixed: when `month_phrase` is present in the DOM path, drop "every month" entirely. Outputs "On the 1st in January at midnight" now.
- Regression test added: `test_yearly_no_redundant_every_month` (89 tests total).

## Bugs Fixed (2026-06-08)

- `describe()` used `str.capitalize()` which lowercased everything after the first letter, turning "every Sunday" into "Every sunday". Replaced with `_cap()` helper that only upcases position 0.
- `describe()` fall-through for "every hour" was prepending `dow_phrase` ("Every day"), producing "Every day every hour". Fixed by catching all `time_phrase.startswith("every ")` patterns before the dow-prepend branch.

## Lessons from prior tools

- csv-diff: field count validation catches bad inputs early — do the same here
- git-whoowns: keep output width reasonable (80 cols) for terminal use
- changelog-gen: --stdin was highly useful; include from the start
- cert-check: clear error messages with field names pay off in usability
