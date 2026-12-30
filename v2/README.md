# V2 readiness and CLI prototype

V2 CLI-first. Cookie inspection includes a read-only Tokopedia PDP GraphQL API probe. The probe forwards a manually supplied local cookie file only to Tokopedia's GraphQL host and never prints cookie values.

From repository root (Python 3.9+):

    python v2/main.py
    python v2/main.py init
    python v2/main.py cookie-check --file "C:/path/to/cookie.txt"
    python v2/main.py session-check --file "C:/path/to/cookie.txt"
    python v2/main.py cookie-api-check --file "C:/path/to/cookie.txt" --url "https://www.tokopedia.com/shop/product"
    python v2/main.py product-url "https://www.tokopedia.com/shop/product"
    python -m unittest discover -s v2 -p "test_*.py"

## Cookie API probe

The probe sends a read-only `PDPGetLayoutQuery` request to `https://gql.tokopedia.com/graphql/PDPGetLayoutQuery`, using the shop and product slugs parsed from the URL. It does not call add-to-cart, checkout, payment, or any mutation.

Possible outcomes:
- `API_OK`: the endpoint returned HTTP 200.
- `PRODUCT_DATA_RECEIVED`: the response contained a product ID.
- `REQUEST_REJECTED`: the API rejected the request (for example HTTP 403/429).
- `TIMEOUT` / `NETWORK_ERROR`: no usable response was received.
- `authentication=UNVERIFIED`: always retained unless a dedicated, reliable account identity check is implemented.

Important: PDP data may be public. A successful product response proves API reachability and that the query was served; it does **not** prove that the supplied cookie belongs to a logged-in account or is valid for authenticated actions. Do not interpret HTTP 200 as authenticated.

Cookie formats supported: Cookie request header, Playwright-style JSON cookie list, and JSON object containing a cookies list. Cookie entries are forwarded only when their domain is `tokopedia.com` or a subdomain of it. Do not paste cookie contents into chat, logs, screenshots, or Git.

## Product catalog

`product-init` remains a manual local catalog utility. Product name, price, variants, and availability are manually entered; they are not fetched or verified by the marketplace API. SQLite file: `v2/data/products.sqlite3`.

No browser automation, anti-bot bypass, checkout, or payment is implemented by this probe. V1 and its checkout code remain unchanged.


## Read-only product metadata

The `cookie-api-check` command now requests the PDP product, shop, category, price, stock, and variant fields supported by the repository's existing V1 PDP query shape. V2 normalizes only fields actually returned by the response. Missing values remain `NOT_RETURNED` or `UNKNOWN`; the CLI does not invent a price or stock status.

Example:

    python v2/main.py cookie-api-check --file "C:/path/to/cookie.txt" --url "https://www.tokopedia.com/shop/product"

The metadata report is a timestamped snapshot from `TOKOPEDIA_PDP_READ_ONLY`. It is not a guarantee of future availability or checkout price. Authentication remains `UNVERIFIED`.


### Product Manager CLI

The local SQLite catalog supports create, list, detail, update, and remove operations. Product facts entered through `product-init` are manual records; they are not automatically verified by the PDP checker.

    python v2/main.py product-init "https://www.tokopedia.com/shop/product" --name "Nama Produk" --price 22000 --availability unknown
    python v2/main.py product-list
    python v2/main.py product-show 1
    python v2/main.py product-update 1 --name "Nama Baru" --price 25000
    python v2/main.py product-update 1 --variant Hitam --variant Biru
    python v2/main.py product-update 1 --clear-variants
    python v2/main.py product-remove 1

`product-remove` asks for confirmation unless `--yes` is supplied. Product IDs are local SQLite IDs, not Tokopedia product IDs. The catalog database is ignored by Git and remains on the local machine.

 
### Refresh a catalog product from PDP

Use `product-check` to fetch the registered product URL with the read-only PDP query and persist the returned snapshot:

    python v2/main.py product-check 1 --file "C:/path/to/cookie.txt"
    python v2/main.py product-show 1

The command updates product name and price only when returned, stores marketplace ID, shop, category, currency, raw stock display, rating, reviews, sold label, data status, and verification timestamp. It stores the normalized PDP payload as a local snapshot. Availability is mapped to a catalog status only when the PDP parser can establish it; otherwise it remains `unknown`.

Manual catalog edits reset the current PDP snapshot markers so the record does not present old marketplace data as the source of manually changed fields. A failed API request does not modify the catalog. PDP checks are read-only; they do not add to cart or place orders.


### Inspect saved product variants

After a successful `product-check`, inspect only the variant data returned by the saved PDP snapshot:

    python v2/main.py product-variants 1

The report separates manually entered catalog variants from PDP-returned groups, options, child products, and stock fields. Missing fields remain `NOT_RETURNED`; this command makes no network request.


### Variant-aware change detection

Every successful `product-check` stores the normalized PDP payload in the append-only snapshot history, including any returned variant child products. `product-changes` compares the two newest snapshots at both product and variant level:

- Variant presence (added or removed child product)
- Variant price
- Variant stock value
- Variant `isBuyable` flag when returned by PDP

Variant comparisons use the Tokopedia child product ID when available. Missing variant fields are not inferred. Stock and buyability are observations returned by PDP at capture time, not a guarantee of future sellable inventory. Older snapshots without variant metadata remain valid and simply do not contribute variant comparisons.


### Price Checker V2 (CLI)

Refresh a catalog product from the read-only PDP endpoint, save the returned snapshot, and compare its PDP product price with the previous snapshot:

    python v2/main.py price-check 1 --file "C:/path/to/cookie.txt"

Possible statuses:
- `BASELINE_SAVED`: first usable PDP price recorded, with no prior PDP price baseline.
- `PRICE_UP` / `PRICE_DOWN`: numeric price movement in the same currency.
- `NO_CHANGE`: same numeric price and currency.
- `CURRENCY_CHANGED`: currency differs; no amount delta is calculated.
- `DATA_UNAVAILABLE`: PDP did not return a valid numeric price.

The checker verifies the returned marketplace product ID against the catalog ID when one is already known. Failed requests and product-ID mismatches do not update the catalog. It uses the PDP product price only; it does not reuse V1 cart `total_product_price`, shipping, address, payment, or checkout fields. A successful check is a read-only observation, not a checkout quote.


### Stock Checker V2 (CLI)

Refresh the registered product through the read-only PDP query, save the snapshot, and compare product and variant stock against the previous capture:

    python v2/main.py stock-check 1 --file "C:/path/to/cookie.txt"

Possible outcomes:
- `BASELINE_SAVED`: first usable stock observation.
- `STOCK_UP` / `STOCK_DOWN`: numeric stock quantity increased or decreased.
- `OUT_OF_STOCK`: a previously available product or variant is now reported at zero / not buyable.
- `BACK_IN_STOCK`: a previously unavailable product or variant is reported available again.
- `NO_CHANGE`: no stock movement was detected.
- `DATA_UNAVAILABLE`: PDP did not return usable stock information.

Variant comparisons use the child product ID when available. Unknown or missing stock is not treated as zero and does not create a stock movement. The command verifies marketplace product identity before saving and makes no cart, checkout, or purchase request. Stock is a timestamped PDP observation, not a guarantee of checkout availability.



### OCC browser capture and manual-payment transaction preparation

Install the optional Playwright dependency and Chromium browser:

```powershell
pip install -r v2/requirements.txt
playwright install chromium
```

Start the capture observer:

```powershell
python v2/main.py occ-capture
```

The first run opens a dedicated persistent browser profile under
`v2/data/occ_browser_profile`. Sign in to Tokopedia in that browser yourself.
On later runs, the browser profile remains local and can reuse its login session.
Navigate to checkout and manually perform the checkout-page action you intend
to observe. The capture tool records `marketplace_checkout_page`, `update_cart_v2`, and
`checkout` request/response metadata (plus legacy OCC operations), then closes
the browser after the final checkout response or timeout.

The capture does not export cookies, `x-auth-*` values, authorization headers,
payment instrument summaries, PIPO data, signatures, phone/email, or address
coordinates. It records whether sensitive headers were present, not their
values. The browser profile and capture output are excluded by `v2/.gitignore`.
Never commit the browser profile or local capture output.

**Important:** the observed `checkout` mutation can create a payment transaction
and return a `transaction_id`/payment redirect. It is not a harmless header
probe. The capture command never clicks the page button itself; the user must
operate the browser. It observes both the current `update_cart_v2`/`checkout`
operations and the legacy `update_cart_occ_multi`/`one_click_checkout` pair.
When `--execution-id` is supplied, the live browser checkout must match the
prepared cart, product/variant, quantity, address hash, selected courier,
payment gateway, and grand total. A mismatch blocks the final checkout mutation.
A `transaction_id` is not treated as an order ID and is not proof that an order
has been recorded. Stop before payment; OTP, PIN, and security confirmation
remain manual.

### Live auto-order review and transaction authorization

`auto-order-plan` now refreshes the registered PDP, checks the authenticated
account, fetches the current checkout page again, refreshes the checkout cost
snapshot, evaluates the configured caps/freshness rules, and prepares a
persistent execution record only if every check passes:

```powershell
python v2/main.py auto-order-plan 2 `
  --file "C:/path/to/cookie.txt" `
  --policy-file "C:/path/to/auto_order_policy.json" `
  --address-file "C:/path/to/AddressProfile.json"
```

The checkout-captured address is preferred; `--address-file` is only a fallback.
The policy must define `max_product_price`, `max_total`, `max_quantity`, and
`max_evidence_age_seconds`. If the review passes, V2 prints a unique execution
ID and transaction-specific confirmation phrase. Authorize that exact record
interactively:

```powershell
python v2/main.py transaction-authorize EXECUTION_UUID
python v2/main.py occ-capture --execution-id EXECUTION_UUID
python v2/main.py transaction-status EXECUTION_UUID
```

Authorization is a transaction-specific approval. Run `occ-capture --execution-id`
after authorization; the tool opens the persistent browser and waits for you
to click the final checkout control yourself. When it observes the checkout
mutation, the ledger changes to `SUBMISSION_UNKNOWN` before the response is
processed. The tool stops after the response; do not complete payment.

After independently locating the order in Tokopedia order history, record its
actual order ID (not the checkout transaction ID):

```powershell
python v2/main.py transaction-confirm-order EXECUTION_UUID --order-id "ORDER_ID" --transaction-id "PAYMENT_TRANSACTION_ID"
```

The command requires typing a transaction-specific confirmation phrase.
Successful verification changes the ledger to `ORDER_CONFIRMED` and
`MANUAL_PAYMENT_REQUIRED`. The user completes payment manually in Tokopedia.
The current release deliberately does not replay GraphQL mutations, automate
the final page click, or perform payment. If the checkout request times out or
the response is missing, the record remains `SUBMISSION_UNKNOWN`; verify
Tokopedia order history before taking any further action. Never retry blindly.

Offline tests:

```powershell
python -m unittest v2.test_transaction_executor -v
python -m unittest v2.test_occ_browser_capture -v
python -m unittest discover -s v2 -p "test_*.py" -v
```

### Add to Cart V2 (explicit CLI action)

Add a catalog product to the authenticated account's marketplace cart using the saved product URL and the V1-compatible `AddressProfile.json`. This is a user-invoked cart mutation; it does not submit an order or make a payment.

```powershell
python v2/main.py add-to-cart 2 `
  --file "C:/path/to/cookie.txt" `
  --address-file "C:/path/to/AddressProfile.json" `
  --quantity 1
```

For a PDP-verified child variant, pass its child product ID explicitly:

```powershell
python v2/main.py add-to-cart 2 `
  --file "C:/path/to/cookie.txt" `
  --address-file "C:/path/to/AddressProfile.json" `
  --variant-product-id "CHILD_PRODUCT_ID" `
  --quantity 1
```

The command requires:
- A catalog product with a saved Tokopedia product URL.
- A readable cookie file and account API confirmation that the account is authenticated.
- A valid address profile containing `address_id`, `district_id`, `city_id`, `postal_code`, `latitude`, and `longitude`.
- A fresh PDP session, shop ID, and nearest warehouse returned by the marketplace.

The command checks PDP product identity against the catalog and validates any requested child variant. After sending the Add to Cart mutation, V2 performs a separate read-only `marketplace_checkout_page` request. The checkout response is matched against the requested marketplace product ID; cart ID, actual quantity, shop ID, and warehouse ID are taken from that verified cart row. A mutation message alone is not treated as proof of success.

Only checkout-page-verified cart data is written to the local SQLite `cart_records` table. The table records `verification_status=VERIFIED` and `verified_at`; existing rows from the earlier mutation-only implementation are migrated as `UNVERIFIED` and are not used by checkout readiness. The full checkout response is not stored, so address and phone details are not copied into the database.

If the mutation may have been sent but checkout verification fails, do not repeat `add-to-cart` immediately. Check the marketplace cart first or use the read-only sync command below.

To import an item that is already in the marketplace cart without sending another mutation:

```powershell
python v2/main.py cart-sync 2 `
  --file "C:/path/to/cookie.txt" `
  --address-file "C:/path/to/AddressProfile.json"
```

`cart-sync` reads the checkout page and persists a matching product only; it never calls AddToCart mutation.

### Checkout Preparation V2 (CLI)

Checkout readiness now reads the newest successful cart record directly from SQLite; no V1 `cart_details.json` file is required.

```powershell
python v2/main.py checkout-ready 2 `
  --file "C:/path/to/cookie.txt" `
  --address-file "C:/path/to/AddressProfile.json"
```

It checks the latest PDP observation, cookie readability, authenticated account status, database-backed cart identifiers, and address completeness. It does not submit an order, select payment, or pay. Readiness is a point-in-time report, not a guarantee of stock or checkout success.

Offline tests:

```powershell
python -m unittest v2.test_checkout_preparation -v
python -m unittest discover -s v2 -p "test_*.py" -v
```

No purchase action is implemented in this module.
