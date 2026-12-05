# KasirKu

Web kasir (POS) untuk toko kecil — pilih produk, bayar, struk keluar, stok berkurang sendiri.

[![Live Demo](https://img.shields.io/badge/demo-kasir.meyzel.my.id-0069d9)](https://kasir.meyzel.my.id/)
![Python](https://img.shields.io/badge/Python-3.11%2B-3776AB?logo=python&logoColor=white)
![Flask](https://img.shields.io/badge/Flask-3.1-000000?logo=flask&logoColor=white)
![SQLite](https://img.shields.io/badge/SQLite-003B57?logo=sqlite&logoColor=white)
![Tests](https://img.shields.io/badge/tests-19%2F19-brightgreen)

**Live:** https://kasir.meyzel.my.id/

## Fitur

- Login kasir + tombol demo sekali klik
- Cari produk (nama / SKU), keranjang, total otomatis
- Bayar tunai (kembalian otomatis) atau QRIS simulasi
- Struk siap cetak
- Stok berkurang otomatis, tidak bisa negatif
- Laporan harian: total penjualan dan produk terlaris
- Kelola produk (tambah produk, lihat stok)

## Cara menjalankan

```bash
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt

cp .env.example .env   # isi SECRET_KEY dengan string acak yang panjang
flask --app "app:create_app" init-db   # jawab "y" untuk seed akun demo + 10 produk contoh
python app.py          # http://127.0.0.1:5000
```

Akun demo: `demo@kasir.local` — masuk lewat tombol **Isi akun demo otomatis** di halaman login. Password demo tidak ditulis di aplikasi; atur lewat env `DEMO_PASSWORD` saat seed.

> QRIS di sini **simulasi** untuk portofolio: kode QR yang tampil hanya contoh, dan kasir menandai "sudah dibayar" secara manual. QRIS asli butuh pendaftaran merchant di payment gateway (mis. Midtrans, Xendit).

## Tes

```bash
python -m unittest discover -s tests -v   # 19 tes
```

## Teknologi

Python 3.11+ · Flask 3.1 · Flask-SQLAlchemy · SQLite · Gunicorn · HTML / CSS / JS

## Keamanan

- `SECRET_KEY` dari env; tanpa env, dibuat acak per proses (tanpa fallback yang bisa ditebak)
- CSRF di semua form, password di-hash, semua query difilter per owner
- Login dibatasi 5 percobaan gagal / 15 menit per IP (ProxyFix di balik Nginx)
- Stok QRIS baru dikurangi saat pembayaran dikonfirmasi
- Stok dikurangi dengan conditional UPDATE (`stock >= qty`) dalam satu transaksi
- CSP `default-src 'self'`, tanpa inline script/style

## Struktur

```text
kasirku/
├── app.py            # app factory, route, model, keamanan
├── templates/        # login, kasir, struk, laporan, produk
├── static/           # css, js
├── tests/            # 19 unittest
├── requirements.txt
└── .env.example
```
