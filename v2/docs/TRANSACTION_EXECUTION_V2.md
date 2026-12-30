# Transaction Execution V2 — Ledger Foundation

This stage adds a persistent, local execution ledger and transaction-specific,
single-use authorization. It does **not** submit a Tokopedia order or perform
payment. The live marketplace adapter remains separate until its current
browser-observed flow and order-verification signal are validated.

## Sanitized summary input

Create a local JSON file (never commit it) with the final values returned by a
fresh checkout review:

```json
{
  "product_id": "6724267653",
  "variant_product_id": "6724267655",
  "cart_id": "10987171288",
  "quantity": 1,
  "gateway_code": "BCAVA",
  "address_id": "YOUR_SELECTED_ADDRESS_ID",
  "shipping_id": "YOUR_SELECTED_SHIPPING_ID",
  "total": 90400,
  "currency": "IDR"
}
```

Do not include cookies, authorization headers, payment instrument summaries,
pipoData, OTP, PIN, recipient details, phone numbers, or full street addresses.

## CLI

Prepare (idempotent; repeating the same transaction identity returns the
existing execution record):

```powershell
python v2/main.py transaction-prepare --summary-file "C:\path\to\transaction-summary.json"
```

Authorize only the exact execution and total shown by the command:

```powershell
python v2/main.py transaction-authorize EXECUTION_UUID
```

The command asks for the exact phrase interactively. Authorization is
single-use and does not itself submit an order.

Inspect the record:

```powershell
python v2/main.py transaction-status EXECUTION_UUID
```

## State rules

- `PREPARED` → `AUTHORIZED` requires the exact transaction phrase.
- `AUTHORIZED` → `SUBMISSION_UNKNOWN` is written before any future external
  submission attempt.
- `SUBMISSION_UNKNOWN` is never retried automatically. Reconcile the
  marketplace order state first.
- `ORDER_CONFIRMED` is allowed only after an independently verified order ID.
- A verified order is marked `MANUAL_PAYMENT_REQUIRED`; no payment action exists.

The unique idempotency fingerprint covers product/variant, cart, quantity,
address ID, shipping selection, payment gateway, total, and currency. Only a
hash of the address ID is persisted. The ledger stores no session or payment
credentials.

## Next integration stage

Connect the executor to the fresh Playwright browser session and the normal
Tokopedia checkout UI only after the current order-placement control and the
post-submit order-verification signal have been confirmed. Do not infer that a
checkout transaction ID is an order ID. A timeout or lost response remains
`SUBMISSION_UNKNOWN` until the marketplace is checked.


## Current OCC browser handoff

Install Playwright locally:

```powershell
pip install -r v2/requirements.txt
playwright install chromium
```

After the live `auto-order-plan` has prepared a record and the exact
transaction has been authorized:

```powershell
python v2/main.py occ-capture --execution-id EXECUTION_UUID
```

The command uses a persistent local browser profile, opens the Tokopedia
checkout page, and waits for the user to click the checkout action. It observes
`marketplace_checkout_page`, current `update_cart_v2`/`checkout` operations, and
legacy `update_cart_occ_multi`/`one_click_checkout` operations. With an execution
ID, it compares the live browser cart, product/variant, quantity, address hash,
selected courier, payment gateway, and grand total against the authorized ledger.
A mismatch blocks the final checkout mutation. On a matching final mutation,
it moves the authorized execution to `SUBMISSION_UNKNOWN`, captures a sanitized
response, and stops. No cookies or authentication header values are exported.
The user must stop before payment.

After independently verifying the actual order ID in Tokopedia order history:

```powershell
python v2/main.py transaction-confirm-order EXECUTION_UUID --order-id "ORDER_ID" --transaction-id "PAYMENT_TRANSACTION_ID"
```

This command requires a typed phrase matching that execution and order ID.
Only then is the record marked `ORDER_CONFIRMED` with
`MANUAL_PAYMENT_REQUIRED`.

The checkout response's `transaction_id` is a payment/checkout transaction
identifier, not an independently verified order ID. A response with
`success=1` alone is not enough to mark an order confirmed.

## Deliberate execution boundary

The legacy root `main.py` OCC implementation contains a ten-concurrent-request
loop around `one_click_checkout` and a separate payment redirect POST. Those
behaviors are not copied into V2. The current V2 flow uses one user-operated
browser checkout action, no mutation replay, no parallel submission, no blind
retry, and no automated payment. The final click remains user-operated because
the currently observed checkout mutation/response has not yet been proven to
be the independent order-placement and order-verification contract.
