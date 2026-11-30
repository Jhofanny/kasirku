# Laporan Review KasirKu — Semua Skill (2026-11-30)

**Ruang lingkup:** kode lokal `~/workspace/kasir/` (app.py 415 baris, 6 template, CSS 254 baris,
JS 15 baris, 11 unittest) + preview live https://kasir.meyzel.my.id/ (VPS `/opt/kasirku`,
Gunicorn `-w 2` di 127.0.0.1:8001, Nginx + Let's Encrypt s.d. 28 Feb 2027).
**Sifat:** read-only — tidak ada file aplikasi, VPS, atau GitHub yang diubah.
**Skill yang dipakai (10):** ponytail, unslop, elephant-goldfish, claude-security, superpowers,
frontend-design, webapp-testing, trailofbits-insecure-defaults, claude-code-setup,
playwright-browser. Goldfish check dijalankan sebagai reviewer terpisah yang hanya diberi
path file (tanpa riwayat chat) — aproksimasi, bukan isolasi sejati.

## Penilaian singkat

**Layak live resmi — setelah 3 perbaikan kecil di bawah.** Tidak ada temuan CRITICAL atau HIGH.
Alur end-to-end live terbukti jalan (login demo → tambah produk → checkout tunai + QRIS →
struk → laporan → produk), 11/11 tes hijau, 0 overflow dan 0 error di HP 390px maupun PC
1440px, dan KasirKu cukup berbeda dari StockFlow untuk jadi proyek portofolio kedua.

## Bukti visual & live (Playwright Firefox 155)

Alur lengkap dijalankan 2x (HP 390px + PC 1440px) dengan tombol demo — tanpa kredensial
di skrip. Hasil: semua halaman `scrollWidth == clientWidth`, 0 console error, 0 page error,
0 request gagal/HTTP error. Audit halaman login: 0 error, 0 pelanggaran aksesibilitas axe
(1 warning hanya dari tool pengukur sendiri, bukan dari aplikasi).

- Tunai: Penghapus Rp 2.000, bayar Rp 5.000 → struk "Lunas", kembalian Rp 3.000 benar.
- QRIS: struk menampilkan "QRIS — SIMULASI" + "Menunggu pembayaran", tombol
  "Pelanggan sudah bayar" berfungsi → status jadi "Lunas".
- Screenshot (16 file): `~/workspace/crosscheck-kasirku-2026-11-30/review/mobile/`
  dan `.../review/desktop/` (01 login, 02 kasir-kosong, 03 kasir-isi, 04 struk-tunai,
  05 struk-qris, 06 struk-qris-lunas, 07 laporan, 08 produk) + audit login di
  `.../review/audit-login/report.md`.

**Transparansi:** pengujian ini membuat 4 penjualan tes di DB demo live (Penghapus x1
tunai + x1 QRIS per run, total Rp 8.000; stok Penghapus 120 → 116). Laporan live saat
review menunjukkan 5 transaksi Rp 26.000 — 1 transaksi lain (Busi NGK Rp 18.000) bukan
dari pengujian ini. Sebelum live resmi, sebaiknya DB demo di-seed ulang supaya fresh.

---

## A. Perbaiki dulu (sebelum live resmi)

### 1. [MEDIUM] QRIS: stok berkurang sebelum pembayaran dikonfirmasi, dan tidak ada jalan batal
- **Bukti:** `app.py:229-255` (`checkout`) — loop pengurangan stok (conditional UPDATE)
  berjalan untuk semua metode, lalu `Sale` dibuat dengan status `"menunggu"` untuk QRIS.
  Stok hanya kembali bila tidak ada jalur pembatalan — dan memang tidak ada: tidak ada
  tombol/route batal/void untuk penjualan `"menunggu"` (`qris_paid` di `app.py:258-267`
  hanya bisa mengubah ke `"lunas"`).
- **Dampak:** pelanggan QRIS yang tidak jadi bayar membuat stok terkunci berkurang
  selamanya dan penjualan menggantung di laporan. Untuk tunai tidak ada masalah.
- **Perbaikan:** pindahkan pengurangan stok QRIS ke saat `qris_paid` (atau tambahkan
  tombol "Batalkan transaksi" yang mengembalikan stok). Tambahkan tes: checkout QRIS
  → stok belum berkurang → tandai lunas → stok berkurang.

### 2. [MEDIUM] Rate limit login tidak efektif di balik Nginx (tanpa ProxyFix)
- **Bukti:** `app.py:119-121` memakai `request.remote_addr` sebagai kunci rate limit,
  tapi aplikasi tidak memakai `ProxyFix` (grep: tidak ada di `app.py`) sementara Nginx
  (`/etc/nginx/sites-available/kasirku`) mem-proxy dengan `X-Forwarded-For`. Akibatnya
  `remote_addr` selalu `127.0.0.1` untuk semua pengunjung: 5 percobaan gagal dari
  **siapa pun** mengunci akun demo untuk **semua orang** selama 15 menit.
  Tambahan: `_login_attempts` (app.py:28) disimpan di memori per worker — dengan
  Gunicorn `-w 2`, batas efektif jadi 10 percobaan dan hilang tiap restart.
- **Perbaikan:** pasang `ProxyFix(app, x_for=1)` dari Werkzeug (dan pastikan Nginx
  mengirim `X-Forwarded-Proto`), atau pindahkan rate limit ke penyimpanan bersama.
  Perhatian: jangan percaya `X-Forwarded-For` mentah tanpa ProxyFix.

### 3. [LOW–MEDIUM] Password demo tertulis di HTML login + tidak konsisten dengan `DEMO_PASSWORD`
- **Bukti:** `templates/login.html:20` — `<input type="hidden" name="password"
  value="Demo12345!">`. Diverifikasi live: input hidden berisi nilai 10 karakter.
  Ini bertentangan dengan README.md:34-35 ("Password demo tidak ditampilkan di halaman
  login") dan merusak `DEMO_PASSWORD` (app.py:25): kalau env diubah, tombol demo tetap
  mengirim password lama dan login gagal. Reviewer fresh-eyes menemukan keduanya
  secara independen.
- **Penilaian:** risiko diterima untuk portofolio (akun demo memang sengaja publik,
  sama seperti StockFlow), tapi bentuknya rapuh dan klaim README-nya salah.
- **Perbaikan (kecil):** ganti tombol demo menjadi `POST /login/demo` di sisi server
  yang langsung login sebagai demo tanpa password di HTML; atau hapus klaim di README
  dan terima password terlihat. Nilai password tidak ditulis di laporan ini selain
  sebagai lokasi file — sama seperti sebelumnya, jangan dicantumkan di portofolio.

---

## B. Opsional (boleh setelah live, atau dicatat)

### 4. [LOW] Laporan harian memakai zona waktu server (UTC), bukan WIB
- **Bukti:** `app.py:384` `Sale.created_at` memakai `datetime.utcnow` (naif), sedangkan
  `app.py:283-286` (`laporan`) memfilter `created_at >= start` dengan
  `start` dari `date.today()` waktu server. VPS berjalan di UTC (dicek: `Mon Nov 30
  11:27:14 UTC 2026`). Penjualan pukul 00:00–06:59 WIB tercatat di hari UTC sebelumnya
  dan hilang dari "hari ini".
- **Perbaikan:** simpan `created_at` timezone-aware UTC dan hitung batas hari dalam
  `Asia/Jakarta`, atau set `TZ=Asia/Jakarta` di service. `datetime.utcnow` juga sudah
  deprecated di Python 3.12.

### 5. [LOW] Tidak ada Git, CI, atau jejak desain — deploy berupa salinan rsync
- **Bukti:** `git status` di `~/workspace/kasir/` dan `/opt/kasirku/` sama-sama "not a
  git repository"; tidak ada `.github/`, `docs/superpowers/`, atau design doc/plan.
  Ini melanggar alur superpowers (brainstorm → design → plan → test-first → verify →
  review) dan claude-code-setup: StockFlow punya GitHub + PR + CI, KasirKu tidak punya
  satu pun. Kalau VPS hilang, satu-satunya salinan kode adalah folder lokal ini.
- **Perbaikan:** `git init` + repo GitHub + CI (unittest) seperti StockFlow sebelum
  live resmi. Ini satu-satunya item "perbaiki dulu" yang bersifat workflow, bukan kode.

### 6. [LOW] Drift README vs kode (dikonfirmasi reviewer fresh-eyes)
- `README.md:12` — struk "(cetak / simpan)": hanya ada tombol "Cetak struk"
  (`templates/struk.html:47`); tidak ada simpan/unduh.
- `README.md:12-13` — laporan "per kasir": `app.py:296,305-307` memfilter semua
  penjualan ke `user_id` pengguna saat ini, jadi `per_kasir` hanya pernah berisi
  diri sendiri. Bagian ini hanya bermakna kalau banyak kasir berbagi satu akun.
- `.env.example:3-4` — `FLASK_ENV` dan `SEED_DEMO` tidak pernah dibaca `app.py`
  (yang dibaca: `DATABASE_URL`, `SECRET_KEY`, `RENDER`, `SESSION_COOKIE_SECURE`,
  `DEMO_PASSWORD`, `FLASK_DEBUG`); seed lewat `click.confirm` interaktif
  (`app.py:342-349`).

### 7. [LOW] Noda kecil lain
- `qty` di `cart_add` (`app.py:197-201`) tidak dibatasi atas di server (template
  membatasi `max=stok`, tapi POST manual bisa mengirim jumlah raksasa; checkout
  tetap menggagalkannya lewat cek stok — dampak hanya tampilan).
- Pencarian `ilike("%q%")` (`app.py:172-176`): karakter `%`/`_` dari pengguna menjadi
  wildcard — hanya memengaruhi pencarian produk milik sendiri.
- `login_required` (`app.py:107-114`) menyalin `__name__` manual, bukan
  `functools.wraps` — berfungsi, tapi rapuh.
- Copy memakai pola "X — fragmen" dengan spasi em dash di login
  (`templates/login.html`: "Kasir toko — login untuk mulai berjualan") — salah satu
  pola template yang ditandai frontend-design; ganti dengan kalimat biasa.
- Struk menampilkan dua garis putus-putus berdekatan (border bawah tabel + border
  atas `.total`) — kecil, terlihat di `review/mobile/05_05-struk-qris.png`.
- Kartu produk HP satu kolom penuh: scroll panjang, tapi itu benar untuk POS
  (target sentuh besar) — bukan cacat.

---

## C. Yang diperiksa dan TERBUKTI AMAN (refuted / terverifikasi)

| Klaim kandidat | Hasil |
|---|---|
| SQL injection di pencarian | **Refuted** — `ilike` berparameter (`app.py:172-176`), tidak ada string SQL mentah. |
| Stok negatif / race checkout | **Terbukti aman** — conditional UPDATE `stock >= qty` dalam satu transaksi (`app.py:229-255`); tes `test_checkout_tidak_bisa_bikin_stok_negatif` hijau. |
| XSS / inline script | **Aman** — Jinja autoescape, 0 `style=`/`onclick`/`onload` di template+static (grep); satu-satunya style inline via properti DOM di `main.js:12`. |
| CSRF | **Aman** — semua POST dicek token dengan `hmac.compare_digest` (`app.py:88-94`); tes CSRF hijau. |
| SECRET_KEY fallback | **Aman** — tanpa env dibuat acak per proses (`app.py:52-53`); di VPS env terisi (cek hitung baris `.env`, nilai tidak dibaca). Multi-worker Gunicorn `-w 2` aman karena SECRET_KEY dari env, bukan per-proses. |
| Demo account | **Risiko diterima** — terisolasi per user (semua query difilter `user_id`; tes isolasi hijau); lihat temuan #3 untuk bentuknya. |
| QRIS menipu | **Jujur** — label "QRIS — SIMULASI" + penjelasan "bukan kode pembayaran asli" di struk, README, dan komentar kode. |
| Headers/CSP | **Bagus** — CSP `default-src 'self'` tanpa `unsafe-inline`, `X-Frame-Options: DENY`, `X-Content-Type-Options: nosniff`, HSTS saat cookie Secure (`app.py:69-82`); `SESSION_COOKIE_SECURE=1` aktif di VPS. |
| Debug | **Aman** — hanya bila `FLASK_DEBUG=1` (`app.py:414`). |
| Dependensi | **Terkini** — Flask 3.1.3, Flask-SQLAlchemy 3.1.1, Gunicorn 25.3.0, semua di-pin `==`. |

**Klaim keamanan README terverifikasi semua** (SECRET_KEY, rate limit, CSP, stok atomik)
oleh reviewer fresh-eyes — kecuali bentuk rate limit di balik proxy (temuan #2).

## D. Desain (unslop + frontend-design) — arahnya khas, bukan generik

- **Arah:** etalase toko di siang hari — latar `#f2f7fc`, aksen biru cerah `#0069d9`,
  kuning `#f5b301`; detail khas: kotak kuning logo, garis putus-putus ala struk, QR
  dummy biru, chip stok. 0 sisa navy/amber lama di CSS (grep).
- **Tidak ada tanda AI generik:** tanpa gradient, tanpa emoji, tanpa glow/blob, tanpa
  label ALL-CAPS yang dilacak. Tipografi satu keluarga system sans — generik, tapi
  dibenarkan CSP (`default-src 'self'` melarang font eksternal).
- **Sisa yang bisa dipoles (opsional):** struk ganda garis putus-putus (temuan #7);
  copy em dash (temuan #7); halaman Produk dan Laporan masih memakai tabel polos
  dibanding kartu produk di halaman Kasir — konsisten, tapi kurang hidup.
- **Aksesibilitas:** audit halaman login: 0 pelanggaran axe (critical/serious/moderate/
  minor); `:focus-visible` ada; `prefers-reduced-motion` dihormati; label `aria-label`
  pada input jumlah. Yang belum dicek: axe di halaman login-harus-login (kasir/struk/
  laporan) — butuh sesi login di audit.

## E. Kesederhanaan & workflow (ponytail + superpowers + claude-code-setup)

- **Ponytail:** 415 baris `app.py` satu file, 3 dependensi, tanpa abstraksi berlebih;
  yang dilewati (benar): registrasi akun, edit/hapus produk, batalkan penjualan,
  scan barcode — tidak diminta. Satu-satunya yang layak ditambah adalah pembatalan
  QRIS (temuan #1), karena ketiadaannya menimbulkan bug, bukan fitur.
- **Superpowers:** tidak diikuti — tanpa design doc, plan, ledger keputusan, dan
  review sebelum deploy (review ini adalah yang pertama). Tes ada (11 tes, semua
  perilaku nyata, tanpa mock) tapi ditulis sesudah kode, bukan test-first.
- **Claude-code-setup:** yang sudah ada: Playwright (cek visual), GitHub connector
  (belum dipakai — tidak ada repo), skill keamanan + desain (dipakai). Yang
  direkomendasikan: repo GitHub + CI unittest + Dependabot (1–2 saja, sesuai skill).

## F. KasirKu vs StockFlow — cukup berbeda?

**Ya, layak jadi proyek portofolio kedua.** Pengguna berbeda (kasir di meja jualan vs
pemilik mengatur gudang), alur berbeda (keranjang → bayar → struk vs produk → stok
masuk/keluar → ekspor CSV), model data berbeda (Sale/SaleItem vs StockMovement), dan
desain berbeda (biru cerah + kuning vs navy minimal). Tumpang tindih hanya di kelola
produk — dan itu justru masuk akal karena keduanya satu ekosistem toko: penjualan
KasirKu mengurangi stok yang dikelola StockFlow. Satu catatan jujur: secara arsitektur
KasirKu adalah "StockFlow + checkout"; nilai portofolionya ada di alur POS, QRIS
simulasi, dan struk — bukan di CRUD produk.

## G. Cakupan & yang tidak dicek

- Diperiksa: seluruh `app.py`, semua template, CSS, JS, tes (dijalankan: 11/11 hijau),
  `.env.example`, `requirements.txt`, Nginx + systemd + sertifikat di VPS (read-only),
  alur live HP+PC, audit axe halaman login.
- **Tidak dicek:** scan kerentanan dependensi (`pip-audit` tidak dijalankan); uji beban/
  race checkout bersamaan (hanya penalaran kode + tes stok negatif); axe di halaman
  sesudah login; ketahanan sesi antar restart worker; backup/retensi DB demo.
- Metode emas: Playwright Firefox 155 (Chromium VM ini tidak menembus proxy egress,
  sesuai catatan `playwright-browser/SKILL.md`).
