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
