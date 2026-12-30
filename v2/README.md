# V2 readiness and CLI prototype

V2 berjalan lokal dan tidak melakukan checkout atau transaksi otomatis. Modul readiness tetap memakai input manual. CLI initialization menambahkan pemeriksaan runtime, inspeksi file cookie lokal tanpa menampilkan isinya, status sesi offline, dan parsing struktur URL produk.

Dari root repository (Python 3.9+):

    python v2/main.py
    python v2/main.py init
    python v2/main.py cookie-check --file "C:/path/to/cookie.txt"
    python v2/main.py session-check --file "C:/path/to/cookie.txt"
    python v2/main.py product-url "https://www.tokopedia.com/nama-toko/nama-produk"
    python -m unittest discover -s v2 -p "test_*.py"

Cookie check hanya memeriksa keberadaan, keterbacaan, format kasar, jumlah entri, dan permission file. Nilai cookie tidak ditampilkan. Pemeriksaan lokal tidak dapat membuktikan sesi remote masih valid; session status selalu UNVERIFIED sampai pengguna memeriksa login secara manual di website atau aplikasi resmi.

Product URL parser tidak mengambil nama, harga, varian, toko, atau stok. Tidak ada request marketplace, browser automation, bypass proteksi, maupun checkout otomatis.

Readiness memvalidasi data rencana yang dimasukkan manual. Status ready bukan bukti stok atau jaminan pembelian.

Branch main tetap menjadi referensi V1 dan tidak diubah.
