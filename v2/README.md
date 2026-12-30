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


### Checkout Preparation V2 (CLI, read-only)

The first checkout module combines existing catalog/PDP observations with local cart and address profile files. It does not add items to a cart, change shipping/payment selections, submit an order, or make checkout mutations.

Run from the repository root:

```powershell
python v2/main.py checkout-ready 2 `
  --file "C:/path/to/cookie.txt" `
  --cart-file "C:/path/to/cart_details.json" `
  --address-file "C:/path/to/AddressProfile.json"
```

The command:
- Reads the existing local catalog and newest PDP snapshot.
- Checks local cookie-file readability and calls the existing read-only account authentication check.
- Validates the cart profile fields (`cart_id`, `product_id`, `quantity`, `shop_id`, `warehouse_id`) and ensures its product ID matches the catalog product or a PDP-verified child variant.
- Validates address profile completeness and coordinate ranges without printing recipient, street, or phone details.
- Reports missing, stale-to-be-reviewed, or unknown evidence conservatively; no missing value is inferred.
- Returns exit code 0 only when all current checks are READY; otherwise returns 2.

Authentication must be confirmed by the account endpoint. A successful public PDP response or a readable cookie file alone is not proof of login. Product price and stock are point-in-time PDP observations and do not guarantee checkout availability.

The command requires explicit local cart and address file paths because V1 profile locations vary by browser profile. It never prints cookie values or private address contents.

Offline tests:

```powershell
python -m unittest v2.test_checkout_preparation -v
python -m unittest discover -s v2 -p "test_*.py" -v
```

No purchase action is implemented in this module.
