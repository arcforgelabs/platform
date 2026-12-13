-- Install or upgrade the approved pilot database as its dedicated schema owner.
-- Installation creates no grant, provider credential, or role assignment.
BEGIN;

CREATE SCHEMA IF NOT EXISTS runner_canary;
REVOKE ALL ON SCHEMA runner_canary FROM PUBLIC;

CREATE TABLE IF NOT EXISTS runner_canary.admission (
    grant_id uuid NOT NULL UNIQUE,
    account_id text NOT NULL CHECK (account_id ~ '^c[0-9a-hjkmnp-tv-z]{5}$'),
    slot text PRIMARY KEY CHECK (slot ~ '^b[0-9a-hjkmnp-tv-z]{5}$'),
    plan_sha256 text NOT NULL CHECK (plan_sha256 ~ '^[0-9a-f]{64}$'),
    staff_approval_sha256 text NOT NULL UNIQUE CHECK (staff_approval_sha256 ~ '^[0-9a-f]{64}$'),
    effect_id uuid NOT NULL UNIQUE,
    monthly_cap_cents integer NOT NULL CHECK (monthly_cap_cents > 0),
    monthly_quote_cents integer NOT NULL CHECK (monthly_quote_cents BETWEEN 1 AND monthly_cap_cents),
    expected_state_lineage uuid NOT NULL,
    starts_at timestamptz NOT NULL,
    expires_at timestamptz NOT NULL CHECK (expires_at > starts_at),
    runner_a name NOT NULL,
    runner_b name NOT NULL CHECK (runner_b <> runner_a),
    writer name NOT NULL CHECK (writer <> runner_a AND writer <> runner_b),
    holder name CHECK (holder IN (runner_a, runner_b)),
    generation bigint NOT NULL DEFAULT 0,
    lease_until timestamptz,
    intent_generation bigint,
    create_exited boolean NOT NULL DEFAULT false CHECK (NOT create_exited OR intent_generation IS NOT NULL),
    provider_receipt_id bigint UNIQUE CHECK (provider_receipt_id IS NULL OR (provider_receipt_id > 0 AND intent_generation IS NOT NULL)),
    provider_id bigint CHECK (provider_id > 0),
    state_lineage uuid,
    completion_generation bigint,
    CHECK (num_nonnulls(provider_id, state_lineage, completion_generation) IN (0, 3)),
    CHECK (completion_generation IS NULL OR intent_generation IS NOT NULL)
);
REVOKE ALL ON runner_canary.admission FROM PUBLIC;

LOCK TABLE runner_canary.admission IN ACCESS EXCLUSIVE MODE;
DO $$ BEGIN
    IF EXISTS (
        SELECT FROM pg_catalog.pg_attribute
        WHERE attrelid = 'runner_canary.admission'::regclass
          AND attname = 'singleton' AND NOT attisdropped
    ) THEN
        IF EXISTS (SELECT FROM runner_canary.admission WHERE intent_generation IS NOT NULL AND completion_generation IS NULL) THEN
            RAISE EXCEPTION 'Resolve the existing canary create before upgrading its receipt storage';
        END IF;
        ALTER TABLE runner_canary.admission
            DROP COLUMN singleton,
            ADD PRIMARY KEY (slot),
            ADD COLUMN provider_receipt_id bigint UNIQUE CHECK (provider_receipt_id IS NULL OR (provider_receipt_id > 0 AND intent_generation IS NOT NULL));
        -- The old completion already checked provider and state IDs against each other.
        UPDATE runner_canary.admission SET provider_receipt_id = provider_id
        WHERE completion_generation IS NOT NULL;
    END IF;
END $$;

CREATE OR REPLACE FUNCTION runner_canary.require_fresh_admission() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $$ BEGIN
    IF NEW.generation <> 0 OR NEW.create_exited OR num_nonnulls(
        NEW.holder, NEW.lease_until, NEW.intent_generation, NEW.provider_receipt_id,
        NEW.provider_id, NEW.state_lineage, NEW.completion_generation
    ) <> 0 THEN
        RAISE EXCEPTION 'Canary admission cannot include an existing claim or receipt' USING ERRCODE = '23514';
    END IF;
    RETURN NEW;
END $$;

CREATE OR REPLACE TRIGGER fresh_admission
BEFORE INSERT ON runner_canary.admission FOR EACH ROW
EXECUTE FUNCTION runner_canary.require_fresh_admission();

CREATE OR REPLACE FUNCTION runner_canary.claim(p_grant uuid) RETURNS bigint
LANGUAGE sql SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
    UPDATE runner_canary.admission AS job
    SET holder = session_user, generation = generation + 1,
        lease_until = clock_timestamp() + interval '5 minutes'
    WHERE job.grant_id = p_grant
      AND ((session_user = runner_a AND intent_generation IS NULL)
           OR (session_user = runner_b AND create_exited))
      AND clock_timestamp() >= starts_at
      AND (clock_timestamp() < expires_at OR intent_generation IS NOT NULL)
      AND completion_generation IS NULL
      AND (lease_until IS NULL OR lease_until <= clock_timestamp())
    RETURNING generation;
$$;

CREATE OR REPLACE FUNCTION runner_canary.reserve_create(
    p_grant uuid, p_runner name, p_generation bigint, p_account text, p_slot text,
    p_plan_sha256 text, p_effect uuid, p_monthly_cents integer,
    p_cap_cents integer, p_expires_at bigint, p_approval_sha256 text
) RETURNS boolean
LANGUAGE sql SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
    -- Commit this permit before submitting the create. An uncertain result
    -- keeps the permit spent, even after a new runner takes over.
    WITH reserved AS (
        UPDATE runner_canary.admission AS job
        SET intent_generation = p_generation
        WHERE job.grant_id = p_grant AND session_user = writer
          AND holder = p_runner AND p_runner = runner_a AND generation = p_generation
          AND lease_until > clock_timestamp()
          AND clock_timestamp() >= starts_at AND clock_timestamp() < expires_at
          AND account_id = p_account AND slot = p_slot AND plan_sha256 = p_plan_sha256
          AND effect_id = p_effect AND p_monthly_cents = monthly_quote_cents
          AND monthly_cap_cents = p_cap_cents AND expires_at = to_timestamp(p_expires_at)
          AND staff_approval_sha256 = p_approval_sha256
          AND intent_generation IS NULL
        RETURNING 1
    )
    SELECT EXISTS (SELECT FROM reserved);
$$;

CREATE OR REPLACE FUNCTION runner_canary.record_provider_receipt(
    p_grant uuid, p_runner name, p_generation bigint, p_effect uuid, p_provider_id bigint
) RETURNS boolean
LANGUAGE sql SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
    WITH recorded AS (
        UPDATE runner_canary.admission AS job
        SET provider_receipt_id = p_provider_id
        WHERE job.grant_id = p_grant AND session_user = writer
          AND holder = p_runner AND p_runner = runner_a AND generation = p_generation
          AND effect_id = p_effect AND intent_generation = p_generation AND NOT create_exited
          AND p_provider_id > 0 AND (provider_receipt_id IS NULL OR provider_receipt_id = p_provider_id)
        RETURNING 1
    )
    SELECT EXISTS (SELECT FROM recorded);
$$;

CREATE OR REPLACE FUNCTION runner_canary.record_create_exit(
    p_grant uuid, p_runner name, p_generation bigint, p_effect uuid
) RETURNS boolean
LANGUAGE sql SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
    WITH exited AS (
        UPDATE runner_canary.admission AS job
        SET create_exited = true
        WHERE job.grant_id = p_grant AND session_user = writer
          AND holder = p_runner AND generation = p_generation
          AND effect_id = p_effect AND intent_generation = p_generation AND NOT create_exited
        RETURNING 1
    )
    SELECT EXISTS (SELECT FROM exited);
$$;

CREATE OR REPLACE FUNCTION runner_canary.finish(
    p_grant uuid, p_runner name, p_generation bigint, p_effect uuid,
    p_provider_id bigint, p_state_provider_id bigint, p_state_lineage uuid
) RETURNS boolean
LANGUAGE sql SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
    -- Only the writer records verified provider and state observations.
    WITH completed AS (
        UPDATE runner_canary.admission AS job
        SET provider_id = p_provider_id, state_lineage = p_state_lineage,
            completion_generation = p_generation
        WHERE job.grant_id = p_grant AND session_user = writer
          AND holder = p_runner AND generation = p_generation AND lease_until > clock_timestamp()
          AND effect_id = p_effect AND p_runner = runner_b AND create_exited
          AND provider_receipt_id = p_provider_id
          AND p_provider_id = p_state_provider_id AND p_provider_id > 0
          AND p_state_lineage = expected_state_lineage AND completion_generation IS NULL
        RETURNING 1
    )
    SELECT EXISTS (SELECT FROM completed);
$$;

CREATE OR REPLACE FUNCTION runner_canary.can_reconcile(
    p_grant uuid, p_runner name, p_generation bigint, p_effect uuid
) RETURNS boolean
LANGUAGE sql SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
    SELECT EXISTS (
        SELECT FROM runner_canary.admission AS job
        WHERE job.grant_id = p_grant AND session_user = writer
          AND holder = p_runner AND generation = p_generation AND lease_until > clock_timestamp()
          AND effect_id = p_effect AND p_runner = runner_b AND create_exited AND completion_generation IS NULL
    );
$$;

REVOKE EXECUTE ON ALL FUNCTIONS IN SCHEMA runner_canary FROM PUBLIC;
COMMIT;
