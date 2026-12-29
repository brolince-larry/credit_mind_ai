# Using your own PostgreSQL (Windows, without Docker)

The development database (port 55432) has no password and is for test data. This sets CreditMind up on the
PostgreSQL 17 installed on the computer (port 5432).

## Once

1. Start the server. In PowerShell **run as administrator**:

   ```powershell
   Start-Service postgresql-x64-17
   Set-Service postgresql-x64-17 -StartupType Automatic   # optional: start with Windows
   ```

2. In a normal PowerShell in the project folder:

   ```powershell
   .venv\Scripts\python.exe scripts\setup_database.py
   ```

   It asks for the server's `postgres` password, creates the database and the API's restricted login, writes
   that login to `.env`, and lets you create staff accounts. Make at least one `officer`, `finance`,
   `collections` and `admin`. Money cannot be disbursed by the officer who approved it.

## Every day

```powershell
Remove-Item Env:CREDITMIND_DATABASE_URL -ErrorAction SilentlyContinue  # a set variable overrides .env
$env:CREDITMIND_COOKIE_SECURE = "false"                                # local http only
.venv\Scripts\python.exe -m uvicorn creditmind.api.app:create_default_app --factory --app-dir src --no-access-log
```

In a second terminal: `cd frontend; npm run dev`, then open http://127.0.0.1:5173.

## Checking and backing up

```powershell
.venv\Scripts\python.exe scripts\setup_database.py --check
```

Backups need the owner's address, which is not stored. Typing it this way keeps the password out of your
PowerShell history:

```powershell
$secret = Read-Host "postgres password" -AsSecureString
$plain = [Net.NetworkCredential]::new("", $secret).Password
$env:CREDITMIND_DATABASE_URL = "postgresql://postgres:$([uri]::EscapeDataString($plain))@127.0.0.1:5432/creditmind"
.venv\Scripts\python.exe scripts\backup.py create
.venv\Scripts\python.exe scripts\check_system.py
Remove-Item Env:CREDITMIND_DATABASE_URL
```

`backup.py` needs `CREDITMIND_BACKUP_KEY` in `.env`; see [operations](OPERATIONS.md).

## Do not

- Do not run the tests against this server. They write records that cannot be removed and change the API
  login's password.
- Do not put real customer data in before the items in [deployment](DEPLOYMENT.md#before-real-applicant-data)
  are done. The development setup serves plain http.
