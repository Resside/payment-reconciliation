PRAGMA foreign_keys = ON;
CREATE TABLE payment_events (
    event_id TEXT PRIMARY KEY,
    payment_id TEXT NOT NULL,
    status TEXT NOT NULL CHECK(status IN ('pending','succeeded','declined')),
    amount_minor INTEGER NOT NULL CHECK(amount_minor > 0),
    currency TEXT NOT NULL CHECK(currency IN ('BYN','EUR','USD')),
    occurred_at TEXT NOT NULL,
    received_at TEXT NOT NULL
);
-- No FK on payment_id here: unmatched ledger references are part of the task.
CREATE TABLE ledger_entries (
    entry_id TEXT PRIMARY KEY,
    payment_id TEXT NOT NULL,
    amount_minor INTEGER NOT NULL CHECK(amount_minor > 0),
    currency TEXT NOT NULL CHECK(currency IN ('BYN','EUR','USD')),
    posted_at TEXT NOT NULL,
    received_at TEXT NOT NULL
);
CREATE INDEX ix_events_payment ON payment_events(payment_id, occurred_at);
CREATE INDEX ix_ledger_payment ON ledger_entries(payment_id);
