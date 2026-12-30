# Deployment

Three containers: PostgreSQL, the API, and Caddy, which serves the dashboard over HTTPS and passes
`/v1` to the API. Only Caddy is reachable from outside.

## First start

You need Docker, and a trained model in `models/` (see the [README](../README.md)).

```powershell
Copy-Item .env.example .env        # then fill in the two passwords
docker compose up -d --build
docker compose run --rm init python scripts/manage_users.py add yourname
```

Open https://localhost. The browser warns about the certificate, because Caddy issued it itself.

## Accounts

```powershell
docker compose run --rm init python scripts/manage_users.py add NAME --role auditor
docker compose run --rm init python scripts/manage_users.py reset-password NAME
docker compose run --rm init python scripts/manage_users.py disable NAME
docker compose run --rm init python scripts/manage_users.py list
```

Each account has one role:

| Role | Can see lending data | Can do |
|---|---|---|
| `officer` | Yes | Assess, decide, make offers, handle applicant requests |
| `finance` | Yes | Disburse accepted offers, record and reverse payments |
| `collections` | Yes | Record contact, promises to pay and disputes |
| `auditor` | Yes | Read lending records; record the review of a fraud flag |
| `admin` | No | Create, delete and disable staff accounts, change roles, see each person's figures and history |

`set-role NAME --role ROLE` changes a role and signs the person out. Whoever approved or offered a loan cannot
disburse it, and whoever recorded a payment cannot reverse it, so money work needs at least an officer and two
finance accounts. API keys take a role as `name@finance:key`.

An administrator manages accounts under **User management**. Someone added there must choose their own password at
first sign-in. Deleting an account closes it for good; its name is kept and never reused, so past work stays
attributable. Enabling a disabled account is still done from the command line. An administrator cannot see
customers, but can create an account for another role and sign in with it before its owner does: review the
`account_created_as_…` rows in `auth_events`.

Five failed attempts lock an account for 15
minutes (`enable NAME` unlocks it).
Every staff account must set up two-step sign-in, with an authenticator app, before anything else opens. To
switch that off for local development, set `CREDITMIND_REQUIRE_TWO_STEP=false`. API keys are not covered, so
give them only to scripts. Passwords are changed under **Account security**. If someone
loses both their phone and recovery codes, run `manage_users.py reset-two-step NAME`. Sign-in is limited
to 10 attempts a minute, and all API calls to 300 a minute, per client address. Sessions end after 30 idle minutes or 8 hours. Sign-ins, failures
and account changes are recorded in the `auth_events` table.

## Check it

```powershell
docker compose cp web:/data/caddy/pki/authorities/local/root.crt artifacts/caddy-root.crt
$env:CREDITMIND_URL = "https://localhost"
$env:CREDITMIND_CA_CERT = "artifacts/caddy-root.crt"
$env:CREDITMIND_USER = "yourname"
$env:CREDITMIND_PASSWORD = "the password you chose"
python scripts/make_example_request.py 100002
python scripts/smoke_test_api.py
```

The check writes test assessments to the audit trail, which cannot be removed. Run it before real use.

## Serving other computers

Set `CREDITMIND_HOSTNAME` to a domain that points at the server and `BIND_ADDRESS=0.0.0.0`. With ports
80 and 443 open to the internet, Caddy gets a trusted certificate automatically.

## Operating

| Task | Command |
|---|---|
| Logs | `docker compose logs -f api` |
| Stop, keeping data | `docker compose down` |
| Update | `git pull`, then `docker compose up -d --build` |
| Daily backups and alerts | `docker compose --profile backup up -d --build` ([operations](OPERATIONS.md)) |

`docker compose down -v` **deletes the database, including the audit trail, and the backups kept beside
it.** Copy backups to another machine.

## Before real applicant data

This setup is a sound starting point, not a finished production system. Still needed: single sign-on, encrypted disks,
off-server copies of backups, a data retention policy, and an independent security review.
