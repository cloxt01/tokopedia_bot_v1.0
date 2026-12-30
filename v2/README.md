# V2 readiness and CLI prototype

V2 berjalan lokal dan tidak melakukan checkout atau transaksi otomatis. Tahap inisialisasi memeriksa runtime, file cookie lokal, status sesi offline, parsing URL, lalu menyimpan detail produk yang dimasukkan dan diverifikasi manual ke SQLite lokal.

Dari root repository (Python 3.9+):

    python v2/main.py
    python v2/main.py init
    python v2/main.py cookie-check --file "C:/path/to/cookie.txt"
    python v2/main.py session-check --file "C:/path/to/cookie.txt"
    python v2/main.py product-url "https://www.tokopedia.com/nama-toko/nama-produk"
    python v2/main.py product-init "https://www.tokopedia.com/nama-toko/nama-produk" --name "Nama produk" --price 125000 --variant "Hitam" --variant "Biru" --availability unknown
    python -m unittest discover -s v2 -p "test_*.py"

Perintah product-init mewajibkan nama dan harga yang dimasukkan manual. Opsi --variant dapat diulang. Availability menerima unknown, in_stock, atau out_of_stock. Data disimpan di v2/data/products.sqlite3; URL yang sama akan memperbarui catatan produk yang sudah ada. Nilai harga disimpan sebagai integer Rupiah. Catatan bersumber MANUAL, bukan hasil verifikasi marketplace.

Cookie check tidak pernah menampilkan nilai cookie. Pemeriksaan lokal tidak dapat membuktikan sesi remote masih valid; session status selalu UNVERIFIED sampai pengguna memeriksa login secara manual di website atau aplikasi resmi.

Product URL parser dan katalog tidak melakukan request ke Tokopedia. Nama, harga, varian, dan availability harus dimasukkan berdasarkan pemeriksaan manual. Tidak ada browser automation, bypass proteksi, maupun checkout otomatis.

Readiness memvalidasi data rencana yang dimasukkan manual. Status ready bukan bukti stok atau jaminan pembelian. Branch main tetap menjadi referensi V1 dan tidak diubah.
