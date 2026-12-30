# V2 CLI - Inisialisasi awal

Tahap ini menyiapkan pemeriksaan lokal sebelum Product Manager. Semua pemeriksaan bersifat read-only.

## Jalankan dari root repository

    python v2/main.py
    python v2/main.py init
    python v2/main.py cookie-check --file "C:/path/to/cookie.txt"
    python v2/main.py session-check --file "C:/path/to/cookie.txt"
    python v2/main.py product-url "https://www.tokopedia.com/nama-toko/nama-produk"
    python -m unittest discover -s v2 -p "test_*.py"

Atau set path cookie di PowerShell:

    $env:TOKOPEDIA_COOKIE_FILE="C:\path\to\cookie.txt"
    python v2/main.py cookie-check

## Batas pemeriksaan

- Cookie hanya diperiksa keberadaan, keterbacaan, format kasar, jumlah entri, dan permission file. Nilai maupun nama cookie tidak dicetak.
- Pemeriksaan lokal tidak dapat membuktikan sesi remote masih login. Status sesi karena itu UNVERIFIED; verifikasi login dilakukan manual di website atau aplikasi resmi.
- Product URL parser hanya memvalidasi host dan memisahkan slug toko/produk. Tidak mengambil nama, harga, stok, varian, atau data toko.
- Belum ada request ke marketplace, browser automation, checkout, scheduler, dashboard baru, maupun notifikasi dalam tahap ini.
- Jangan commit cookie, profil browser, token, atau data akun ke Git.
