// The roles SQL as a module, so the Worker bundle stays one file (tofu
// uploads only index.js). Plain SQL in the template: no backtick, no ${.
export default /* sql */ `
-- Console roles on PlanetScale Postgres (#1909). Run before schema.ts, as
-- the PlanetScale default role, by the runner API's pg/setup (pg/setup.ts).
-- It can run again: it makes only what is missing. The login passwords are
-- never in this file: pg/setup sets them from the Worker's secrets.
--
-- Two logins, one per scope, each through its own Hyperdrive config. Each
-- has NOINHERIT and is a member of one scope role only: it holds no table
-- rights until db.ts sets that role in the transaction, and the app login
-- can never become console_system.
--
-- Limit: row-level security here stops a query that forgets its account
-- filter. SQL injected into an app statement could still change
-- app.account_id; parameters (never string-built SQL) are the guard there.

DO $$
DECLARE r text;
BEGIN
  FOREACH r IN ARRAY ARRAY['console_owner', 'console_app', 'console_system'] LOOP
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = r) THEN
      EXECUTE format('CREATE ROLE %I NOLOGIN', r);
    END IF;
  END LOOP;
  FOREACH r IN ARRAY ARRAY['console_app_login', 'console_system_login'] LOOP
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = r) THEN
      EXECUTE format('CREATE ROLE %I LOGIN NOINHERIT', r);
    END IF;
  END LOOP;
END $$;
GRANT console_app TO console_app_login;
GRANT console_system TO console_system_login;
-- The owner's rows are filtered like the app's (FORCE ROW LEVEL SECURITY),
-- except through console_system.
GRANT console_system TO console_owner;
-- The setup role runs schema.ts as the owner (SET ROLE console_owner).
GRANT console_owner TO CURRENT_USER;
CREATE SCHEMA IF NOT EXISTS console AUTHORIZATION console_owner;
ALTER ROLE console_app_login SET search_path = console;
ALTER ROLE console_system_login SET search_path = console;
`
