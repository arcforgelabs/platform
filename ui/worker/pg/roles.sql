-- Console roles on PlanetScale Postgres (#1909). Run once, before
-- schema.sql, as the PlanetScale default role, by the gateway job
-- platform-console pg-setup. The login password is never in this file: the
-- job sets it with ALTER ROLE ... PASSWORD from OpenBao.
--
-- console_login has NOINHERIT. It holds no table rights of its own. db.ts
-- runs SET LOCAL ROLE console_app or console_system in each transaction, so
-- a statement outside a transaction can read nothing.

CREATE ROLE console_owner NOLOGIN;
CREATE ROLE console_app NOLOGIN;
CREATE ROLE console_system NOLOGIN;
CREATE ROLE console_login LOGIN NOINHERIT;
GRANT console_app, console_system TO console_login;
-- The owner's rows are filtered like the app's (FORCE ROW LEVEL SECURITY),
-- except through console_system.
GRANT console_system TO console_owner;
-- The setup role runs schema.sql as the owner (SET ROLE console_owner).
GRANT console_owner TO CURRENT_USER;
CREATE SCHEMA console AUTHORIZATION console_owner;
ALTER ROLE console_login SET search_path = console;
