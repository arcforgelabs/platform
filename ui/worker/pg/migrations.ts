// Postgres migrations, numbered, applied in order by pg/setup and kept in
// console_meta.schema_version. Each one names the D1 migrations
// (ui/worker/migrations) it carries over: a D1 migration without a Postgres
// one fails migrations.test.ts.
//
// A migration lands in the same PR as its D1 one. The new Worker runs
// before console-pg-setup applies it, so a migration only adds (a table, a
// column with a default, an index); a removal waits for a later PR.
//
// The nightly copies (pg/backup.ts) restore into a newer schema only when
// each later column has a default or allows NULL, and each later table
// starts empty. A migration that renames or removes a column, or fills a
// new column from other data, breaks the older copies (refused, or
// restored with the default instead of the computed value). Prefer
// add-only migrations; after one that is not, take a fresh copy at once
// (the nightly job, or console-pg-backups to see it) and a restore test.
// Each new table also needs its grants to console_app and console_system.
import base from './schema'

export type Migration = { version: number; d1: string[]; sql: string }

const range = (from: number, to: number, skip: number[] = []) =>
  Array.from({ length: to - from + 1 }, (_, i) => from + i)
    .filter((n) => !skip.includes(n))
    .map((n) => String(n).padStart(4, '0'))

export const migrations: Migration[] = [
  // D1 has no 0019.
  { version: 1, d1: range(1, 25, [19]), sql: base },
  {
    version: 2,
    d1: ['0026'],
    sql: `
CREATE TABLE staff_box_build_requests (
  id TEXT PRIMARY KEY NOT NULL,
  account TEXT NOT NULL,
  recipient TEXT NOT NULL,
  agent_name TEXT NOT NULL,
  requested_by TEXT NOT NULL,
  requested_at BIGINT NOT NULL
);
CREATE INDEX staff_box_build_requests_recent ON staff_box_build_requests (requested_at, id);
CREATE TABLE staff_box_build_results (
  request_id TEXT PRIMARY KEY NOT NULL REFERENCES staff_box_build_requests(id),
  box_id TEXT UNIQUE NOT NULL,
  status TEXT NOT NULL CHECK (status IN ('building', 'needs_attention', 'ready'))
);
ALTER TABLE staff_box_build_results ENABLE ROW LEVEL SECURITY;
ALTER TABLE staff_box_build_results FORCE ROW LEVEL SECURITY;
CREATE POLICY system_all ON staff_box_build_results USING (app_system()) WITH CHECK (app_system());
GRANT SELECT, INSERT, UPDATE (status) ON staff_box_build_results TO console_system;
ALTER TABLE staff_box_build_requests ENABLE ROW LEVEL SECURITY;
ALTER TABLE staff_box_build_requests FORCE ROW LEVEL SECURITY;
CREATE POLICY system_all ON staff_box_build_requests USING (app_system()) WITH CHECK (app_system());
GRANT SELECT, INSERT ON staff_box_build_requests TO console_system;
`,
  },
  {
    version: 3,
    d1: ['0027'],
    sql: `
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
ALTER TABLE box_address_requests ENABLE ROW LEVEL SECURITY;
ALTER TABLE box_address_requests FORCE ROW LEVEL SECURITY;
CREATE POLICY account_rows ON box_address_requests TO console_app
  USING (account_id = app_account() AND box_id = ANY (app_boxes()))
  WITH CHECK (account_id = app_account() AND box_id = ANY (app_boxes()));
CREATE POLICY system_all ON box_address_requests USING (app_system()) WITH CHECK (app_system());
GRANT SELECT, INSERT ON box_address_requests TO console_app;
GRANT SELECT, UPDATE (verified_at, declined_at) ON box_address_requests TO console_system;
`,
  },
]
