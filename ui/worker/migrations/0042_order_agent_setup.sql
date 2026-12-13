CREATE TABLE order_agent_setup (
  order_id TEXT PRIMARY KEY REFERENCES checkout_orders (id),
  profile TEXT NOT NULL,
  state TEXT NOT NULL DEFAULT 'pending'
    CHECK (state IN ('pending', 'review', 'approved', 'applying', 'installed', 'complete', 'blocked')),
  review_id TEXT,
  review TEXT,
  agent_id TEXT,
  wanted_version INTEGER,
  issue TEXT,
  updated_at INTEGER NOT NULL
);
