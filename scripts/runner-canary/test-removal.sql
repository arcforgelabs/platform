-- Disposable database only, after admission.sql, test-admission.sql and removal.sql.
\set ON_ERROR_STOP on
INSERT INTO runner_canary.removal (grant_id, effect_id, provider_id, state_lineage, approval_sha256, expires_at)
SELECT grant_id, effect_id, provider_id, state_lineage, repeat('e',64), clock_timestamp() + interval '2 minutes'
FROM runner_canary.admission WHERE provider_id = 901;

GRANT EXECUTE ON FUNCTION runner_canary.reserve_removal(uuid,uuid,text)
TO canary_fixture_writer, canary_fixture_b;

SET SESSION AUTHORIZATION canary_fixture_b;
DO $$ BEGIN
    IF runner_canary.reserve_removal('10000000-0000-0000-0000-000000000000',
            '20000000-0000-0000-0000-000000000000',repeat('e',64)) THEN
        RAISE EXCEPTION 'Runner reserved a removal';
    END IF;
END $$;
RESET SESSION AUTHORIZATION;

SET SESSION AUTHORIZATION canary_fixture_writer;
DO $$
DECLARE
    g uuid := '10000000-0000-0000-0000-000000000000';
    e uuid := '20000000-0000-0000-0000-000000000000';
BEGIN
    IF runner_canary.reserve_removal(g,e,repeat('f',64))
        OR runner_canary.reserve_removal(g,g,repeat('e',64)) THEN
        RAISE EXCEPTION 'Mismatch reserved a removal';
    END IF;
    IF NOT runner_canary.reserve_removal(g,e,repeat('e',64)) THEN
        RAISE EXCEPTION 'Expected reservation refused';
    END IF;
END $$;
DO $$ BEGIN
    IF runner_canary.reserve_removal('10000000-0000-0000-0000-000000000000',
            '20000000-0000-0000-0000-000000000000',repeat('e',64)) THEN
        RAISE EXCEPTION 'Duplicate removal';
    END IF;
    BEGIN
        UPDATE runner_canary.removal SET reserved_at = NULL;
        RAISE EXCEPTION 'Writer could reset removal';
    EXCEPTION WHEN insufficient_privilege THEN NULL;
    END;
END $$;
RESET SESSION AUTHORIZATION;
