# Running CreditMind

## Database changes

The schema lives in [numbered files](../src/creditmind/storage/migrations). `scripts/init_database.py` applies
the ones a database does not have yet, each completely or not at all, and records them in
`schema_migrations`. Docker runs it on every start.

To change the schema, add `0002_what_it_does.sql` and, if the API must reach a new table, a line in `GRANTS`
in [postgres.py](../src/creditmind/storage/postgres.py). Never edit an applied file: its checksum is stored
and the run stops. There are no automatic downgrades; to go back, restore the backup taken before the change.

## Backups

Set `CREDITMIND_BACKUP_KEY` in `.env` to 32 or more random characters:

```powershell
python -c "import secrets; print(secrets.token_hex(24))"
```

**Keep a copy of the key away from the server.** Without it no backup can be read.

| Task | With Docker | Without Docker |
|---|---|---|
| Daily backups and alerts | `docker compose --profile backup up -d --build` | `python scripts/backup.py schedule` |
| One backup now | `docker compose --profile backup run --rm backup python scripts/backup.py create` | `python scripts/backup.py create` |
| Check the newest restores | `... backup python scripts/backup.py verify` | `python scripts/backup.py verify` |

Without Docker, set `CREDITMIND_DATABASE_URL` to the owner's login first. Files go to `backups/`, or
`CREDITMIND_BACKUP_DIR`.

Every new backup is restored into a temporary database, compared row for row, and dropped. Only then are
backups older than the newest 14 deleted.

**Copy backups to another machine.** A backup on the same disk as the database does not survive that disk:

```
docker compose --profile backup cp backup:/backups ./backups
```

### Restoring

Restore goes into a new, empty database, never over a working one.

1. Create an empty database, for example `createdb -U postgres creditmind_restored`.
2. Set `CREDITMIND_RESTORE_URL` to it and run `python scripts/backup.py restore backups/FILE.cmbk`.
3. Set `CREDITMIND_DATABASE_URL` to it and run `python scripts/init_database.py`, with
   `CREDITMIND_APP_DB_PASSWORD` set, so the API's restricted login gets its permissions.
4. Point the API at the restored database.

Data erased with `purge_data.py` is still in backups taken before the erasure.

## Health and alerts

| Address or command | Answers |
|---|---|
| `GET /health` | Is the process running? |
| `GET /ready` | Does the database answer, and is it migrated? |
| `python scripts/check_system.py` | Is anything wrong? Exit code 1 if so |

The check reports: database unreadable or not migrated, no backup or one older than 26 hours, under 1 GB free
for backups, locked accounts, 20 or more failed sign-ins in an hour, and M-PESA requests unanswered for an
hour. Alerts hold counts only.

The Docker backup service runs these checks once a day. For faster notice, run `check_system.py` every few
minutes from Task Scheduler or cron. Set `CREDITMIND_ALERT_WEBHOOK` to an `https://` address to receive the
alerts as `{"text": "..."}`; otherwise they only appear in the output. Something outside the server should
also call `/health`, since a stopped server cannot report itself.

## Logs

One JSON object per line: `docker compose logs -f api`. Each response carries `X-Request-ID`, and a failed
request shows it to the user, so their report leads to the right lines.

Logs name the route pattern, not the address requested, and record the type and place of a crash, not its
message. When running without Docker, add `--no-access-log` to the `uvicorn` command, or its own log will
also print real addresses. The SMS **simulator** still writes sign-in codes to the log.

## Dependencies

CI fails on a known vulnerability in the Python or dashboard packages. Two are ignored, with reasons in
[ci.yml](../.github/workflows/ci.yml); remove them when fixed versions appear. Dependabot proposes updates
monthly. Container base images are updated by Dependabot but not scanned.

## Not done

- Metrics and graphs over time.
- Point-in-time recovery: a failure loses what happened since the last backup.
- Automatic copying of backups off the server.
- Rotating the backup key: old files still need the old key.
- Backups and the container images have not been run under Docker on a real server.
