-- Owner display only. Settings history and ownership remain system-only.
CREATE TABLE wallet_views (
  account_id TEXT PRIMARY KEY NOT NULL REFERENCES billing_heads(account_id),
  payload TEXT NOT NULL
);
