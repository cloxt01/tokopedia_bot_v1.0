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
