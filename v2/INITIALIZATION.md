# V2 CLI - Inisialisasi awal

## Urutan pemeriksaan

1. Runtime lokal.
2. Format dan keterbacaan cookie file.
3. Read-only API probe ke Tokopedia PDP GraphQL.
4. Setelah pemeriksaan konektivitas, lanjutkan ke product metadata dan variant inspection.

Jalankan dari root repository:

    python v2/main.py
    python v2/main.py init
    python v2/main.py cookie-check --file "C:/path/to/cookie.txt"
    python v2/main.py session-check --file "C:/path/to/cookie.txt"
    python v2/main.py cookie-api-check --file "C:/path/to/cookie.txt" --url "https://www.tokopedia.com/shop/product"
    python -m unittest discover -s v2 -p "test_*.py"

## Apa yang dilakukan cookie-api-check?

- Membaca cookie secara lokal, tidak menampilkan nilai cookie.
- Mengirim cookie hanya ke host API Tokopedia `gql.tokopedia.com`.
- Mengirim satu query GraphQL read-only `PDPGetLayoutQuery` berdasarkan slug toko dan produk.
- Mencatat status HTTP, status API, dan product ID jika dikembalikan.
- Timeout default 15 detik.
- Tidak melakukan mutation add-to-cart, checkout, atau pembayaran.

**Batas verifikasi autentikasi:** PDP product data dapat bersifat publik. Karena itu, API_OK atau PRODUCT_DATA_RECEIVED bukan bukti bahwa cookie mewakili akun yang login. Kolom authentication sengaja tetap UNVERIFIED. Kita memerlukan endpoint identitas akun yang terdokumentasi/terverifikasi untuk menyatakan AUTHENTICATED.

Cookie formats: Cookie request header, Playwright JSON list, dan JSON object dengan properti cookies. Cookie dari JSON hanya diteruskan bila domain tepat `tokopedia.com` atau subdomainnya.

Jangan pernah mengirim cookie ke chat, menaruhnya di Git, atau menampilkan nilainya dalam log. Jika cookie pernah terekspos, cabut sesi tersebut dan buat cookie baru secara lokal.

## Batas ruang lingkup

- Tidak ada browser automation atau bypass proteksi marketplace.
- Tidak ada add-to-cart, checkout, pembayaran, scheduler, atau notifikasi.
- Branch `main` / V1 tidak diubah.


## Product metadata check

Gunakan perintah berikut untuk meminta data PDP secara read-only dan menampilkan metadata produk yang benar-benar dikembalikan API:

    python v2/main.py cookie-api-check --file "C:/path/to/cookie.txt" --url "https://www.tokopedia.com/shop/product"

Field yang dinormalisasi jika tersedia: nama produk, product ID, toko, shop ID, kategori, harga, diskon, stok, varian, rating, jumlah ulasan, dan label terjual. Field yang tidak dikembalikan ditampilkan sebagai `NOT_RETURNED` atau `UNKNOWN`, bukan ditebak.

Setiap hasil diberi sumber `TOKOPEDIA_PDP_READ_ONLY` dan waktu pemeriksaan UTC. Harga dan stok dapat berubah sewaktu-waktu; hasil ini adalah snapshot saat request, bukan jaminan harga atau ketersediaan saat pembelian. Cookie hanya dikirim ke host GraphQL Tokopedia, tanpa mengikuti redirect.


## Product Manager CLI

Katalog produk lokal memakai SQLite di `v2/data/products.sqlite3`. Data dari `product-init` adalah input manual, bukan hasil verifikasi otomatis PDP.

    python v2/main.py product-list
    python v2/main.py product-show 1
    python v2/main.py product-update 1 --name "Nama Baru" --price 25000
    python v2/main.py product-remove 1

Untuk menambah produk, gunakan `product-init` seperti pada README. Penghapusan meminta konfirmasi; tambahkan `--yes` untuk menjalankan tanpa prompt. ID produk adalah ID lokal katalog.
