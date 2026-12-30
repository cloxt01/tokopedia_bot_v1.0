# Checkout Engine V2 — V1 Audit and Architecture

## Purpose

This document records the V1 checkout-flow audit and defines a safer, maintainable V2 direction for CLI-first flash-sale preparation.

V2 must reuse the existing product catalog, PDP metadata, price checker, stock checker, variant inspection, cookie/session diagnostics, and SQLite storage. Do not duplicate these capabilities.

## V1 audit findings

Audited source: `main.py` on branch `feature/v2-readiness`.

### Existing V1 flow

1. Select a persistent browser profile.
2. Launch Playwright and open the marketplace direct-checkout page.
3. Inspect whether the browser session is still usable.
4. Read browser cookies and local address/cart JSON files.
5. Read cart, address, shipping, payment, and checkout information.
6. Run several OCC-related GraphQL operations and parse their responses.
7. Handle the checkout-page interaction and response path.
8. Close browser, local server, and supporting connections.

### Legacy implementation concerns

- `main.py` mixes browser lifecycle, session handling, cart preparation, shipping, payment, timing, networking, and result handling.
- Cart and address state are stored in separate JSON files without a versioned schema or strong cross-validation.
- Several values are initialized to zero and later populated from response data; missing response fields can therefore be confused with valid zero values.
- Request/response parsing relies on deeply nested array and dictionary indexes.
- Error handling is broad and sometimes suppresses useful diagnostics.
- The legacy flow includes high-concurrency polling, request interception, custom timing logic, and an SSH/SOCKS proxy setup. These mechanisms are not copied into V2.
- The legacy checkout code is not a stable contract for current marketplace APIs. Its query shapes and browser selectors may become stale.

## V2 architecture

V2 remains CLI-first and separates read-only preparation from any purchase action.

```text
v2/
  session/
    cookie_manager.py
    session_checker.py
    account_checker.py
  product/
    catalog.py
    marketplace_probe.py
    price_checker.py
    stock_checker.py
    variants.py
    priority.py
  checkout/
    profile.py
    cart_inspector.py
    address_validator.py
    preparation.py
    confirmation.py
    result.py
    history.py
  data/
    products.sqlite3
```

The checkout directory is a target structure, not a claim that these files already exist.

### Module responsibilities

- **profile**: load and validate a locally selected profile without printing or logging secrets.
- **cart_inspector**: inspect cart identity, product/child-product ID, selected variant, quantity, and cart status. Missing fields remain unknown.
- **address_validator**: validate that a selected saved address is present and internally complete. Do not print full recipient, phone, or street details.
- **preparation**: combine catalog identity, latest PDP observation, price/stock observations, variant identity, cart state, address readiness, and session diagnostics into one report.
- **confirmation**: require an explicit user confirmation before any user-visible purchase step. Do not bypass CAPTCHA, queues, rate limits, or marketplace safeguards.
- **result**: normalize only an explicitly observed marketplace result. A timeout or ambiguous response is not success.
- **history**: append a local audit record with timestamps, product/variant identifiers, status, and sanitized diagnostics.

## CLI design

Initial read-only preparation command:

```powershell
python v2/main.py checkout-ready 2 --file "C:\path\to\cookie.txt"
```

Expected report sections:

- Product identity and marketplace ID match
- Selected variant / child product identity
- Latest price observation and timestamp
- Latest stock observation and timestamp
- Cookie/session diagnostics (authentication must not be inferred from public PDP success)
- Cart readiness
- Address readiness (masked)
- Blocking issues and warnings
- Overall readiness: READY / NOT_READY / UNKNOWN

A READY report is only a preparation result. It is not a guarantee that the item remains available or that checkout will succeed.

## Data and safety rules

1. Reuse the existing SQLite catalog and product snapshots; do not create a second product database.
2. Never store raw cookie values, authorization headers, payment credentials, or full address/phone details in logs or checkout history.
3. Treat PDP stock and price as time-stamped observations, not checkout guarantees.
4. Reject product ID or child-product ID mismatches.
5. Never convert missing, stale, or ambiguous data into a successful readiness result.
6. Use normal marketplace user flows and respect rate limits, queues, CAPTCHA, and other access controls.
7. Do not implement high-frequency parallel request races, queue bypass, CAPTCHA bypass, or proxy rotation.
8. Any purchase action must be explicit, user-confirmed, and use a single well-defined attempt. A timeout is UNKNOWN until independently reconciled.
9. Keep checkout preparation tests fully offline with fixtures; do not place real orders in unit tests.

## Implementation sequence

1. Define normalized profile/cart/address data contracts from sanitized V1 examples.
2. Implement profile and cart inspection with schema validation.
3. Implement address readiness with privacy-safe output.
4. Implement checkout preparation by consuming existing V2 product/session services.
5. Add offline unit tests for missing fields, stale snapshots, identity mismatch, unknown stock, and incomplete profiles.
6. Add result normalization and SQLite history after the preparation contract is stable.
7. Only then evaluate a user-confirmed interaction layer that respects marketplace safeguards.

## Current status

- V1 source audit: initial pass completed.
- V2 checkout implementation: not started.
- No checkout or purchase request is made by this audit.
- Existing Price Checker V2 and Stock Checker V2 remain read-only.
