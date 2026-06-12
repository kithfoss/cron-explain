#!/usr/bin/env python3
"""cron-explain — translate a cron expression into plain English."""

import argparse
import json
import sys
from datetime import datetime, timedelta

# Named-value maps
MONTH_NAMES = {
    'JAN': 1, 'FEB': 2, 'MAR': 3, 'APR': 4, 'MAY': 5, 'JUN': 6,
    'JUL': 7, 'AUG': 8, 'SEP': 9, 'OCT': 10, 'NOV': 11, 'DEC': 12,
}
DOW_NAMES = {
    'SUN': 0, 'MON': 1, 'TUE': 2, 'WED': 3, 'THU': 4, 'FRI': 5, 'SAT': 6,
}
DOW_DISPLAY = ['Sunday', 'Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday']
MONTH_DISPLAY = [
    '', 'January', 'February', 'March', 'April', 'May', 'June',
    'July', 'August', 'September', 'October', 'November', 'December',
]

FIELD_RANGES = {
    'minute':  (0, 59),
    'hour':    (0, 23),
    'dom':     (1, 31),
    'month':   (1, 12),
    'dow':     (0, 6),
}
FIELD_NAMES = ['minute', 'hour', 'dom', 'month', 'dow']

# @alias → equivalent 5-field expression
AT_ALIASES = {
    '@yearly':   '0 0 1 1 *',
    '@annually': '0 0 1 1 *',
    '@monthly':  '0 0 1 * *',
    '@weekly':   '0 0 * * 0',
    '@daily':    '0 0 * * *',
    '@midnight': '0 0 * * *',
    '@hourly':   '0 * * * *',
}


class CronError(ValueError):
    pass


def expand_alias(expr):
    """Expand @alias to a standard 5-field expression, or return expr unchanged."""
    stripped = expr.strip().lower()
    if stripped == '@reboot':
        raise CronError("@reboot runs at system startup, not on a schedule — no time expression")
    if stripped in AT_ALIASES:
        return AT_ALIASES[stripped]
    return expr


def _fmt_time(h, m):
    """Format (h, m) as a human-readable time string."""
    if h == 0 and m == 0:
        return "midnight"
    if h == 12 and m == 0:
        return "noon"
    period = "AM" if h < 12 else "PM"
    h12 = h % 12 or 12
    return f"{h12}:{m:02d} {period}"


def _is_contiguous(lst):
    """Return True if lst is a contiguous integer sequence with no gaps."""
    return len(lst) >= 2 and all(lst[i] + 1 == lst[i + 1] for i in range(len(lst) - 1))


def _normalize_name(value, names_map, field):
    """Substitute named values (e.g. MON→1) in a field string."""
    result = value.upper()
    for name, num in names_map.items():
        result = result.replace(name, str(num))
    return result


def _parse_field(raw, field, lo, hi, names_map=None):
    """Return a sorted list of integers matching this field token."""
    if names_map:
        raw = _normalize_name(raw, names_map, field)

    if raw in ('*', '?'):
        return list(range(lo, hi + 1))

    values = set()
    for part in raw.split(','):
        if '/' in part:
            base, step_str = part.split('/', 1)
            try:
                step = int(step_str)
            except ValueError:
                raise CronError(f"field '{field}': invalid step '{step_str}'")
            if step < 1:
                raise CronError(f"field '{field}': step must be >= 1, got {step}")
            if base in ('*', '?'):
                start, end = lo, hi
            elif '-' in base:
                a, b = base.split('-', 1)
                start, end = int(a), int(b)
            else:
                start = int(base)
                end = hi
            values.update(range(start, end + 1, step))
        elif '-' in part:
            a, b = part.split('-', 1)
            try:
                start, end = int(a), int(b)
            except ValueError:
                raise CronError(f"field '{field}': invalid range '{part}'")
            values.update(range(start, end + 1))
        else:
            try:
                values.add(int(part))
            except ValueError:
                raise CronError(f"field '{field}': unrecognized value '{part}'")

    # Validate range
    for v in values:
        if not (lo <= v <= hi):
            raise CronError(
                f"field '{field}' value {v} is out of range ({lo}–{hi})"
            )

    return sorted(values)


def parse_expression(expr):
    """Parse a 5-field cron expression. Returns dict of field→[values]."""
    expr = expand_alias(expr)
    fields = expr.strip().split()
    if len(fields) != 5:
        raise CronError(
            f"expression has {len(fields)} field(s); expected 5 "
            f"(minute hour day-of-month month day-of-week)"
        )
    raw_min, raw_hour, raw_dom, raw_month, raw_dow = fields

    parsed = {}
    parsed['minute'] = _parse_field(raw_min,   'minute', 0,  59)
    parsed['hour']   = _parse_field(raw_hour,  'hour',   0,  23)
    parsed['dom']    = _parse_field(raw_dom,   'dom',    1,  31)
    parsed['month']  = _parse_field(raw_month, 'month',  1,  12, MONTH_NAMES)
    # Normalize 7→0 (both mean Sunday)
    dow_vals = _parse_field(raw_dow, 'dow', 0, 7, DOW_NAMES)
    parsed['dow'] = sorted({0 if v == 7 else v for v in dow_vals})

    # Store originals for describe()
    parsed['_raw'] = {
        'minute': raw_min, 'hour': raw_hour, 'dom': raw_dom,
        'month': raw_month, 'dow': raw_dow,
    }
    return parsed


# ── Description ──────────────────────────────────────────────────────────────

def _is_wildcard(raw):
    return raw in ('*', '?')


def _describe_time(raw_min, raw_hour, minutes, hours):
    """Return a human time phrase like 'at 9:00 AM' or 'every 15 minutes'."""
    # Step on minute: every N minutes
    if '/' in raw_min and raw_min.startswith('*/'):
        step = int(raw_min.split('/')[1])
        if _is_wildcard(raw_hour):
            return f"every {step} minute{'s' if step != 1 else ''}"

    # Step on hour: every N hours
    if '/' in raw_hour and raw_hour.startswith('*/'):
        step = int(raw_hour.split('/')[1])
        return f"every {step} hour{'s' if step != 1 else ''}{' at :' + f'{minutes[0]:02d}' if len(minutes) == 1 and minutes[0] != 0 else ''}"

    # Wildcard hour: every hour at :MM
    if _is_wildcard(raw_hour):
        if minutes == list(range(60)):
            return "every minute"
        if len(minutes) == 1 and minutes[0] == 0:
            return "every hour"
        if len(minutes) == 1:
            return f"every hour at :{minutes[0]:02d}"
        return f"every hour at :{' and :'.join(f'{m:02d}' for m in minutes)}"

    # Contiguous hour range (3+ hours, single minute): "every hour from X to Y"
    if len(hours) >= 3 and _is_contiguous(hours) and len(minutes) == 1:
        return f"every hour from {_fmt_time(hours[0], minutes[0])} to {_fmt_time(hours[-1], minutes[0])}"

    # Specific time(s)
    if len(hours) == 1 and len(minutes) == 1:
        return f"at {_fmt_time(hours[0], minutes[0])}"

    if len(minutes) == 1:
        times = ', '.join(_fmt_time(h, minutes[0]) for h in hours)
        return f"at {times}"

    return f"at {', '.join(_fmt_time(h, m) for h in hours for m in minutes)}"


def _describe_dow(raw_dow, dow):
    if _is_wildcard(raw_dow):
        return "every day"
    if dow == [0, 1, 2, 3, 4, 5, 6]:
        return "every day"
    if dow == [1, 2, 3, 4, 5]:
        return "every weekday"
    if dow == [0, 6]:
        return "every weekend day"
    if len(dow) == 1:
        return f"every {DOW_DISPLAY[dow[0]]}"
    day_names = [DOW_DISPLAY[d] for d in dow]
    return "every " + ", ".join(day_names[:-1]) + f" and {day_names[-1]}"


def _ordinal(n):
    if 11 <= n <= 13:
        return f"{n}th"
    return f"{n}{['th', 'st', 'nd', 'rd', 'th'][min(n % 10, 4)]}"


def _describe_dom(raw_dom, dom):
    if _is_wildcard(raw_dom):
        return None  # absorbed into day phrase
    if len(dom) == 1:
        return f"on the {_ordinal(dom[0])}"
    parts = [_ordinal(d) for d in dom]
    return "on the " + ", ".join(parts[:-1]) + f" and {parts[-1]}"


def _describe_month(raw_month, month):
    if _is_wildcard(raw_month):
        return None
    if month == list(range(1, 13)):
        return None
    if len(month) == 1:
        return f"in {MONTH_DISPLAY[month[0]]}"
    names = [MONTH_DISPLAY[m] for m in month]
    return "in " + ", ".join(names[:-1]) + f" and {names[-1]}"


def _cap(s):
    """Capitalize first letter only, preserving the rest (avoids downcasing 'Sunday' → 'sunday')."""
    return s[0].upper() + s[1:] if s else s


def describe(parsed):
    """Return a plain-English description of the parsed cron expression."""
    raw = parsed['_raw']
    minutes = parsed['minute']
    hours = parsed['hour']
    dom = parsed['dom']
    month = parsed['month']
    dow = parsed['dow']

    time_phrase = _describe_time(raw['minute'], raw['hour'], minutes, hours)
    dow_phrase = _describe_dow(raw['dow'], dow)
    dom_phrase = _describe_dom(raw['dom'], dom)
    month_phrase = _describe_month(raw['month'], month)

    # All wildcards
    if (minutes == list(range(60)) and hours == list(range(24)) and
            _is_wildcard(raw['dom']) and _is_wildcard(raw['month']) and
            _is_wildcard(raw['dow'])):
        return "Every minute"

    # Build sentence
    parts = []

    # "Every 15 minutes" / "Every hour" / "Every 2 hours" → self-contained time phrase
    # Only prepend day context when there are actual day constraints.
    if time_phrase.startswith("every "):
        parts.append(_cap(time_phrase))
        # Add day constraint only when it's not "every day"
        if not _is_wildcard(raw['dow']) and dow_phrase != "every day":
            if dow_phrase == "every weekday":
                parts.append(", on weekdays")
            elif dow_phrase == "every weekend day":
                parts.append(", on weekend days")
            else:
                parts.append(", " + dow_phrase.replace("every ", "on "))
        if dom_phrase:
            parts.append(", " + dom_phrase)
        if month_phrase:
            parts.append(" " + month_phrase)
        return "".join(parts)

    # DOM present and DOW is wildcard → "On the Nth of every month at H:MM"
    if dom_phrase and _is_wildcard(raw['dow']):
        if month_phrase:
            return f"{_cap(dom_phrase)} {month_phrase} {time_phrase}"
        return f"{_cap(dom_phrase)} of every month {time_phrase}"

    # Normal: "Every weekday at 9:00 AM in January"
    sentence = f"{_cap(dow_phrase)} {time_phrase}"
    if dom_phrase:
        sentence += f" {dom_phrase}"
    if month_phrase:
        sentence += f" {month_phrase}"
    return sentence


# ── Next-run calculation ──────────────────────────────────────────────────────

def next_runs(parsed, count=5, from_dt=None):
    """Return list of next `count` datetime objects matching the expression."""
    if from_dt is None:
        from_dt = datetime.now().replace(second=0, microsecond=0)

    minutes = set(parsed['minute'])
    hours = set(parsed['hour'])
    dom = set(parsed['dom'])
    months = set(parsed['month'])
    dow = set(parsed['dow'])

    results = []
    dt = from_dt + timedelta(minutes=1)
    limit = from_dt + timedelta(days=365 * 4)

    while dt <= limit and len(results) < count:
        if dt.month not in months:
            # Skip to start of next valid month
            dt = dt.replace(day=1, hour=0, minute=0) + timedelta(days=32)
            dt = dt.replace(day=1)
            continue
        # Python weekday(): Monday=0…Sunday=6. Our map: Sunday=0, Monday=1…Saturday=6.
        py_dow = dt.weekday()  # Mon=0…Sun=6
        our_dow = (py_dow + 1) % 7  # Sun=0, Mon=1…Sat=6
        if dt.day not in dom or our_dow not in dow:
            dt = dt.replace(hour=0, minute=0) + timedelta(days=1)
            continue
        if dt.hour not in hours:
            dt = dt.replace(minute=0) + timedelta(hours=1)
            continue
        if dt.minute not in minutes:
            dt += timedelta(minutes=1)
            continue
        results.append(dt)
        dt += timedelta(minutes=1)

    return results


# ── CLI ───────────────────────────────────────────────────────────────────────

def format_next(runs):
    """Format next-run list for display. Accepts datetime objects."""
    lines = ["Next runs:"]
    for dt in runs:
        lines.append(f"  {dt.strftime('%a %Y-%m-%d %H:%M')}")
    return "\n".join(lines)


def process_one(expr, args):
    """Process a single expression. Returns (description, next_list) or raises CronError."""
    parsed = parse_expression(expr)
    desc = describe(parsed)
    runs = next_runs(parsed, count=args.next) if args.next else []
    return desc, runs


def main():
    parser = argparse.ArgumentParser(
        prog='cron-explain',
        description='Translate a cron expression into plain English.',
    )
    parser.add_argument('expression', nargs='?', help='5-field cron expression')
    parser.add_argument('--next', metavar='N', type=int, default=0,
                        help='show the next N scheduled run times')
    parser.add_argument('--stdin', action='store_true',
                        help='read expressions from stdin (one per line)')
    parser.add_argument('--json', action='store_true',
                        help='output as JSON')
    parser.add_argument('--quiet', action='store_true',
                        help='suppress description (requires --next)')
    args = parser.parse_args()

    if args.stdin and args.expression:
        parser.error('provide either EXPRESSION or --stdin, not both')
    if not args.stdin and not args.expression:
        parser.error('provide an expression or use --stdin')
    if args.quiet and not args.next:
        parser.error('--quiet requires --next')

    expressions = []
    if args.stdin:
        for line in sys.stdin:
            line = line.strip()
            if line and not line.startswith('#'):
                expressions.append(line)
    else:
        expressions = [args.expression]

    results_data = []
    results_runs = []  # parallel list of datetime objects
    exit_code = 0

    for expr in expressions:
        try:
            parsed = parse_expression(expr)
            desc = describe(parsed)
            runs = next_runs(parsed, count=args.next) if args.next else []
            results_data.append({'expression': expr, 'description': desc,
                                  'next': [r.strftime('%a %Y-%m-%d %H:%M') for r in runs],
                                  'error': None})
            results_runs.append(runs)
        except CronError as e:
            results_data.append({'expression': expr, 'description': None,
                                  'next': [], 'error': str(e)})
            results_runs.append([])
            exit_code = 1

    if args.json:
        out = results_data if len(results_data) > 1 else results_data[0]
        print(json.dumps(out, indent=2))
    else:
        for r, runs in zip(results_data, results_runs):
            if r['error']:
                print(f"Error: {r['error']}", file=sys.stderr)
            else:
                if not args.quiet:
                    print(r['description'])
                if runs:
                    print(format_next(runs))

    sys.exit(exit_code)


if __name__ == '__main__':
    main()
