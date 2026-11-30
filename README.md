# KasirKu — Web Kasir / POS

Web kasir sederhana untuk toko kecil, dibuat dengan Flask + SQLite.
Pola dan standar keamanan mengikuti StockFlow (login + hash password,
CSRF, query per owner, stok tidak bisa negatif, SECRET_KEY dari env,
security headers + CSP, login rate limit).

## Alur

Login kasir → pilih produk (cari nama / SKU) → keranjang (jumlah, total
otomatis) → bayar tunai (kembalian otomatis) atau QRIS simulasi → struk
(cetak) → stok berkurang otomatis → laporan harian (total
penjualan, produk terlaris, per kasir).

> **QRIS di sini SIMULASI untuk portofolio.** Kode QR yang tampil hanya
> contoh (bukan kode pembayaran asli), dan kasir menandai "sudah dibayar"
> secara manual. Tidak ada payment gateway yang disambungkan. QRIS asli
> butuh pendaftaran merchant di payment gateway (mis. Midtrans, Xendit).

## Menjalankan lokal

```bash
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt

export SECRET_KEY="isi-dengan-string-acak-panjang"
flask --app app init-db   # jawab "y" untuk seed akun demo + produk contoh
flask --app app run       # buka http://127.0.0.1:5000
```

Akun demo (data terisolasi, untuk portofolio): email `demo@kasir.local`.
Password demo default `Demo12345!` — bisa diubah lewat env
`DEMO_PASSWORD` saat seed. Password demo **tidak** ditampilkan di halaman
login; gunakan tombol "Isi akun demo otomatis".

Mode debug hanya aktif bila `FLASK_DEBUG=1`.

## Tes

```bash
python -m unittest discover -s tests -v
```

Tes mencakup: login berhasil/gagal, kasir butuh login, tambah ke
keranjang, checkout tunai + kembalian, uang kurang ditolak, checkout tidak
bisa membuat stok negatif, alur QRIS simulasi, laporan harian, CSRF
ditolak tanpa token, dan isolasi data antar user.

## Catatan keamanan

- `SECRET_KEY` dari env; tanpa env, dibuat acak per proses (tidak ada
  fallback yang diketahui publik).
- Login dibatasi 5 percobaan gagal per 15 menit per IP+email (IP asli
  pengunjung dibaca lewat ProxyFix di balik Nginx).
- Stok QRIS baru dikurangi saat kasir menandai "sudah dibayar", bukan
  saat checkout, supaya penjualan QRIS yang batal tidak mengunci stok.
- CSP: `default-src 'self'`, tanpa inline script/style dari template
  (satu-satunya inline style ada di `static/js/main.js` via properti DOM,
  bukan atribut `style=` di HTML).
- Stok dikurangi dengan conditional UPDATE (`stock >= qty`) di dalam satu
  transaksi, jadi tidak bisa negatif walau dua kasir checkout bersamaan.
