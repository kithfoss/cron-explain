# cron-explain

Translate a cron expression into plain English.

```
$ cron-explain "0 9 * * 1-5"
Every weekday at 9:00 AM

$ cron-explain "*/15 * * * *"
Every 15 minutes

$ cron-explain "30 4 1,15 * *"
On the 1st and 15th of every month at 4:30 AM

$ cron-explain "0 9 * * 1-5" --next 3
Every weekday at 9:00 AM
Next runs:
  Mon 2026-06-09 09:00
  Tue 2026-06-10 09:00
  Wed 2026-06-11 09:00

$ cron-explain "@daily"
Every day at midnight

$ cron-explain "0 9-17 * * 1-5"
Every hour from 9:00 AM to 5:00 PM, on weekdays
```

## Usage

```
cron-explain EXPRESSION [--next N] [--json] [--quiet]
cron-explain --stdin [--next N] [--json]
```

### Options

| Flag | Description |
|------|-------------|
| `--next N` | Show the next N scheduled run times from now |
| `--stdin` | Read one expression per line from stdin |
| `--json` | Output as JSON |
| `--quiet` | Suppress description; only print next runs (requires `--next`) |

## Install

```bash
# Symlink to somewhere on your PATH
ln -s $(pwd)/cron_explain.py ~/.local/bin/cron-explain
chmod +x cron_explain.py
```

## Supported syntax

- `*` — any value
- `*/N` — every N steps (e.g. `*/15`)
- `N-M` — range (e.g. `1-5`)
- `N,M,...` — list (e.g. `1,15`)
- Named months: `JAN`–`DEC`
- Named days: `SUN`–`SAT`
- `@alias` — shorthand expressions (see below)

5-field format only: `minute hour day-of-month month day-of-week`

### @ aliases

| Alias | Equivalent | Description |
|-------|-----------|-------------|
| `@yearly` / `@annually` | `0 0 1 1 *` | Once a year, January 1st at midnight |
| `@monthly` | `0 0 1 * *` | First of every month at midnight |
| `@weekly` | `0 0 * * 0` | Every Sunday at midnight |
| `@daily` / `@midnight` | `0 0 * * *` | Every day at midnight |
| `@hourly` | `0 * * * *` | Every hour |

`@reboot` is not supported — it has no scheduled time.

## Limitations

- 5-field standard crontab only (no seconds field)
- Does not handle `L`, `W`, `#` (Quartz extensions)
- `--next` iterates up to 4 years forward before giving up

## License

MIT
