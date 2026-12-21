-- Separate, one-time migration after admission.sql. No role or grant is created.
-- The independent approval service verifies the Staff signature, retirement and
-- run binding before inserting only the first six columns. Never upsert.
BEGIN;
CREATE TABLE runner_canary.removal (
    grant_id uuid PRIMARY KEY REFERENCES runner_canary.admission(grant_id),
    effect_id uuid UNIQUE NOT NULL REFERENCES runner_canary.admission(effect_id),
    provider_id bigint UNIQUE NOT NULL CHECK (provider_id > 0),
    state_lineage uuid NOT NULL,
    approval_sha256 text NOT NULL UNIQUE CHECK (approval_sha256 ~ '^[0-9a-f]{64}$'),
    expires_at timestamptz NOT NULL,
    admitted_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    reserved_at timestamptz,
    CHECK (admitted_at < expires_at AND expires_at <= admitted_at + interval '5 minutes'),
    CHECK (reserved_at IS NULL OR (reserved_at >= admitted_at AND reserved_at < expires_at))
);
REVOKE ALL ON runner_canary.removal FROM PUBLIC;

-- A separate connection must commit and close successfully before apply.
-- A lost response, timeout or false result requires independent reconciliation.
CREATE FUNCTION runner_canary.reserve_removal(
    p_grant uuid, p_effect uuid, p_approval text
) RETURNS boolean
LANGUAGE sql SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
    WITH reserved AS (
        UPDATE runner_canary.removal AS r
        SET reserved_at = clock_timestamp()
        FROM runner_canary.admission AS a
        WHERE r.grant_id = p_grant AND r.effect_id = p_effect
          AND r.approval_sha256 = p_approval AND r.reserved_at IS NULL
          AND clock_timestamp() >= r.admitted_at AND clock_timestamp() < r.expires_at
          AND a.grant_id = r.grant_id AND a.effect_id = r.effect_id
          AND session_user = a.writer AND a.holder = a.runner_b
          AND a.create_exited AND a.intent_generation > 0
          AND a.intent_generation < a.completion_generation AND a.completion_generation = a.generation
          AND a.provider_receipt_id = r.provider_id AND a.provider_id = r.provider_id
          AND a.state_lineage = r.state_lineage AND a.expected_state_lineage = r.state_lineage
        RETURNING 1
    )
    SELECT EXISTS (SELECT FROM reserved);
$$;
REVOKE ALL ON FUNCTION runner_canary.reserve_removal(uuid, uuid, text) FROM PUBLIC;
COMMIT;
