"""Deterministic fixtures: 2,000 ordinary payments and named edge cases."""
from datetime import datetime, timedelta, timezone
from pathlib import Path
from reconcile import EVENT_FIELDS, LEDGER_FIELDS, write_csv

ROOT = Path(__file__).resolve().parent


def build():
    events, ledger = [], []
    def event(pid, status='succeeded', amount=10000, currency='BYN',
              occurred='2026-12-07T10:00:00Z', received=None, eid=None):
        events.append(dict(zip(EVENT_FIELDS, (eid or pid + '-e1', pid, status, amount,
                                              currency, occurred, received or occurred))))
    def entry(pid, amount=10000, currency='BYN', posted='2026-12-07T10:05:00Z',
              received=None, eid=None):
        ledger.append(dict(zip(LEDGER_FIELDS, (eid or pid + '-l1', pid, amount, currency,
                                               posted, received or posted))))
    for i in range(2000):
        pid, amount, currency = f'pay-{i:05}', 100 + (i * 7919) % 99000, ('BYN','EUR','USD')[i % 3]
        moment = datetime(2026,12,1,tzinfo=timezone.utc) + timedelta(minutes=i * 3)
        ts = moment.strftime('%Y-%m-%dT%H:%M:%SZ')
        status = 'declined' if i % 10 == 0 else 'succeeded'
        event(pid, status, amount, currency, ts)
        if status == 'succeeded':
            entry(pid, amount, currency, ts)
    event('case-01')                              # overdue, no entry
    event('case-02'); entry('case-02', 9900)      # short by 100 minor
    event('case-03'); entry('case-03')
    entry('case-03', eid='case-03-l2')            # duplicate business debit
    event('case-04', 'declined'); entry('case-04')
    event('case-05', 'pending'); entry('case-05')
    entry('case-06')                             # absent source payment
    event('case-07'); entry('case-07', currency='USD')
    event('case-08', occurred='2026-12-08T11:00:00Z')  # still within grace
    event('case-09', occurred='2026-12-07T12:00:00Z')  # exact boundary
    event('case-10')
    entry('case-10', received='2026-12-08T13:00:00Z')  # not known at cutoff
    event('case-11', 'declined')                  # normal decline
    event('case-12', 'pending', occurred='2026-12-06T10:00:00Z')
    event('case-12', occurred='2026-12-07T10:00:00Z', eid='case-12-e2')
    entry('case-12')                             # latest state succeeds
    event('case-13'); entry('case-13')
    events.append(dict(events[-1])); ledger.append(dict(ledger[-1]))  # export replay
    event('case-14')
    entry('case-14',6000); entry('case-14',4000,eid='case-14-l2')  # same total, two captures
    event('case-15', 'pending')
    event('case-15', occurred='2026-12-08T13:00:00Z', eid='case-15-e2')
    entry('case-15')                             # future success cannot explain debit yet
    event('case-16'); entry('case-16', posted='2026-12-08T13:00:00Z')
    event('case-17'); entry('case-17'); entry('case-17',currency='EUR',eid='case-17-l2')
    event('case-18', occurred='2026-12-07T12:00:01Z') # one second before SLA
    path = ROOT / 'data'
    path.mkdir(exist_ok=True)
    write_csv(path / 'payment_events.csv', events, EVENT_FIELDS)
    write_csv(path / 'ledger_entries.csv', ledger, LEDGER_FIELDS)
    print(f'Wrote {len(events)} event rows and {len(ledger)} ledger rows')


if __name__ == '__main__':
    build()
