CREATE TABLE box_address_requests (
  name TEXT PRIMARY KEY NOT NULL,
  box_id TEXT NOT NULL,
  account_id TEXT NOT NULL,
  requested_by TEXT NOT NULL,
  requested_at BIGINT NOT NULL,
  verified_at BIGINT,
  declined_at BIGINT,
  CHECK (verified_at IS NULL OR declined_at IS NULL)
);
CREATE UNIQUE INDEX box_address_requests_one_live
  ON box_address_requests (box_id) WHERE declined_at IS NULL;
