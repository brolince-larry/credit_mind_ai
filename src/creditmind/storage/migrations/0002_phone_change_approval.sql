-- A change of phone number decides who can open a customer's loans, so a second person approves it.
CREATE TABLE phone_change_requests (
    id             bigint      GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    created_at     timestamptz NOT NULL DEFAULT now(),
    application_id bigint      NOT NULL,
    requested_by   text        NOT NULL,
    full_name      text        NOT NULL,
    old_phone      text,       -- null when the customer had none
    phone          text        NOT NULL
);
CREATE INDEX phone_change_requests_latest ON phone_change_requests (application_id, id DESC);

CREATE TABLE phone_change_answers (
    request_id  bigint      PRIMARY KEY REFERENCES phone_change_requests (id),  -- answered once
    created_at  timestamptz NOT NULL DEFAULT now(),
    answered_by text        NOT NULL,
    approved    boolean     NOT NULL
);

CREATE TRIGGER phone_change_requests_append_only
    BEFORE UPDATE OR DELETE OR TRUNCATE ON phone_change_requests
    FOR EACH STATEMENT EXECUTE FUNCTION forbid_change();
CREATE TRIGGER phone_change_answers_append_only
    BEFORE UPDATE OR DELETE OR TRUNCATE ON phone_change_answers
    FOR EACH STATEMENT EXECUTE FUNCTION forbid_change();
