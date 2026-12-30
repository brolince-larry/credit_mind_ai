-- An attempt to verify an ID number already verified for someone else is refused, and kept here.
CREATE TABLE refused_id_checks (
    id                   bigint      GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    created_at           timestamptz NOT NULL DEFAULT now(),
    checked_by           text        NOT NULL,
    application_id       bigint      NOT NULL,
    other_application_id bigint      NOT NULL
);

CREATE TRIGGER refused_id_checks_append_only
    BEFORE UPDATE OR DELETE OR TRUNCATE ON refused_id_checks
    FOR EACH STATEMENT EXECUTE FUNCTION forbid_change();
