-- Disposable D1 only, after 0004_credit_topups.sql. Never a Console migration.
CREATE TABLE credit_sandbox_run (
 slot INTEGER PRIMARY KEY CHECK (slot = 1),
 account_id TEXT NOT NULL
);
