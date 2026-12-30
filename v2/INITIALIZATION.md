# V2 CLI - Inisialisasi awal

Tahap ini menyiapkan pemeriksaan lokal sebelum Product Manager. Pemeriksaan bersifat lokal; detail produk pada katalog harus dimasukkan secara manual.

## Jalankan dari root repository

    python v2/main.py
    python v2/main.py init
    python v2/main.py cookie-check --file "C:/path/to/cookie.txt"
    python v2/main.py session-check --file "C:/path/to/cookie.txt"
    python v2/main.py product-url "https://www.tokopedia.com/nama-toko/nama-produk"
    python v2/main.py product-init "https://www.tokopedia.com/nama-toko/nama-produk" --name "Nama produk" --price 125000 --variant "Hitam" --variant "Biru" --availability unknown
    python -m unittest discover -s v2 -p "test_*.py"

Atau set path cookie di PowerShell:

    $env:TOKOPEDIA_COOKIE_FILE="C:\path\to\cookie.txt"
    python v2/main.py cookie-check

## Katalog produk lokal

- Nama dan harga wajib diberikan secara manual.
- Varian dapat ditambahkan dengan mengulang opsi --variant.
- Availability hanya catatan manual: unknown, in_stock, atau out_of_stock.
- Database SQLite dibuat di v2/data/products.sqlite3.
- URL yang sama memperbarui catatan produk tersebut.
- Data diberi source MANUAL. Sistem tidak mengklaim bahwa harga, varian, atau stok telah diverifikasi oleh Tokopedia.

## Batas pemeriksaan

- Cookie hanya diperiksa secara lokal; nilai cookie tidak dicetak.
- Pemeriksaan lokal tidak dapat membuktikan sesi remote masih login. Status sesi UNVERIFIED; verifikasi login dilakukan manual di website atau aplikasi resmi.
- Product URL parser hanya memvalidasi host dan memisahkan slug toko/produk.
- Tidak ada request marketplace, browser automation, bypass proteksi, checkout, scheduler, atau notifikasi pada tahap ini.
- Jangan commit cookie, profil browser, token, atau data akun ke Git.
