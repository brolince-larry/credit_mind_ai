# M-PESA repayments

Finance sends a payment request (STK push) from a loan. The customer enters their PIN on their own phone, and
the payment is posted once M-PESA confirms it. The system never sees or stores a PIN.

**Tested only with the built-in simulator, never against Safaricom.** Check the request and response fields
against the [Daraja portal](https://developer.safaricom.co.ke/) before relying on them.

## When a payment is posted

Safaricom's confirmations are not signed, so one on its own posts nothing. All of these must hold:

1. It arrives at the secret callback address.
2. It names a request this system made.
3. The amount equals the amount requested.
4. M-PESA, asked directly, says the request succeeded.

One request can post only once. If M-PESA cannot yet confirm, the request shows **Not yet confirmed**; press
**Check** later. **Needs attention** means money may have moved but was not posted: look it up on the M-PESA
statement and record it by hand.

## Try it with the simulator

```powershell
$env:CREDITMIND_MPESA = "simulator"   # before starting the server
```

Sign in as a finance officer, open a loan, send a request, then choose **Customer pays** or **Customer
cancels**. **Never use the simulator with real records:** it posts payments for money that does not exist.

## Connect to Safaricom

Set these in `.env` (read by containers and by a local server) or as environment variables:

| Variable | Value |
|---|---|
| `CREDITMIND_MPESA` | `sandbox`, later `production` |
| `CREDITMIND_MPESA_KEY`, `_SECRET` | From your Daraja app |
| `CREDITMIND_MPESA_SHORTCODE`, `_PASSKEY` | Your paybill and its passkey |
| `CREDITMIND_MPESA_CALLBACK_URL` | Your public `https://` address |
| `CREDITMIND_MPESA_CALLBACK_TOKEN` | A long random secret, 24 characters or more |

The callback address must be reachable from the internet. Restrict it to Safaricom's published addresses at
your firewall, and keep it out of any proxy logs, because it contains the token.

To check the connection without the dashboard (sandbox only):

```powershell
python scripts/check_mpesa.py 2547XXXXXXXX     # sends a KSh 1 request to that phone
```

## Statement check

On the **Loans** page, choose a CSV with `Receipt No.` and `Paid In` columns (or `reference` and `amount`). It
lists what is missing on either side. Do this daily: it is how a missed or forged confirmation is found.

## Not done

- Paying loans out to customers (B2C).
- Payments a customer makes on their own to the paybill (C2B). Record these by hand or find them with the
  statement check.
- Automatic retries of unconfirmed requests.
- Reversals on the M-PESA side. Reversing here only corrects the books.
