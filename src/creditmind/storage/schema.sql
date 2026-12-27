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

-- Applicant rights: consent, review requests, notices and erasure.
ALTER TABLE assessments ADD COLUMN IF NOT EXISTS consent_reference text;

CREATE TABLE IF NOT EXISTS consent_events (
    id             bigint      GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    created_at     timestamptz NOT NULL DEFAULT now(),
    application_id bigint      NOT NULL,
    reference      text        NOT NULL CHECK (length(trim(reference)) > 0),
    event          text        NOT NULL CHECK (event IN ('given', 'withdrawn')),
    recorded_by    text        NOT NULL
);

CREATE TABLE IF NOT EXISTS reviews (
    id            bigint      GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    assessment_id uuid        NOT NULL REFERENCES assessments (id),
    created_at    timestamptz NOT NULL DEFAULT now(),
    recorded_by   text        NOT NULL,
    statement     text        NOT NULL CHECK (length(trim(statement)) > 0)
);

CREATE TABLE IF NOT EXISTS notices (
    id            bigint      GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    assessment_id uuid        NOT NULL REFERENCES assessments (id),
    created_at    timestamptz NOT NULL DEFAULT now(),
    issued_by     text        NOT NULL,
    content       jsonb       NOT NULL
);

CREATE TABLE IF NOT EXISTS erasures (
    id             bigint      GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    created_at     timestamptz NOT NULL DEFAULT now(),
    application_id bigint      NOT NULL,
    reason         text        NOT NULL
);

CREATE OR REPLACE TRIGGER consent_events_append_only
    BEFORE UPDATE OR DELETE OR TRUNCATE ON consent_events
    FOR EACH STATEMENT EXECUTE FUNCTION forbid_change();
CREATE OR REPLACE TRIGGER reviews_append_only
    BEFORE UPDATE OR DELETE OR TRUNCATE ON reviews
    FOR EACH STATEMENT EXECUTE FUNCTION forbid_change();
CREATE OR REPLACE TRIGGER notices_append_only
    BEFORE UPDATE OR DELETE OR TRUNCATE ON notices
    FOR EACH STATEMENT EXECUTE FUNCTION forbid_change();
CREATE OR REPLACE TRIGGER erasures_append_only
    BEFORE UPDATE OR DELETE OR TRUNCATE ON erasures
    FOR EACH STATEMENT EXECUTE FUNCTION forbid_change();

-- What happened to loans that were approved. The newest row per application counts.
CREATE TABLE IF NOT EXISTS outcomes (
    id             bigint      GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    created_at     timestamptz NOT NULL DEFAULT now(),
    application_id bigint      NOT NULL,
    assessment_id  uuid        NOT NULL REFERENCES assessments (id),
    outcome        text        NOT NULL CHECK (outcome IN ('repaid', 'late', 'defaulted')),
    recorded_by    text        NOT NULL
);

CREATE OR REPLACE TRIGGER outcomes_append_only
    BEFORE UPDATE OR DELETE OR TRUNCATE ON outcomes
    FOR EACH STATEMENT EXECUTE FUNCTION forbid_change();

-- Lending: offers, loans, money received and the double-entry ledger. All amounts are whole cents.
CREATE TABLE IF NOT EXISTS offers (
    id             uuid        PRIMARY KEY DEFAULT gen_random_uuid(),
    assessment_id  uuid        NOT NULL REFERENCES assessments (id),
    application_id bigint      NOT NULL,
    created_at     timestamptz NOT NULL DEFAULT now(),
    created_by     text        NOT NULL,
    expires_on     date        NOT NULL,
    terms          jsonb       NOT NULL,
    affordability  jsonb       NOT NULL
);

CREATE TABLE IF NOT EXISTS loans (
    id                     uuid        PRIMARY KEY DEFAULT gen_random_uuid(),
    offer_id               uuid        NOT NULL UNIQUE REFERENCES offers (id),
    application_id         bigint      NOT NULL,
    created_at             timestamptz NOT NULL DEFAULT now(),
    disbursed_by           text        NOT NULL,
    disbursed_on           date        NOT NULL,
    agreement_reference    text        NOT NULL CHECK (length(trim(agreement_reference)) > 0),
    disbursement_reference text        NOT NULL UNIQUE CHECK (length(trim(disbursement_reference)) > 0),
    principal              bigint      NOT NULL CHECK (principal > 0),
    schedule               jsonb       NOT NULL
);

-- A mistake is corrected with a negative row that names the payment it reverses.
CREATE TABLE IF NOT EXISTS payments (
    id          uuid        PRIMARY KEY DEFAULT gen_random_uuid(),
    loan_id     uuid        NOT NULL REFERENCES loans (id),
    created_at  timestamptz NOT NULL DEFAULT now(),
    recorded_by text        NOT NULL,
    amount      bigint      NOT NULL CHECK (amount <> 0),
    reference   text        NOT NULL UNIQUE CHECK (length(trim(reference)) > 0),
    reverses    uuid        UNIQUE REFERENCES payments (id),
    reason      text,
    CHECK ((reverses IS NULL AND amount > 0) OR (reverses IS NOT NULL AND amount < 0 AND reason IS NOT NULL))
);

CREATE TABLE IF NOT EXISTS ledger_entries (
    id         bigint      GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    created_at timestamptz NOT NULL DEFAULT now(),
    txn_id     uuid        NOT NULL,
    loan_id    uuid        NOT NULL REFERENCES loans (id),
    account    text        NOT NULL CHECK (account IN ('cash', 'loan_principal', 'interest_income', 'fee_income')),
    amount     bigint      NOT NULL CHECK (amount <> 0)  -- debit positive, credit negative
);
CREATE INDEX IF NOT EXISTS ledger_entries_txn ON ledger_entries (txn_id);

CREATE TABLE IF NOT EXISTS loan_notes (
    id          bigint      GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    loan_id     uuid        NOT NULL REFERENCES loans (id),
    created_at  timestamptz NOT NULL DEFAULT now(),
    recorded_by text        NOT NULL,
    kind        text        NOT NULL CHECK (kind IN ('contact', 'promise', 'dispute')),
    note        text        NOT NULL CHECK (length(trim(note)) > 0),
    promised_on date
);

CREATE OR REPLACE FUNCTION ledger_must_balance() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF (SELECT sum(amount) FROM ledger_entries WHERE txn_id = NEW.txn_id) <> 0 THEN
        RAISE EXCEPTION 'ledger transaction does not balance';
    END IF;
    RETURN NULL;
END $$;

-- checked when the transaction commits, once every entry is in
DROP TRIGGER IF EXISTS ledger_balanced ON ledger_entries;
CREATE CONSTRAINT TRIGGER ledger_balanced AFTER INSERT ON ledger_entries
    DEFERRABLE INITIALLY DEFERRED FOR EACH ROW EXECUTE FUNCTION ledger_must_balance();

CREATE OR REPLACE TRIGGER offers_append_only
    BEFORE UPDATE OR DELETE OR TRUNCATE ON offers
    FOR EACH STATEMENT EXECUTE FUNCTION forbid_change();
CREATE OR REPLACE TRIGGER loans_append_only
    BEFORE UPDATE OR DELETE OR TRUNCATE ON loans
    FOR EACH STATEMENT EXECUTE FUNCTION forbid_change();
CREATE OR REPLACE TRIGGER payments_append_only
    BEFORE UPDATE OR DELETE OR TRUNCATE ON payments
    FOR EACH STATEMENT EXECUTE FUNCTION forbid_change();
CREATE OR REPLACE TRIGGER ledger_entries_append_only
    BEFORE UPDATE OR DELETE OR TRUNCATE ON ledger_entries
    FOR EACH STATEMENT EXECUTE FUNCTION forbid_change();
CREATE OR REPLACE TRIGGER loan_notes_append_only
    BEFORE UPDATE OR DELETE OR TRUNCATE ON loan_notes
    FOR EACH STATEMENT EXECUTE FUNCTION forbid_change();

ALTER TABLE loan_notes ADD COLUMN IF NOT EXISTS promised_amount bigint CHECK (promised_amount > 0);

-- The customer app. A code or session is only ever for a phone recorded by staff.
CREATE TABLE IF NOT EXISTS customer_codes (
    id         bigint      GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    created_at timestamptz NOT NULL DEFAULT now(),
    phone      text        NOT NULL,
    code_hash  text        NOT NULL,
    expires_at timestamptz NOT NULL,
    attempts   int         NOT NULL DEFAULT 0,
    used       boolean     NOT NULL DEFAULT false
);
CREATE TABLE IF NOT EXISTS customer_sessions (
    token_hash text        PRIMARY KEY,
    phone      text        NOT NULL,
    expires_at timestamptz NOT NULL
);
CREATE TABLE IF NOT EXISTS offer_acceptances (
    offer_id    uuid        PRIMARY KEY REFERENCES offers (id),
    accepted_at timestamptz NOT NULL DEFAULT now()
);
CREATE OR REPLACE TRIGGER offer_acceptances_append_only
    BEFORE UPDATE OR DELETE OR TRUNCATE ON offer_acceptances
    FOR EACH STATEMENT EXECUTE FUNCTION forbid_change();

-- Identity checks by staff. The ID number is kept only as a keyed hash and its last four characters.
CREATE TABLE IF NOT EXISTS identity_checks (
    id             bigint      GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    created_at     timestamptz NOT NULL DEFAULT now(),
    checked_by     text        NOT NULL,
    application_id bigint      NOT NULL,
    outcome        text        NOT NULL CHECK (outcome IN ('verified', 'rejected')),
    document       text        NOT NULL CHECK (document IN ('national_id', 'passport')),
    number_hash    text        NOT NULL,
    number_last4   text        NOT NULL,
    full_name      text        NOT NULL,
    note           text        NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS identity_checks_application ON identity_checks (application_id, id);
CREATE OR REPLACE TRIGGER identity_checks_append_only
    BEFORE UPDATE OR DELETE OR TRUNCATE ON identity_checks
    FOR EACH STATEMENT EXECUTE FUNCTION forbid_change();
CREATE TABLE IF NOT EXISTS phone_confirmations (
    phone        text        PRIMARY KEY,
    confirmed_at timestamptz NOT NULL DEFAULT now(),
    simulated    boolean     NOT NULL
);

-- Staff roles (added after the first accounts, so altered in place).
ALTER TABLE users DROP CONSTRAINT IF EXISTS users_role_check;
ALTER TABLE users ADD CONSTRAINT users_role_check
    CHECK (role IN ('officer', 'finance', 'collections', 'auditor', 'admin'));

-- The running API may switch an account off, never back on.
CREATE OR REPLACE FUNCTION api_may_only_disable() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF current_user = 'creditmind_app' AND NEW.active AND NOT OLD.active THEN
        RAISE EXCEPTION 'accounts are enabled from the command line';
    END IF;
    RETURN NEW;
END $$;
CREATE OR REPLACE TRIGGER users_api_may_only_disable
    BEFORE UPDATE OF active ON users FOR EACH ROW EXECUTE FUNCTION api_may_only_disable();

-- M-PESA. A payment posted for a request names it, so one request can never post twice.
ALTER TABLE payments ADD COLUMN IF NOT EXISTS mpesa_checkout_id text UNIQUE;

CREATE TABLE IF NOT EXISTS mpesa_requests (
    checkout_request_id text        PRIMARY KEY,
    merchant_request_id text        NOT NULL,
    loan_id             uuid        NOT NULL REFERENCES loans (id),
    created_at          timestamptz NOT NULL DEFAULT now(),
    requested_by        text        NOT NULL,
    phone               text        NOT NULL,  -- masked
    amount              bigint      NOT NULL CHECK (amount > 0 AND amount % 100 = 0)
);

CREATE TABLE IF NOT EXISTS mpesa_events (
    id                  bigint      GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    created_at          timestamptz NOT NULL DEFAULT now(),
    checkout_request_id text        NOT NULL REFERENCES mpesa_requests (checkout_request_id),
    source              text        NOT NULL CHECK (source IN ('callback', 'query')),
    result_code         int         NOT NULL,
    result_desc         text        NOT NULL DEFAULT '',
    receipt             text,
    amount              bigint
);

CREATE OR REPLACE TRIGGER mpesa_requests_append_only
    BEFORE UPDATE OR DELETE OR TRUNCATE ON mpesa_requests
    FOR EACH STATEMENT EXECUTE FUNCTION forbid_change();
CREATE OR REPLACE TRIGGER mpesa_events_append_only
    BEFORE UPDATE OR DELETE OR TRUNCATE ON mpesa_events
    FOR EACH STATEMENT EXECUTE FUNCTION forbid_change();

-- Who a customer number belongs to. A change adds a row; the newest one counts.
CREATE TABLE IF NOT EXISTS customer_details (
    id             bigint      GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    created_at     timestamptz NOT NULL DEFAULT now(),
    recorded_by    text        NOT NULL,
    application_id bigint      NOT NULL,
    full_name      text        NOT NULL CHECK (length(trim(full_name)) > 0),
    phone          text        NOT NULL
);
CREATE INDEX IF NOT EXISTS customer_details_latest ON customer_details (application_id, id DESC);

CREATE OR REPLACE TRIGGER customer_details_append_only
    BEFORE UPDATE OR DELETE OR TRUNCATE ON customer_details
    FOR EACH STATEMENT EXECUTE FUNCTION forbid_change();

-- Questions to the assistant, saved before they are asked, and what came back.
CREATE TABLE IF NOT EXISTS assistant_questions (
    id             bigint      GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    created_at     timestamptz NOT NULL DEFAULT now(),
    asked_by       text        NOT NULL,
    application_id bigint,
    assessment_id  uuid,
    question       text        NOT NULL
);
CREATE INDEX IF NOT EXISTS assistant_questions_recent ON assistant_questions (created_at);
CREATE TABLE IF NOT EXISTS assistant_answers (
    question_id    bigint      PRIMARY KEY REFERENCES assistant_questions (id),
    created_at     timestamptz NOT NULL DEFAULT now(),
    model          text        NOT NULL,
    answer         text        NOT NULL
);

CREATE OR REPLACE TRIGGER assistant_questions_append_only
    BEFORE UPDATE OR DELETE OR TRUNCATE ON assistant_questions
    FOR EACH STATEMENT EXECUTE FUNCTION forbid_change();
CREATE OR REPLACE TRIGGER assistant_answers_append_only
    BEFORE UPDATE OR DELETE OR TRUNCATE ON assistant_answers
    FOR EACH STATEMENT EXECUTE FUNCTION forbid_change();
