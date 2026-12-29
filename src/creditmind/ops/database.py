"""Setting up a database for real use, and checking the API's login is properly limited."""
from pathlib import Path

import psycopg
from psycopg import errors

from creditmind.storage.postgres import APP_ROLE, PostgresStore

# each must be refused for the API's login; every one runs in a transaction that is rolled back
FORBIDDEN = {
    "change an assessment": "UPDATE assessments SET status = status",
    "delete a payment": "DELETE FROM payments",
    "delete an account": "DELETE FROM users WHERE false",  # asks permission, touches nothing
    "rename an account": "UPDATE users SET username = username WHERE false",
    "change the tables": "CREATE TABLE not_allowed (id int)",
}


def login_problems(url: str) -> list[str]:
    """What is wrong with the login in `url`. Reads only; nothing is left behind."""
    problems = []
    with psycopg.connect(url, autocommit=True, connect_timeout=5) as connection:
        if connection.execute("SELECT current_user").fetchone()[0] != APP_ROLE:
            problems.append(f"The API is not using the restricted login '{APP_ROLE}'.")
        for what, statement in FORBIDDEN.items():
            try:
                with connection.transaction(force_rollback=True):
                    connection.execute(statement)
                problems.append(f"The login can {what}.")
            except errors.InsufficientPrivilege:
                pass
            except errors.RaiseException:  # the audit guard stopped it, but the login was allowed to try
                problems.append(f"The login is allowed to {what}.")
    if not PostgresStore(url).schema_is_current():
        problems.append("The database needs migrating.")
    return problems


def set_env_value(path: Path, name: str, value: str) -> None:
    """Replace or add one NAME=value line, leaving the rest of the file as it was."""
    lines = path.read_text(encoding="utf-8").splitlines() if path.is_file() else []
    kept = [line for line in lines if line.partition("=")[0].strip() != name]
    path.write_text("\n".join([*kept, f"{name}={value}"]) + "\n", encoding="utf-8")
