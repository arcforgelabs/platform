-- Run only in a newly initialized, disposable database after admission.sql.
\set ON_ERROR_STOP on
CREATE ROLE canary_fixture_a LOGIN;
CREATE ROLE canary_fixture_b LOGIN;
CREATE ROLE canary_fixture_writer LOGIN;
CREATE ROLE canary_fixture_admitter LOGIN;
GRANT USAGE ON SCHEMA runner_canary TO canary_fixture_a, canary_fixture_b, canary_fixture_writer;
GRANT USAGE ON SCHEMA runner_canary TO canary_fixture_admitter;
GRANT INSERT (grant_id, account_id, slot, plan_sha256, staff_approval_sha256, effect_id,
    monthly_cap_cents, monthly_quote_cents, expected_state_lineage, starts_at, expires_at,
    runner_a, runner_b, writer) ON runner_canary.admission TO canary_fixture_admitter;
GRANT EXECUTE ON FUNCTION runner_canary.claim(uuid) TO canary_fixture_a, canary_fixture_b;
GRANT EXECUTE ON FUNCTION
    runner_canary.reserve_create(uuid, name, bigint, text, text, text, uuid, integer, integer, bigint, text),
    runner_canary.record_provider_receipt(uuid, name, bigint, uuid, bigint),
    runner_canary.record_create_exit(uuid, name, bigint, uuid),
    runner_canary.finish(uuid, name, bigint, uuid, bigint, bigint, uuid),
    runner_canary.can_reconcile(uuid, name, bigint, uuid)
TO canary_fixture_writer;

SET SESSION AUTHORIZATION canary_fixture_admitter;
DO $$ BEGIN
    BEGIN
        INSERT INTO runner_canary.admission (slot, provider_receipt_id) VALUES ('b4m6qz', 901);
        RAISE EXCEPTION 'An admitter can create a provider receipt';
    EXCEPTION WHEN insufficient_privilege THEN NULL;
    END;
END $$;
RESET SESSION AUTHORIZATION;

INSERT INTO runner_canary.admission (
    grant_id, account_id, slot, plan_sha256, staff_approval_sha256, effect_id, monthly_cap_cents, monthly_quote_cents,
    expected_state_lineage, starts_at, expires_at, runner_a, runner_b, writer
) VALUES (
    '10000000-0000-0000-0000-000000000000', 'c7k2mq', 'b4m6qz', repeat('a', 64), repeat('c', 64),
    '20000000-0000-0000-0000-000000000000', 3000, 2000,
    '30000000-0000-0000-0000-000000000000',
    clock_timestamp() - interval '1 minute', date_trunc('second', clock_timestamp()) + interval '10 minutes',
    'canary_fixture_a', 'canary_fixture_b', 'canary_fixture_writer'
);
SELECT extract(epoch FROM expires_at)::bigint AS expiry FROM runner_canary.admission \gset
SET canary_fixture.expiry = :'expiry';

SET SESSION AUTHORIZATION canary_fixture_b;
DO $$ BEGIN
    IF runner_canary.claim('10000000-0000-0000-0000-000000000000') IS NOT NULL THEN
        RAISE EXCEPTION 'Runner B acquired the first create claim';
    END IF;
END $$;

SET SESSION AUTHORIZATION canary_fixture_a;
DO $$ BEGIN
    IF runner_canary.claim('10000000-0000-0000-0000-000000000000') IS DISTINCT FROM 1 THEN
        RAISE EXCEPTION 'Runner A could not claim the grant';
    END IF;
    IF has_table_privilege(session_user, 'runner_canary.admission', 'UPDATE')
        OR has_function_privilege(session_user,
            'runner_canary.record_provider_receipt(uuid,name,bigint,uuid,bigint)', 'EXECUTE')
        OR has_function_privilege(session_user,
            'runner_canary.reserve_create(uuid,name,bigint,text,text,text,uuid,integer,integer,bigint,text)', 'EXECUTE')
        OR has_function_privilege(session_user,
            'runner_canary.record_create_exit(uuid,name,bigint,uuid)', 'EXECUTE') THEN
        RAISE EXCEPTION 'Runner A can write directly';
    END IF;
END $$;

SET SESSION AUTHORIZATION canary_fixture_b;
DO $$ BEGIN
    IF runner_canary.claim('10000000-0000-0000-0000-000000000000') IS NOT NULL THEN
        RAISE EXCEPTION 'Runner B acquired a held claim';
    END IF;
END $$;

SET SESSION AUTHORIZATION canary_fixture_writer;
DO $$ DECLARE
    expiry bigint := current_setting('canary_fixture.expiry')::bigint;
BEGIN
    IF runner_canary.reserve_create('10000000-0000-0000-0000-000000000000', 'canary_fixture_a', 1,
            'c7k2mq', 'b4m6qz', repeat('b', 64), '20000000-0000-0000-0000-000000000000', 2000, 3000, expiry, repeat('c', 64))
        OR runner_canary.reserve_create('10000000-0000-0000-0000-000000000000', 'canary_fixture_a', 1,
            'c7k2mq', 'b4m6qz', repeat('a', 64), '20000000-0000-0000-0000-000000000000', 1999, 3000, expiry, repeat('c', 64))
        OR runner_canary.reserve_create('10000000-0000-0000-0000-000000000000', 'canary_fixture_a', 1,
            'c7k2mq', 'b4m6qz', repeat('a', 64), '20000000-0000-0000-0000-000000000000', 2000, 3100, expiry, repeat('c', 64))
        OR runner_canary.reserve_create('10000000-0000-0000-0000-000000000000', 'canary_fixture_a', 1,
            'c7k2mq', 'b4m6qz', repeat('a', 64), '20000000-0000-0000-0000-000000000000', 2000, 3000, expiry + 1, repeat('c', 64))
        OR runner_canary.reserve_create('10000000-0000-0000-0000-000000000000', 'canary_fixture_a', 1,
            'c7k2mq', 'b4m6qz', repeat('a', 64), '20000000-0000-0000-0000-000000000000', 2000, 3000, expiry, repeat('d', 64)) THEN
        RAISE EXCEPTION 'Mismatched plan, quote, cap, expiry or proof admitted';
    END IF;
    IF NOT runner_canary.reserve_create('10000000-0000-0000-0000-000000000000', 'canary_fixture_a', 1,
            'c7k2mq', 'b4m6qz', repeat('a', 64), '20000000-0000-0000-0000-000000000000', 2000, 3000, expiry, repeat('c', 64)) THEN
        RAISE EXCEPTION 'The exact permit was refused';
    END IF;
END $$;

RESET SESSION AUTHORIZATION;
-- The first slot's spent permit must not serialize a different slot.
INSERT INTO runner_canary.admission (
    grant_id, account_id, slot, plan_sha256, staff_approval_sha256, effect_id, monthly_cap_cents, monthly_quote_cents,
    expected_state_lineage, starts_at, expires_at, runner_a, runner_b, writer
)
SELECT '10000000-0000-0000-0000-000000000001', account_id, 'b4m6qx', plan_sha256, repeat('d', 64),
       '20000000-0000-0000-0000-000000000001', monthly_cap_cents, monthly_quote_cents, expected_state_lineage,
       starts_at, expires_at, runner_a, runner_b, writer
FROM runner_canary.admission WHERE slot = 'b4m6qz';
DO $$ BEGIN
    BEGIN
        UPDATE runner_canary.admission SET slot = 'b4m6qz' WHERE slot = 'b4m6qx';
        RAISE EXCEPTION 'Two grants targeted the same slot';
    EXCEPTION WHEN unique_violation THEN NULL;
    END;
END $$;

SET SESSION AUTHORIZATION canary_fixture_a;
DO $$ BEGIN
    IF runner_canary.claim('10000000-0000-0000-0000-000000000001') IS DISTINCT FROM 1 THEN
        RAISE EXCEPTION 'An unrelated slot was blocked by the active first job';
    END IF;
END $$;
RESET SESSION AUTHORIZATION;
-- A lease can expire before the armed writer exits.
UPDATE runner_canary.admission SET lease_until = clock_timestamp() - interval '1 second' WHERE slot = 'b4m6qz';
SET SESSION AUTHORIZATION canary_fixture_b;
DO $$ BEGIN
    IF runner_canary.claim('10000000-0000-0000-0000-000000000000') IS NOT NULL THEN
        RAISE EXCEPTION 'Runner B took over before the writer exited';
    END IF;
END $$;

SET SESSION AUTHORIZATION canary_fixture_writer;
DO $$ BEGIN
    IF NOT runner_canary.reserve_create('10000000-0000-0000-0000-000000000001', 'canary_fixture_a', 1,
            'c7k2mq', 'b4m6qx', repeat('a', 64), '20000000-0000-0000-0000-000000000001', 2000, 3000,
            current_setting('canary_fixture.expiry')::bigint, repeat('d', 64)) THEN
        RAISE EXCEPTION 'The second slot could not reserve a create while the first slot was running';
    END IF;
    IF runner_canary.record_provider_receipt('10000000-0000-0000-0000-000000000000', 'canary_fixture_a', 2,
            '20000000-0000-0000-0000-000000000000', 900)
        OR runner_canary.record_provider_receipt('10000000-0000-0000-0000-000000000001', 'canary_fixture_a', 1,
            '20000000-0000-0000-0000-000000000000', 900)
        THEN
        RAISE EXCEPTION 'The provider receipt must bind the original slot and permit and cannot be replaced';
    END IF;
    IF NOT runner_canary.record_provider_receipt('10000000-0000-0000-0000-000000000000', 'canary_fixture_a', 1,
            '20000000-0000-0000-0000-000000000000', 901) THEN
        RAISE EXCEPTION 'The exact provider receipt was refused';
    END IF;
    IF runner_canary.record_provider_receipt('10000000-0000-0000-0000-000000000000', 'canary_fixture_a', 1,
            '20000000-0000-0000-0000-000000000000', 902) THEN
        RAISE EXCEPTION 'The provider receipt was replaced';
    END IF;
    IF runner_canary.record_create_exit('10000000-0000-0000-0000-000000000000', 'canary_fixture_a', 2,
            '20000000-0000-0000-0000-000000000000')
        OR NOT runner_canary.record_create_exit('10000000-0000-0000-0000-000000000000', 'canary_fixture_a', 1,
            '20000000-0000-0000-0000-000000000000') THEN
        RAISE EXCEPTION 'Only the generation that submitted the create can have its exit recorded';
    END IF;
END $$;

SET SESSION AUTHORIZATION canary_fixture_writer;
SELECT runner_canary.record_create_exit('10000000-0000-0000-0000-000000000001', 'canary_fixture_a', 1,
    '20000000-0000-0000-0000-000000000001');
RESET SESSION AUTHORIZATION;
UPDATE runner_canary.admission SET lease_until = clock_timestamp() - interval '1 second' WHERE slot = 'b4m6qx';
SET SESSION AUTHORIZATION canary_fixture_b;
SELECT runner_canary.claim('10000000-0000-0000-0000-000000000001');
SET SESSION AUTHORIZATION canary_fixture_writer;
DO $$ BEGIN
    IF NOT runner_canary.can_reconcile('10000000-0000-0000-0000-000000000001', 'canary_fixture_b', 2,
            '20000000-0000-0000-0000-000000000001')
        OR runner_canary.finish('10000000-0000-0000-0000-000000000001', 'canary_fixture_b', 2,
            '20000000-0000-0000-0000-000000000001', 902, 902, '30000000-0000-0000-0000-000000000000') THEN
        RAISE EXCEPTION 'A spent permit without a durable provider receipt must hold even when observed IDs match';
    END IF;
END $$;
RESET SESSION AUTHORIZATION;

SET SESSION AUTHORIZATION canary_fixture_b;
DO $$ BEGIN
    IF runner_canary.claim('10000000-0000-0000-0000-000000000000') IS DISTINCT FROM 2 THEN
        RAISE EXCEPTION 'Runner B could not take over';
    END IF;
END $$;

SET SESSION AUTHORIZATION canary_fixture_writer;
DO $$ DECLARE
    expiry bigint := current_setting('canary_fixture.expiry')::bigint;
BEGIN
    IF runner_canary.reserve_create('10000000-0000-0000-0000-000000000000', 'canary_fixture_a', 1,
            'c7k2mq', 'b4m6qz', repeat('a', 64), '20000000-0000-0000-0000-000000000000', 2000, 3000, expiry, repeat('c', 64))
        OR runner_canary.reserve_create('10000000-0000-0000-0000-000000000000', 'canary_fixture_b', 2,
            'c7k2mq', 'b4m6qz', repeat('a', 64), '20000000-0000-0000-0000-000000000000', 2000, 3000, expiry, repeat('c', 64)) THEN
        RAISE EXCEPTION 'A second create was admitted';
    END IF;
    IF runner_canary.can_reconcile('10000000-0000-0000-0000-000000000000', 'canary_fixture_a', 1,
            '20000000-0000-0000-0000-000000000000')
        OR NOT runner_canary.can_reconcile('10000000-0000-0000-0000-000000000000', 'canary_fixture_b', 2,
            '20000000-0000-0000-0000-000000000000') THEN
        RAISE EXCEPTION 'Only Runner B can request readback';
    END IF;
    IF runner_canary.finish('10000000-0000-0000-0000-000000000000', 'canary_fixture_a', 1,
            '20000000-0000-0000-0000-000000000000', 901, 901, '30000000-0000-0000-0000-000000000000')
        OR runner_canary.finish('10000000-0000-0000-0000-000000000000', 'canary_fixture_b', 2,
            '20000000-0000-0000-0000-000000000000', 901, 902, '30000000-0000-0000-0000-000000000000')
        OR runner_canary.finish('10000000-0000-0000-0000-000000000000', 'canary_fixture_b', 2,
            '20000000-0000-0000-0000-000000000000', 902, 902, '30000000-0000-0000-0000-000000000000')
        OR runner_canary.finish('10000000-0000-0000-0000-000000000000', 'canary_fixture_b', 2,
            '20000000-0000-0000-0000-000000000000', 901, 901, '40000000-0000-0000-0000-000000000000') THEN
        RAISE EXCEPTION 'Completion admitted with a stale holder, wrong provider ID or wrong state';
    END IF;
    IF NOT runner_canary.finish('10000000-0000-0000-0000-000000000000', 'canary_fixture_b', 2,
            '20000000-0000-0000-0000-000000000000', 901, 901, '30000000-0000-0000-0000-000000000000') THEN
        RAISE EXCEPTION 'Verified completion was refused';
    END IF;
END $$;

RESET SESSION AUTHORIZATION;
DO $$ BEGIN
    IF NOT EXISTS (
        SELECT FROM runner_canary.admission
        WHERE intent_generation = 1 AND completion_generation = 2 AND provider_id = 901
    ) THEN
        RAISE EXCEPTION 'Single intent and replacement completion missing';
    END IF;
END $$;
