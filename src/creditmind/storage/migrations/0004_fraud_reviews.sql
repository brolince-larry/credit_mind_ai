-- What a person concluded about a warning flag. Flags are worked out from other records; only the
-- conclusions are stored, and the newest one for a flag counts.
CREATE TABLE fraud_reviews (
    id              bigint      GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    created_at      timestamptz NOT NULL DEFAULT now(),
    flag_key        text        NOT NULL,
    application_ids bigint[]    NOT NULL,
    reviewed_by     text        NOT NULL,
    verdict         text        NOT NULL CHECK (verdict IN ('confirmed', 'dismissed')),
    note            text        NOT NULL CHECK (length(trim(note)) > 0)
);
CREATE INDEX fraud_reviews_latest ON fraud_reviews (flag_key, id DESC);

CREATE TRIGGER fraud_reviews_append_only
    BEFORE UPDATE OR DELETE OR TRUNCATE ON fraud_reviews
    FOR EACH STATEMENT EXECUTE FUNCTION forbid_change();
