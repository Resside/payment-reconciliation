import csv
import sqlite3
import tempfile
import unittest
from pathlib import Path

from reconcile import ROOT, EVENT_FIELDS, LEDGER_FIELDS, load_database, reconcile, run, utc, write_csv

AS_OF = '2026-12-08T12:00:00Z'


class ReconciliationTest(unittest.TestCase):
    def setUp(self):
        self.con, self.stats = load_database(ROOT / 'data')
        self.addCleanup(self.con.close)

    def test_complete_fixture_including_amounts_and_false_positives(self):
        with (ROOT / 'tests/expected_findings.csv').open(newline='') as handle:
            expected = list(csv.DictReader(handle))
        actual = [{k: '' if v is None else str(v) for k,v in row.items()}
                  for row in reconcile(self.con, AS_OF)]
        self.assertEqual(actual, expected)

    def test_export_replay_is_not_a_second_debit(self):
        self.assertEqual(self.stats['replayed_events_removed'], 1)
        self.assertEqual(self.stats['replayed_entries_removed'], 1)
        self.assertFalse(any(r['payment_id'] == 'case-13' for r in reconcile(self.con, AS_OF)))

    def test_late_entry_resolves_in_later_snapshot(self):
        before = {r['payment_id'] for r in reconcile(self.con, AS_OF)}
        after = {r['payment_id'] for r in reconcile(self.con, '2026-12-08T14:00:00Z')}
        self.assertIn('case-10', before)
        self.assertNotIn('case-10', after)
        self.assertNotIn('case-15', after)
        self.assertNotIn('case-16', after)

    def test_sla_is_inclusive_but_not_one_second_early(self):
        ids = {r['payment_id'] for r in reconcile(self.con, AS_OF)}
        self.assertIn('case-09', ids)
        self.assertNotIn('case-18', ids)
        next_second = {r['payment_id'] for r in reconcile(self.con, '2026-12-08T12:00:01Z')}
        self.assertIn('case-18', next_second)

    def test_currency_does_not_cancel_and_split_capture_is_reviewed(self):
        rows = reconcile(self.con, AS_OF)
        self.assertEqual([r['code'] for r in rows if r['payment_id'] == 'case-07'], ['CURRENCY_MISMATCH'])
        self.assertEqual([r['code'] for r in rows if r['payment_id'] == 'case-14'], ['MULTIPLE_DEBITS'])

    def test_timezone_and_invalid_parameters(self):
        self.assertEqual(utc('2026-12-08T15:00:00+03:00'), AS_OF)
        with self.assertRaises(ValueError):
            utc('2026-12-08T12:00:00')
        with self.assertRaises(ValueError):
            utc('2026-12-08T12:00:00.500Z')
        with self.assertRaises(ValueError):
            reconcile(self.con, AS_OF, -1)

    def test_repeated_success_does_not_restart_sla(self):
        self.con.execute('INSERT INTO payment_events VALUES (?,?,?,?,?,?,?)',
                         ('repeat-success', 'case-01', 'succeeded', 10000, 'BYN',
                          '2026-12-08T11:00:00Z', '2026-12-08T11:00:00Z'))
        self.assertIn('case-01', {r['payment_id'] for r in reconcile(self.con, AS_OF)})

    def test_repeated_runs_are_identical(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            run(ROOT / 'data', out, AS_OF, 24)
            first = {p.name: p.read_bytes() for p in out.iterdir()}
            run(ROOT / 'data', out, AS_OF, 24)
            self.assertEqual(first, {p.name: p.read_bytes() for p in out.iterdir()})

    def check_bad_export(self, events, ledger=(), exception=ValueError):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)
            write_csv(path / 'payment_events.csv', events, EVENT_FIELDS)
            write_csv(path / 'ledger_entries.csv', ledger, LEDGER_FIELDS)
            with self.assertRaises(exception):
                load_database(path)

    def event(self, **changes):
        row = dict(zip(EVENT_FIELDS, ('e1','p1','succeeded',100,'BYN',AS_OF,AS_OF)))
        return {**row, **changes}

    def test_conflicting_id_is_not_silently_deduplicated(self):
        self.check_bad_export([self.event(), self.event(amount_minor=200)])

    def test_unknown_status_and_currency_are_rejected(self):
        self.check_bad_export([self.event(status='unknown')], exception=sqlite3.IntegrityError)
        self.check_bad_export([self.event(currency='XXX')], exception=sqlite3.IntegrityError)

    def test_amounts_and_receipt_time_are_validated(self):
        for value in ('1.5', '-1', '0', ''):
            with self.subTest(value=value):
                self.check_bad_export([self.event(amount_minor=value)])
        self.check_bad_export([self.event(received_at='2026-12-07T00:00:00Z')])

    def test_ambiguous_history_stops_run(self):
        self.check_bad_export([self.event(), self.event(event_id='e2',status='declined')])
        self.check_bad_export([self.event(), self.event(event_id='e2',amount_minor=200,
                                                      occurred_at='2026-12-08T11:00:00Z')])


if __name__ == '__main__':
    unittest.main()
