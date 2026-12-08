"""Load two exports, preserve an as-of snapshot, and write a review queue."""
import argparse
import csv
import hashlib
import json
import platform
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
EVENT_FIELDS = ('event_id', 'payment_id', 'status', 'amount_minor', 'currency', 'occurred_at', 'received_at')
LEDGER_FIELDS = ('entry_id', 'payment_id', 'amount_minor', 'currency', 'posted_at', 'received_at')


def utc(value):
    parsed = datetime.fromisoformat(value.replace('Z', '+00:00'))
    if parsed.tzinfo is None:
        raise ValueError('Timestamp must have a timezone: ' + value)
    if parsed.microsecond:
        raise ValueError('Export contract requires whole-second timestamps: ' + value)
    return parsed.astimezone(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')


def read_export(path, fields):
    rows, seen, duplicates = [], {}, 0
    with path.open(encoding='utf-8-sig', newline='') as handle:
        reader = csv.DictReader(handle)
        if reader.fieldnames != list(fields):
            raise ValueError(f'{path.name}: unexpected CSV columns')
        for line, raw in enumerate(reader, 2):
            if None in raw or any(v is None or not v.strip() for v in raw.values()):
                raise ValueError(f'{path.name}:{line}: missing or extra fields')
            row = dict(raw)
            if not row['amount_minor'].isdigit() or int(row['amount_minor']) <= 0:
                raise ValueError(f'{path.name}:{line}: positive integer amount required')
            row['amount_minor'] = int(row['amount_minor'])
            for key in fields:
                if key.endswith('_at'):
                    row[key] = utc(row[key])
            effective = row.get('occurred_at', row.get('posted_at'))
            if row['received_at'] < effective:
                raise ValueError(f'{path.name}:{line}: receipt precedes source time')
            identity = row[fields[0]]
            if identity in seen:
                if row != seen[identity]:
                    raise ValueError(f'{path.name}:{line}: conflicting ID {identity}')
                duplicates += 1
                continue
            seen[identity] = row
            rows.append(tuple(row[f] for f in fields))
    return rows, duplicates


def load_database(data_dir):
    events, event_duplicates = read_export(data_dir / 'payment_events.csv', EVENT_FIELDS)
    ledger, ledger_duplicates = read_export(data_dir / 'ledger_entries.csv', LEDGER_FIELDS)
    con = sqlite3.connect(':memory:')
    con.row_factory = sqlite3.Row
    try:
        con.executescript((ROOT / 'sql/schema.sql').read_text(encoding='utf-8'))
        with con:
            con.executemany('INSERT INTO payment_events VALUES (?,?,?,?,?,?,?)', events)
            con.executemany('INSERT INTO ledger_entries VALUES (?,?,?,?,?,?)', ledger)
        # A tie is not resolved by guessing which status is correct.
        conflicts = con.execute('''SELECT payment_id FROM payment_events
            GROUP BY payment_id, occurred_at HAVING COUNT(DISTINCT status) > 1''').fetchall()
        changed_terms = con.execute('''SELECT payment_id FROM payment_events GROUP BY payment_id
            HAVING COUNT(DISTINCT amount_minor) > 1 OR COUNT(DISTINCT currency) > 1''').fetchall()
        if conflicts or changed_terms:
            raise ValueError('Ambiguous event history: conflicting status or changed payment terms')
        return con, {'events_loaded': len(events), 'ledger_loaded': len(ledger),
                     'replayed_events_removed': event_duplicates, 'replayed_entries_removed': ledger_duplicates}
    except Exception:
        con.close()
        raise


def reconcile(con, as_of, grace_hours=24):
    if grace_hours < 0:
        raise ValueError('grace_hours must be non-negative')
    return [dict(row) for row in con.execute(
        (ROOT / 'sql/reconcile.sql').read_text(encoding='utf-8'),
        {'as_of': utc(as_of), 'grace_hours': grace_hours})]


def write_csv(path, rows, fields):
    with path.open('w', encoding='utf-8', newline='') as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, lineterminator='\n')
        writer.writeheader()
        writer.writerows(rows)


def run(data_dir, output_dir, as_of, grace_hours):
    # Validate and calculate before replacing any outputs.
    con, stats = load_database(data_dir)
    try:
        findings = reconcile(con, as_of, grace_hours)
        visible = con.execute('''SELECT COUNT(DISTINCT payment_id) FROM payment_events
            WHERE occurred_at <= ? AND received_at <= ?''', (utc(as_of), utc(as_of))).fetchone()[0]
    finally:
        con.close()
    counts = {}
    for row in findings:
        counts[row['code']] = counts.get(row['code'], 0) + 1
    summary = {'as_of': utc(as_of), 'grace_hours': grace_hours, **stats,
               'visible_payments': visible, 'finding_rows': len(findings),
               'affected_references': len({r['payment_id'] for r in findings}), 'by_code': counts,
               'runtime': {'python': platform.python_version(), 'sqlite': sqlite3.sqlite_version},
               'sources_sha256': {p.name: hashlib.sha256(p.read_bytes()).hexdigest()
                                  for p in sorted(data_dir.glob('*.csv'))}}
    output_dir.mkdir(parents=True, exist_ok=True)
    write_csv(output_dir / 'findings.csv', findings,
              ['payment_id', 'code', 'currency', 'expected_minor', 'actual_minor'])
    (output_dir / 'summary.json').write_text(json.dumps(summary, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    from report import render
    (output_dir / 'report.html').write_text(render(summary, findings), encoding='utf-8')
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--data', type=Path, default=ROOT / 'data')
    parser.add_argument('--output', type=Path, default=ROOT / 'reports')
    parser.add_argument('--as-of', default='2026-12-08T12:00:00Z')
    parser.add_argument('--grace-hours', type=int, default=24)
    args = parser.parse_args()
    try:
        summary = run(args.data, args.output, args.as_of, args.grace_hours)
    except (ValueError, sqlite3.Error, OSError) as exc:
        parser.exit(1, f'Input or run error: {exc}\n')
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
