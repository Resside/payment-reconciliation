-- Snapshot, not a claim about the eventual final outcome.
-- UTC timestamps are normalized before import. Parameters: :as_of, :grace_hours.
WITH ranked_events AS (
    SELECT *, MIN(CASE WHEN status = 'succeeded' THEN occurred_at END)
        OVER (PARTITION BY payment_id) AS succeeded_at,
    ROW_NUMBER() OVER (
        PARTITION BY payment_id ORDER BY occurred_at DESC, event_id DESC
    ) AS rn
    FROM payment_events
    WHERE occurred_at <= :as_of AND received_at <= :as_of
), payments AS (
    SELECT * FROM ranked_events WHERE rn = 1
), visible_ledger AS (
    SELECT * FROM ledger_entries
    WHERE posted_at <= :as_of AND received_at <= :as_of
), ledger_totals AS (
    SELECT payment_id, currency, COUNT(*) AS entry_count,
           SUM(amount_minor) AS total_minor
    FROM visible_ledger GROUP BY payment_id, currency
), findings AS (
    SELECT p.payment_id, 'MISSING_DEBIT' AS code, p.currency,
           p.amount_minor AS expected_minor, 0 AS actual_minor
    FROM payments p
    WHERE p.status = 'succeeded'
      AND julianday(:as_of) >= julianday(p.succeeded_at) + :grace_hours / 24.0
      AND NOT EXISTS (SELECT 1 FROM visible_ledger l WHERE l.payment_id = p.payment_id)
    UNION ALL
    SELECT p.payment_id, 'AMOUNT_MISMATCH', p.currency, p.amount_minor, l.total_minor
    FROM payments p JOIN ledger_totals l
      ON p.payment_id = l.payment_id AND p.currency = l.currency
    WHERE p.status = 'succeeded' AND p.amount_minor <> l.total_minor
    UNION ALL
    SELECT p.payment_id, 'CURRENCY_MISMATCH', l.currency, NULL, l.total_minor
    FROM payments p JOIN ledger_totals l ON p.payment_id = l.payment_id
    WHERE p.currency <> l.currency
    UNION ALL
    SELECT l.payment_id, 'MULTIPLE_DEBITS', l.currency, NULL, l.total_minor
    FROM ledger_totals l WHERE l.entry_count > 1
    UNION ALL
    SELECT p.payment_id, 'DEBIT_ON_NON_SUCCESS', l.currency, NULL, l.total_minor
    FROM payments p JOIN ledger_totals l ON p.payment_id = l.payment_id
    WHERE p.status <> 'succeeded'
    UNION ALL
    SELECT l.payment_id, 'UNMATCHED_LEDGER', l.currency, NULL, l.total_minor
    FROM ledger_totals l
    WHERE NOT EXISTS (SELECT 1 FROM payments p WHERE p.payment_id = l.payment_id)
)
SELECT * FROM findings ORDER BY payment_id, code, currency;
