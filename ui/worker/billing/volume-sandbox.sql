-- Apply once to the disposable volume-test database only.
ALTER TABLE credit_topups ADD COLUMN grant_until BIGINT;
