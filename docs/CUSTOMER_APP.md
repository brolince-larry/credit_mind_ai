# Customer app

A web page sized for phones, at `/portal.html`. It is **off** unless `CREDITMIND_SMS` is set.

## Try it

1. In the terminal that starts the API, set the simulators, then start the API:

```powershell
$env:CREDITMIND_SMS = "simulator"
$env:CREDITMIND_MPESA = "simulator"
```

2. As a loan officer, record a name and phone on a customer's page.
3. Open http://127.0.0.1:5173/portal.html, enter that phone, and read the code from the API's terminal
   (`SIMULATED SMS to ...`).

An existing database needs the new tables: run `python scripts/init_database.py` as its owner.

## What a customer can do

See their loans, schedule and payments; pay by M-PESA; see open offers and accept one; see the products.
Accepting records the customer's wish. Money still moves only when a finance officer records the signed
agreement and disbursement.

## How access is limited

- Only a phone that staff recorded can sign in. The reply is the same for unknown numbers.
- Codes work once, for 5 minutes, with 5 tries; at most 3 in 15 minutes and 10 a day per phone.
- Sessions last 30 minutes. They use their own cookie, which staff pages do not accept.
- Correcting a customer's phone ends access from the old number at once.
- A phone recorded under different names cannot sign in.
- M-PESA prompts go only to the phone that signed in.

## Before real customers

- Connect a real SMS provider. The simulator writes codes to the server log, so it must not be used with real people.
- Staff can record any phone on a customer, so decide how a phone is verified as the customer's own.
- Have the sign-in reviewed and tested by someone independent.
