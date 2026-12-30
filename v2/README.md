# V2 readiness prototype

Modul lokal untuk memeriksa kesiapan rencana pembelian. Tidak mengakses Tokopedia, cookie, atau melakukan checkout.

Dari root repository (Python 3.9+):

```bash
python v2/readiness.py v2/example.json
python -m unittest discover -s v2 -p "test_*.py"
```

Salin example.json dan isi data sendiri. Harga, anggaran, dan saldo dalam rupiah bulat. Jadwal harus menyertakan zona waktu. Status ready hanya mencerminkan data yang dimasukkan, bukan stok atau jaminan pembelian.

Exit code: 0 siap, 1 ada masalah, 2 input tidak valid.

## Tahap berikutnya
- Dashboard dan pengelolaan rencana lokal.
- Pengingat jadwal dan prioritas produk.
- Riwayat dan simulasi kegagalan.
- Integrasi resmi jika tersedia dan diizinkan.
- Tidak ada pengambilan cookie, bypass proteksi, atau checkout otomatis dalam modul ini.

Branch main tetap menjadi referensi V1 dan tidak diubah.
