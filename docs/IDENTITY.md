# Identity checks

A loan officer records the check on the customer's page after seeing the original national ID or passport
with the person present. There is no automated document or face matching; that needs a verification provider.

**Disbursement is refused until the ID is verified.** Set `CREDITMIND_REQUIRE_ID=false` to switch the rule off.

## Set up

Set `CREDITMIND_ID_KEY` to a long random secret (in `.env`, or the environment):

```powershell
python -c "import secrets; print(secrets.token_urlsafe(32))"
```

An existing database needs the new tables: run `python scripts/init_database.py` as its owner.

## What is kept

- The document type, its last four characters, who checked it and when.
- A keyed hash of the number, so one ID cannot be verified for two customers. Without the key the number
  cannot practically be recovered; with both the key and the database it can be guessed, so keep them apart.
- No images.

Changing a customer's name undoes the verification until the ID is checked again. Erasing a customer
removes these records.

## Phones

A phone shows as confirmed once its owner has signed in to the customer app with a one-time code.
With the SMS simulator this proves nothing, and the page says so.
