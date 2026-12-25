-- Audit trail. Rows are added, never changed or removed.
CREATE TABLE IF NOT EXISTS assessments (
    id             uuid        PRIMARY KEY DEFAULT gen_random_uuid(),
    created_at     timestamptz NOT NULL DEFAULT now(),
    created_by     text        NOT NULL,
    application_id bigint      NOT NULL,
    model_version  text        NOT NULL,
    policy_version text        NOT NULL,
    policy_sha256  text        NOT NULL,
    status         text        NOT NULL,
    inputs         jsonb       NOT NULL,
    result         jsonb       NOT NULL
);

CREATE TABLE IF NOT EXISTS decisions (
    id            bigint      GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    assessment_id uuid        NOT NULL REFERENCES assessments (id),
    created_at    timestamptz NOT NULL DEFAULT now(),
    decided_by    text        NOT NULL,
    decision      text        NOT NULL CHECK (decision IN ('approve', 'decline', 'refer')),
    reason        text        NOT NULL CHECK (length(trim(reason)) > 0)
);

CREATE OR REPLACE FUNCTION forbid_change() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    RAISE EXCEPTION 'audit records cannot be changed or deleted';
END $$;

CREATE OR REPLACE TRIGGER assessments_append_only
    BEFORE UPDATE OR DELETE OR TRUNCATE ON assessments
    FOR EACH STATEMENT EXECUTE FUNCTION forbid_change();

CREATE OR REPLACE TRIGGER decisions_append_only
    BEFORE UPDATE OR DELETE OR TRUNCATE ON decisions
    FOR EACH STATEMENT EXECUTE FUNCTION forbid_change();

-- Accounts and sign-in.
CREATE TABLE IF NOT EXISTS users (
    username        text        PRIMARY KEY CHECK (username = lower(trim(username)) AND username <> ''),
    password_hash   text        NOT NULL,
    role            text        NOT NULL CHECK (role IN ('officer', 'auditor')),
    active          boolean     NOT NULL DEFAULT true,
    failed_attempts int         NOT NULL DEFAULT 0,
    locked_until    timestamptz,
    created_at      timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS sessions (
    token_hash text        PRIMARY KEY,
    username   text        NOT NULL REFERENCES users (username),
    last_seen  timestamptz NOT NULL DEFAULT now(),
    expires_at timestamptz NOT NULL
);

CREATE TABLE IF NOT EXISTS auth_events (
    id         bigint      GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    created_at timestamptz NOT NULL DEFAULT now(),
    username   text        NOT NULL,
    event      text        NOT NULL
);

CREATE OR REPLACE TRIGGER auth_events_append_only
    BEFORE UPDATE OR DELETE OR TRUNCATE ON auth_events
    FOR EACH STATEMENT EXECUTE FUNCTION forbid_change();

-- Two-step sign-in (added after the first accounts, so altered in place).
ALTER TABLE users ADD COLUMN IF NOT EXISTS totp_secret text;
ALTER TABLE users ADD COLUMN IF NOT EXISTS totp_enabled boolean NOT NULL DEFAULT false;
ALTER TABLE users ADD COLUMN IF NOT EXISTS totp_last_step bigint;
ALTER TABLE users ADD COLUMN IF NOT EXISTS recovery_codes text[] NOT NULL DEFAULT '{}';
