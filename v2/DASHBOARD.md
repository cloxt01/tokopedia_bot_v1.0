# Dashboard lokal

Dari root repo, jalankan:

```bash
python v2/dashboard.py
```

Buka http://127.0.0.1:8765 di browser. Isi produk, varian, harga, anggaran, saldo, prioritas, jadwal ISO 8601 dengan offset (contoh 2027-01-01T12:00:00+07:00), lalu simpan. Data tersimpan di v2/plans.sqlite3. Prioritas 1 tertinggi. Status kesiapan berdasarkan input manual, bukan stok aktual.

Server hanya bind ke loopback. Prototipe ini untuk penggunaan lokal satu pengguna, bukan deployment publik. Belum ada edit/hapus, notifikasi otomatis, atau koneksi marketplace. Jangan masukkan cookie, kredensial, atau data pembayaran sensitif.

Pengujian modul:
```bash
python -m unittest discover -s v2 -p "test_*.py"
```

Branch main tetap menjadi referensi V1.
