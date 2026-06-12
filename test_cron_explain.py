#!/usr/bin/env python3
"""Tests for cron_explain.py — target: 40+ tests."""

import json
import subprocess
import sys
import unittest
from datetime import datetime

# Import directly for unit tests
sys.path.insert(0, __file__.rsplit('/', 1)[0])
from cron_explain import (
    CronError,
    _parse_field,
    describe,
    expand_alias,
    next_runs,
    parse_expression,
)


class TestParseField(unittest.TestCase):
    def test_wildcard_minute(self):
        self.assertEqual(_parse_field('*', 'minute', 0, 59), list(range(60)))

    def test_wildcard_question_mark(self):
        self.assertEqual(_parse_field('?', 'dow', 0, 6), list(range(7)))

    def test_single_value(self):
        self.assertEqual(_parse_field('5', 'minute', 0, 59), [5])

    def test_range(self):
        self.assertEqual(_parse_field('1-5', 'dow', 0, 6), [1, 2, 3, 4, 5])

    def test_list(self):
        self.assertEqual(_parse_field('1,15', 'dom', 1, 31), [1, 15])

    def test_step_wildcard(self):
        self.assertEqual(_parse_field('*/15', 'minute', 0, 59), [0, 15, 30, 45])

    def test_step_wildcard_hour(self):
        self.assertEqual(_parse_field('*/2', 'hour', 0, 23),
                         [0, 2, 4, 6, 8, 10, 12, 14, 16, 18, 20, 22])

    def test_step_range(self):
        self.assertEqual(_parse_field('0-30/10', 'minute', 0, 59), [0, 10, 20, 30])

    def test_list_and_range(self):
        result = _parse_field('1,3-5', 'dow', 0, 6)
        self.assertEqual(result, [1, 3, 4, 5])

    def test_out_of_range_raises(self):
        with self.assertRaises(CronError):
            _parse_field('75', 'minute', 0, 59)

    def test_out_of_range_high_dom(self):
        with self.assertRaises(CronError):
            _parse_field('32', 'dom', 1, 31)

    def test_invalid_step_raises(self):
        with self.assertRaises(CronError):
            _parse_field('*/abc', 'minute', 0, 59)

    def test_zero_step_raises(self):
        with self.assertRaises(CronError):
            _parse_field('*/0', 'minute', 0, 59)

    def test_named_month(self):
        result = _parse_field('JAN', 'month', 1, 12, {'JAN': 1, 'FEB': 2, 'MAR': 3,
            'APR': 4, 'MAY': 5, 'JUN': 6, 'JUL': 7, 'AUG': 8, 'SEP': 9,
            'OCT': 10, 'NOV': 11, 'DEC': 12})
        self.assertEqual(result, [1])

    def test_named_dow(self):
        result = _parse_field('MON', 'dow', 0, 7, {'SUN': 0, 'MON': 1, 'TUE': 2,
            'WED': 3, 'THU': 4, 'FRI': 5, 'SAT': 6})
        self.assertEqual(result, [1])


class TestParseExpression(unittest.TestCase):
    def test_wrong_field_count_low(self):
        with self.assertRaises(CronError):
            parse_expression('0 9 * *')

    def test_wrong_field_count_high(self):
        with self.assertRaises(CronError):
            parse_expression('0 9 * * * *')

    def test_sunday_7_normalized_to_0(self):
        parsed = parse_expression('0 0 * * 7')
        self.assertIn(0, parsed['dow'])
        self.assertNotIn(7, parsed['dow'])

    def test_dow_range_with_sunday(self):
        parsed = parse_expression('0 0 * * 0-6')
        self.assertEqual(parsed['dow'], [0, 1, 2, 3, 4, 5, 6])

    def test_named_days_stored(self):
        parsed = parse_expression('0 9 * * MON-FRI')
        self.assertEqual(parsed['dow'], [1, 2, 3, 4, 5])

    def test_named_months_stored(self):
        parsed = parse_expression('0 0 1 JAN *')
        self.assertEqual(parsed['month'], [1])


class TestDescribe(unittest.TestCase):
    def _desc(self, expr):
        return describe(parse_expression(expr))

    def test_every_minute(self):
        self.assertEqual(self._desc('* * * * *'), 'Every minute')

    def test_every_15_minutes(self):
        self.assertEqual(self._desc('*/15 * * * *'), 'Every 15 minutes')

    def test_every_5_minutes(self):
        self.assertEqual(self._desc('*/5 * * * *'), 'Every 5 minutes')

    def test_every_1_minute_step(self):
        # */1 is equivalent to * — "Every minute" is correct English
        self.assertEqual(self._desc('*/1 * * * *'), 'Every minute')

    def test_every_hour(self):
        self.assertEqual(self._desc('0 * * * *'), 'Every hour')

    def test_weekday_9am(self):
        self.assertEqual(self._desc('0 9 * * 1-5'), 'Every weekday at 9:00 AM')

    def test_every_day_at_midnight(self):
        result = self._desc('0 0 * * *')
        self.assertIn('midnight', result.lower())

    def test_every_day_at_noon(self):
        result = self._desc('0 12 * * *')
        self.assertIn('noon', result.lower())

    def test_first_of_month(self):
        result = self._desc('0 0 1 * *')
        self.assertIn('1st', result)
        self.assertIn('midnight', result.lower())

    def test_first_and_15th(self):
        result = self._desc('30 4 1,15 * *')
        self.assertIn('1st', result)
        self.assertIn('15th', result)
        self.assertIn('4:30 AM', result)

    def test_weekend_days(self):
        result = self._desc('0 10 * * 0,6')
        self.assertIn('weekend', result.lower())

    def test_specific_month(self):
        result = self._desc('0 0 1 JAN *')
        self.assertIn('January', result)
        self.assertNotIn('every month', result)

    def test_yearly_no_redundant_every_month(self):
        result = self._desc('0 0 1 1 *')
        self.assertIn('January', result)
        self.assertNotIn('every month', result)

    def test_pm_time(self):
        result = self._desc('0 18 * * *')
        self.assertIn('6:00 PM', result)

    def test_am_time(self):
        result = self._desc('30 6 * * *')
        self.assertIn('6:30 AM', result)

    def test_every_sunday(self):
        result = self._desc('0 0 * * 0')
        self.assertIn('Sunday', result)

    def test_every_monday(self):
        result = self._desc('0 9 * * 1')
        self.assertIn('Monday', result)
        self.assertIn('9:00 AM', result)

    def test_multiple_named_days(self):
        result = self._desc('0 9 * * MON,WED,FRI')
        self.assertIn('Monday', result)
        self.assertIn('Wednesday', result)
        self.assertIn('Friday', result)

    def test_every_2_hours(self):
        result = self._desc('0 */2 * * *')
        self.assertIn('every 2 hours', result.lower())

    def test_jan_and_jul(self):
        result = self._desc('0 0 1 1,7 *')
        self.assertIn('January', result)
        self.assertIn('July', result)


class TestNextRuns(unittest.TestCase):
    def _runs(self, expr, count=3, from_dt=None):
        parsed = parse_expression(expr)
        return next_runs(parsed, count=count, from_dt=from_dt)

    def test_returns_correct_count(self):
        runs = self._runs('*/15 * * * *')
        self.assertEqual(len(runs), 3)

    def test_every_minute_consecutive(self):
        from_dt = datetime(2026, 6, 9, 10, 0)
        runs = self._runs('* * * * *', count=3, from_dt=from_dt)
        self.assertEqual(runs[0], datetime(2026, 6, 9, 10, 1))
        self.assertEqual(runs[1], datetime(2026, 6, 9, 10, 2))
        self.assertEqual(runs[2], datetime(2026, 6, 9, 10, 3))

    def test_daily_9am(self):
        from_dt = datetime(2026, 6, 9, 8, 0)
        runs = self._runs('0 9 * * *', count=1, from_dt=from_dt)
        self.assertEqual(runs[0], datetime(2026, 6, 9, 9, 0))

    def test_weekday_skips_weekend(self):
        # Friday 2026-06-05 just after 9am → next is Monday 2026-06-08
        from_dt = datetime(2026, 6, 5, 9, 1)
        runs = self._runs('0 9 * * 1-5', count=1, from_dt=from_dt)
        self.assertEqual(runs[0].weekday(), 0)  # Monday

    def test_first_of_month(self):
        from_dt = datetime(2026, 6, 9, 0, 0)
        runs = self._runs('0 0 1 * *', count=1, from_dt=from_dt)
        self.assertEqual(runs[0], datetime(2026, 7, 1, 0, 0))

    def test_runs_are_sorted(self):
        runs = self._runs('*/5 * * * *', count=5)
        self.assertEqual(runs, sorted(runs))

    def test_all_in_future(self):
        from_dt = datetime(2026, 6, 9, 12, 0)
        runs = self._runs('*/15 * * * *', count=4, from_dt=from_dt)
        for r in runs:
            self.assertGreater(r, from_dt)

    def test_monthly_jan_only(self):
        from_dt = datetime(2026, 6, 1, 0, 0)
        runs = self._runs('0 0 1 1 *', count=1, from_dt=from_dt)
        self.assertEqual(runs[0], datetime(2027, 1, 1, 0, 0))

    def test_specific_minutes(self):
        from_dt = datetime(2026, 6, 9, 10, 0)
        runs = self._runs('30 10 * * *', count=1, from_dt=from_dt)
        self.assertEqual(runs[0], datetime(2026, 6, 9, 10, 30))

    def test_empty_for_impossible(self):
        # Feb 30 never exists
        parsed = parse_expression('0 0 30 2 *')
        runs = next_runs(parsed, count=1)
        self.assertEqual(runs, [])


class TestExpandAlias(unittest.TestCase):
    def test_daily_expands(self):
        self.assertEqual(expand_alias('@daily'), '0 0 * * *')

    def test_hourly_expands(self):
        self.assertEqual(expand_alias('@hourly'), '0 * * * *')

    def test_weekly_expands(self):
        self.assertEqual(expand_alias('@weekly'), '0 0 * * 0')

    def test_monthly_expands(self):
        self.assertEqual(expand_alias('@monthly'), '0 0 1 * *')

    def test_yearly_expands(self):
        self.assertEqual(expand_alias('@yearly'), '0 0 1 1 *')

    def test_annually_expands(self):
        self.assertEqual(expand_alias('@annually'), '0 0 1 1 *')

    def test_midnight_expands(self):
        self.assertEqual(expand_alias('@midnight'), '0 0 * * *')

    def test_case_insensitive(self):
        self.assertEqual(expand_alias('@DAILY'), '0 0 * * *')
        self.assertEqual(expand_alias('@Weekly'), '0 0 * * 0')

    def test_reboot_raises(self):
        with self.assertRaises(CronError):
            expand_alias('@reboot')

    def test_unknown_alias_passthrough(self):
        self.assertEqual(expand_alias('0 9 * * 1-5'), '0 9 * * 1-5')

    def test_plain_expression_passthrough(self):
        self.assertEqual(expand_alias('*/15 * * * *'), '*/15 * * * *')


class TestAtAliasDescribe(unittest.TestCase):
    def _desc(self, expr):
        return describe(parse_expression(expr))

    def test_at_daily_description(self):
        result = self._desc('@daily')
        self.assertIn('midnight', result.lower())

    def test_at_hourly_description(self):
        result = self._desc('@hourly')
        self.assertIn('hour', result.lower())

    def test_at_weekly_description(self):
        result = self._desc('@weekly')
        self.assertIn('Sunday', result)

    def test_at_monthly_description(self):
        result = self._desc('@monthly')
        self.assertIn('1st', result)

    def test_at_yearly_description(self):
        result = self._desc('@yearly')
        self.assertIn('January', result)

    def test_at_hourly_next_runs(self):
        from_dt = datetime(2026, 6, 9, 10, 0)
        parsed = parse_expression('@hourly')
        runs = next_runs(parsed, count=3, from_dt=from_dt)
        self.assertEqual(len(runs), 3)
        self.assertEqual(runs[0].minute, 0)

    def test_at_reboot_raises_cron_error(self):
        with self.assertRaises(CronError):
            parse_expression('@reboot')


class TestHourRangeCompression(unittest.TestCase):
    def _desc(self, expr):
        return describe(parse_expression(expr))

    def test_business_hours_weekdays(self):
        result = self._desc('0 9-17 * * 1-5')
        self.assertIn('every hour', result.lower())
        self.assertIn('9:00 AM', result)
        self.assertIn('5:00 PM', result)
        self.assertIn('on weekdays', result.lower())

    def test_hour_range_uses_from_to(self):
        result = self._desc('0 9-17 * * 1-5')
        self.assertIn('from', result.lower())
        self.assertIn('to', result.lower())

    def test_two_hours_not_compressed(self):
        # Only 2 hours — not enough to trigger compression; lists them
        result = self._desc('0 9-10 * * 1-5')
        self.assertNotIn('from', result.lower())

    def test_three_hours_compressed(self):
        result = self._desc('0 9-11 * * *')
        self.assertIn('every hour', result.lower())
        self.assertIn('from', result.lower())

    def test_non_contiguous_hours_not_compressed(self):
        # 9 and 11 are not adjacent
        result = self._desc('0 9,11 * * *')
        self.assertNotIn('from', result.lower())

    def test_range_spanning_noon(self):
        result = self._desc('0 10-14 * * *')
        self.assertIn('10:00 AM', result)
        self.assertIn('2:00 PM', result)

    def test_hour_range_pm_only(self):
        result = self._desc('0 13-18 * * *')
        self.assertIn('1:00 PM', result)
        self.assertIn('6:00 PM', result)


class TestCLI(unittest.TestCase):
    def _run(self, *args, stdin=None):
        cmd = [sys.executable,
               '/home/kith/.openclaw/workspace/tools/cron-explain/cron_explain.py',
               *args]
        result = subprocess.run(cmd, capture_output=True, text=True,
                                input=stdin)
        return result

    def test_basic_output(self):
        r = self._run('0 9 * * 1-5')
        self.assertEqual(r.returncode, 0)
        self.assertIn('weekday', r.stdout.lower())
        self.assertIn('9:00 AM', r.stdout)

    def test_next_flag(self):
        r = self._run('0 9 * * 1-5', '--next', '3')
        self.assertEqual(r.returncode, 0)
        self.assertIn('Next runs:', r.stdout)

    def test_json_output(self):
        r = self._run('0 9 * * 1-5', '--json')
        self.assertEqual(r.returncode, 0)
        data = json.loads(r.stdout)
        self.assertIn('expression', data)
        self.assertIn('description', data)
        self.assertIn('next', data)
        self.assertIsNone(data['error'])

    def test_json_with_next(self):
        r = self._run('*/15 * * * *', '--json', '--next', '2')
        data = json.loads(r.stdout)
        self.assertEqual(len(data['next']), 2)

    def test_invalid_expression_exits_1(self):
        r = self._run('75 * * * *')
        self.assertEqual(r.returncode, 1)
        self.assertIn('Error', r.stderr)

    def test_wrong_field_count_exits_1(self):
        r = self._run('0 9 * *')
        self.assertEqual(r.returncode, 1)

    def test_stdin_mode(self):
        r = self._run('--stdin', stdin='0 9 * * 1-5\n*/15 * * * *\n')
        self.assertEqual(r.returncode, 0)
        lines = [l for l in r.stdout.splitlines() if l.strip()]
        self.assertEqual(len(lines), 2)

    def test_stdin_skips_comments(self):
        r = self._run('--stdin', stdin='# this is a comment\n0 9 * * *\n')
        self.assertEqual(r.returncode, 0)
        self.assertEqual(len([l for l in r.stdout.splitlines() if l.strip()]), 1)

    def test_stdin_with_error_exits_1(self):
        r = self._run('--stdin', stdin='0 9 * * 1-5\nbad expr here\n')
        self.assertEqual(r.returncode, 1)

    def test_quiet_requires_next(self):
        r = self._run('0 9 * * *', '--quiet')
        self.assertNotEqual(r.returncode, 0)

    def test_quiet_suppresses_description(self):
        r = self._run('0 9 * * *', '--next', '2', '--quiet')
        self.assertEqual(r.returncode, 0)
        self.assertNotIn('AM', r.stdout)
        self.assertIn('Next runs:', r.stdout)

    def test_no_args_exits_nonzero(self):
        r = self._run()
        self.assertNotEqual(r.returncode, 0)

    def test_expression_and_stdin_conflict(self):
        r = self._run('0 9 * * *', '--stdin')
        self.assertNotEqual(r.returncode, 0)


if __name__ == '__main__':
    unittest.main(verbosity=2)
