# tokopedia_bot_v1.0

`tokopedia_bot_v1.0` adalah versi pertama dari bot Tokopedia yang dirancang untuk memudahkan pengguna dalam melakukan pembelian produk dan memantau status pesanan. Versi ini mencakup berbagai pembaruan dan perbaikan untuk meningkatkan kinerja serta stabilitas aplikasi.

## Fitur Utama

- **Pembelian Satu Klik**: Lakukan pembelian produk hanya dengan satu klik.
- **Pemantauan Status Pesanan**: Pantau status pesanan secara real-time.
- **Pembaruan Algoritma Penawaran**: Algoritma yang diperbarui untuk memberikan penawaran produk yang lebih akurat dan relevan.

## Instalasi

Untuk menginstal dan menjalankan `tokopedia_bot_v1.0`, ikuti langkah-langkah berikut:

1. Clone repo ini ke dalam komputer Anda:

    ```bash
    git clone https://github.com/cloxt01/tokopedia_bot_v1.0.git
    ```

2. Masuk ke direktori repo:

    ```bash
    cd tokopedia_bot_v1.0
    ```

3. Install dependencies menggunakan pip:

    ```bash
    pip install -r requirements.txt
    ```

4. Install paket lainnya dengan memasukan perintah:

   ```bash
   sudo apt update
   sudo apt install -y python3 python3-pip
   ```

5. Install Browser Playwright:
   
  ```bash
  playwright install
  ```

6. Buat Virtual Environment (Recomended):

  ```bash
  python -m venv env
  ```
  
  ##### Linux/macOS:
  
  ```bash
  source env/bin/activate
  ```
  ##### Windows:
  
  ```bash
  env\Scripts\activate
  ```

## Konfigurasi File

`Profiles/(user_data_dir)/AddressProfile.json` adalah file untuk mengatur alamat pengguna yang sebelumnya sudah tersimpan di server.

`get_cookie.py` adalah skrip untuk mendapatkan cookie dari account yang akan digunakan.

`get_product.py` adalah skrip untuk memperbarui keranjang dari ***one_click_checkout***.

`get_cookies_occ.py` adalah untuk memperbarui cookie yang nantinya akan digunakan di permintaan checkout.

`main.py` adalah skrip utama yang digunakan untuk memulai program.

## Konfigurasi Profiles

Untuk menjalankan program ini, dibutuhkan profile firefox yang sudah terdapat cookies ***tokopedia.com*** didalamnya.
Jika kamu kesulitan untuk menemukan profilenya, ikuti langkah-langkah berikut :

1. **Unduh Firefox Browser** : Pastikan kamu sudah mengunduh firefox, dan jika belum kamu bisa mengunduhnya disini : [Firefox Latest Version](https://www.mozilla.org/firefox/download/thanks/)

2. **Buka Firefox** : Setelah mengunduh firefox, buka firefox yang sebelumnya sudah kamu install.

3. **Cari Profile** : Di bagian bilah alamat, ketikan `about:profiles`.

4. **Pilih Profile** : Pilihlah profile yang sudah terdapat cookies ***tokopedia.com*** atau coba login terlebih dahulu di [https://tokopedia.com/login](https://accounts.tokopedia.com/login)

5. **Buka Folder Profile (Root)** : Selanjutnya, buka folder profile dengan cara mengklik `Buka Folder` yang nantinya kamu akan dialihkan ke letak lokasi folder berada.

6. **Salin Folder** : Lalu, Salin Folder dan Tempel ke Folder `Profiles` program ini.

## Output
![Expected Results]

## Demo
![Demo](./demo.gif)

## V2 CLI — Product Catalog & Priority

The V2 workflow is local-first and read-only against Tokopedia product detail pages (PDP).

```powershell
# Pull the latest V2 work
git pull origin feature/v2-readiness

# Rank catalog products (default: top 20)
python v2/main.py product-priority
python v2/main.py product-priority --limit 5

# Refresh a catalog item's PDP snapshot
python v2/main.py product-check 1 --file "C:\\path\\to\\cookie.txt"

# Inspect the catalog
python v2/main.py product-show 1
python v2/main.py product-list
```

### Priority scoring

`product-priority` produces an explainable 0–100 ranking using available PDP signals:

- Rating (25%): normalized from 0–5.
- Review count (20%): logarithmic scale, capped at 500 reviews.
- Sold label (20%): parses plain numbers and Indonesian labels such as `rb` / `ribu` / `jt`.
- Snapshot freshness (20%): decays with snapshot age (72-hour time constant).
- PDP data completeness (15%): presence of product identity, shop, category, currency, rating, review, sold, and verification fields.

Weights are rebalanced across signals that are actually available. Missing values are excluded, not guessed. Products without usable signals receive score 0. Price is intentionally not scored until a market/competitor benchmark exists; a low price alone does not prove a good opportunity. Priority bands: HIGH (75+), MEDIUM (50–74.99), LOW (below 50).

This ranking is a screening aid, not a guarantee of sales, margin, stock, or product quality. PDP checks remain read-only; no cart, checkout, or purchase action is performed.

## V2 CLI — Price Monitoring & Change Detection

Every successful `product-check` appends a read-only PDP snapshot to the local SQLite history. Previous snapshots are preserved; the current catalog row remains the latest view.

```powershell
# Refresh PDP data and append a snapshot
python v2/main.py product-check 1 --file "C:\\path\\to\\cookie.txt"

# Inspect newest snapshots
python v2/main.py product-history 1
python v2/main.py product-history 1 --limit 50

# Compare the two latest snapshots
python v2/main.py product-changes 1
```

The history tracks captured price/currency, rating, review count, sold label, availability, and the displayed stock field. Price deltas and percentages are calculated only when both prices are numeric and currencies match. A first snapshot is a baseline; change detection becomes meaningful after a later successful check. Existing PDP catalog state is used as the initial historical baseline when the next check runs.

The displayed stock field is not treated as confirmed sellable inventory when Tokopedia's PDP does not confirm stock usage. History is local, append-only, and read-only with respect to Tokopedia; no cart, checkout, or purchase actions are performed.



## V2 CLI — Unified Checkout Preflight

Combine the latest local PDP, cookie/account, verified cart, address, and saved
checkout-cost evidence into one conservative preflight report:

```powershell
python v2/main.py checkout-preflight 2 --file "C:\\path\\to\\cookie.txt"
```

The command uses the latest saved checkout and cost-audit snapshots. It does
not send a checkout-page request, mutate the cart, submit an order, or execute
payment. A missing or mismatched component blocks readiness; a total mismatch
returns `REVIEW_REQUIRED`. `READY_FOR_MANUAL_REVIEW` means the saved evidence
is internally consistent at capture time, not that stock or price is reserved.

## V2 CLI — Authenticated Cookie Check

Verify a cookie file against Tokopedia's read-only `Account` GraphQL operation. Unlike the PDP probe, this checks `user.isLoggedIn` directly.

```powershell
python v2/main.py cookie-account-check --file "C:\\Users\\User\\tokped\\cookie.txt"
```

The report exposes only login status, account ID/name, shop ID/name, merchant flag, HTTP status and cookie-entry count. Wallet, balances, rewards, profile picture and phone details are not read or stored. Exit code is 0 only when `isLoggedIn=true`; otherwise it returns 2. The check does not refresh, modify, or persist cookies.
