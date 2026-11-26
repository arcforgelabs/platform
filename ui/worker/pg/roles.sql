-- Console roles on PlanetScale Postgres (#1909). Run once, before
-- schema.sql, as the PlanetScale default role, by the gateway job
-- platform-console pg-setup. The login password is never in this file: the
-- job sets it with ALTER ROLE ... PASSWORD from OpenBao.
--
-- Two logins, one per scope, each through its own Hyperdrive config. Each
-- has NOINHERIT and is a member of one scope role only: it holds no table
-- rights until db.ts sets that role in the transaction, and the app login
-- can never become console_system.
--
-- Limit: row-level security here stops a query that forgets its account
-- filter. SQL injected into an app statement could still change
-- app.account_id; parameters (never string-built SQL) are the guard there.

CREATE ROLE console_owner NOLOGIN;
CREATE ROLE console_app NOLOGIN;
CREATE ROLE console_system NOLOGIN;
CREATE ROLE console_app_login LOGIN NOINHERIT;
CREATE ROLE console_system_login LOGIN NOINHERIT;
GRANT console_app TO console_app_login;
GRANT console_system TO console_system_login;
-- The owner's rows are filtered like the app's (FORCE ROW LEVEL SECURITY),
-- except through console_system.
GRANT console_system TO console_owner;
-- The setup role runs schema.sql as the owner (SET ROLE console_owner).
GRANT console_owner TO CURRENT_USER;
CREATE SCHEMA console AUTHORIZATION console_owner;
ALTER ROLE console_app_login SET search_path = console;
ALTER ROLE console_system_login SET search_path = console;
