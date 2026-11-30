"""KasirKu — web kasir / POS sederhana (Flask + SQLite).

Alur: login kasir -> pilih produk -> keranjang -> bayar tunai / QRIS
SIMULASI -> struk -> stok berkurang otomatis -> laporan harian.

QRIS di sini SIMULASI untuk portofolio: QR dummy ditampilkan, kasir
menandai "sudah dibayar" secara manual. Bukan QRIS asli, tidak ada
payment gateway yang disambungkan.
"""
import hashlib
import hmac
import os
import secrets
import time
from datetime import date, datetime

from flask import (Flask, abort, flash, g, redirect, render_template,
                   request, session, url_for)
from flask_sqlalchemy import SQLAlchemy
from werkzeug.middleware.proxy_fix import ProxyFix
from werkzeug.security import check_password_hash, generate_password_hash

db = SQLAlchemy()

DEMO_EMAIL = "demo@kasir.local"
DEMO_PASSWORD = os.environ.get("DEMO_PASSWORD", "Demo12345!")
DEMO_MAX_PRODUCTS = 20
DEMO_MAX_SALES = 50
DEMO_LIMIT_MSG = ("Akun demo maksimal {batas} {apa}. Data demo direset "
                  "otomatis setiap hari jam 03:00 WIB.")
LOGIN_LIMIT = 5            # percobaan gagal
LOGIN_WINDOW = 15 * 60     # detik
_login_attempts = {}       # (ip, email) -> [timestamp, ...]

# Produk contoh: toko sparepart motor + ATK
SEED_PRODUCTS = [
    ("OLI-001", "Oli Mesin 10W-40 1L", 65000, 24),
    ("BUS-002", "Busi NGK", 18000, 40),
    ("KAM-003", "Kampas Rem Depan", 85000, 15),
    ("RAN-004", "Rantai Motor 428", 120000, 10),
    ("LAM-005", "Lampu LED H4", 95000, 18),
    ("BUK-006", "Buku Tulis A5", 8000, 100),
    ("PUL-007", "Pulpen Gel Hitam", 3500, 200),
    ("PEN-008", "Pensil 2B", 2500, 150),
    ("HAP-009", "Penghapus", 2000, 120),
    ("GAR-010", "Penggaris 30cm", 12000, 60),
]


def create_app(config=None):
    app = Flask(__name__)
    app.config["SQLALCHEMY_DATABASE_URI"] = os.environ.get(
        "DATABASE_URL", "sqlite:///kasir.db")
    app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False
    # SECRET_KEY wajib dari env; kalau tidak ada, acak per proses
    # (tidak ada fallback yang diketahui publik).
    app.config["SECRET_KEY"] = (
        os.environ.get("SECRET_KEY") or secrets.token_hex(32))
    app.config["SESSION_COOKIE_HTTPONLY"] = True
    app.config["SESSION_COOKIE_SAMESITE"] = "Lax"
    app.config["SESSION_COOKIE_SECURE"] = bool(
        os.environ.get("RENDER")
        or os.environ.get("SESSION_COOKIE_SECURE") == "1")
    if config:
        app.config.update(config)
    db.init_app(app)
    # Di balik Nginx (reverse proxy), IP pengunjung asli ada di
    # X-Forwarded-For; tanpa ini remote_addr selalu 127.0.0.1 dan
    # rate limit login mengunci semua orang sekaligus.
    app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1)

    # -- keamanan ------------------------------------------------------
    @app.after_request
    def security_headers(resp):
        resp.headers["X-Frame-Options"] = "DENY"
        resp.headers["X-Content-Type-Options"] = "nosniff"
        resp.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        resp.headers["Content-Security-Policy"] = (
            "default-src 'self'; style-src 'self'; script-src 'self'; "
            "img-src 'self' data:; font-src 'self'; object-src 'none'; "
            "base-uri 'self'; form-action 'self'")
        if app.config.get("SESSION_COOKIE_SECURE"):
            resp.headers["Strict-Transport-Security"] = (
                "max-age=31536000; includeSubDomains")
        return resp

    @app.before_request
    def csrf_protect():
        if request.method == "POST":
            token = request.form.get("csrf_token", "")
            if not token or not hmac.compare_digest(
                    token, session.get("csrf_token", "")):
                abort(400, "Token keamanan tidak valid")

    @app.context_processor
    def inject_csrf():
        if "csrf_token" not in session:
            session["csrf_token"] = secrets.token_hex(16)
        return {"csrf_token": session["csrf_token"]}

    # -- helper --------------------------------------------------------
    def current_user():
        uid = session.get("user_id")
        return db.session.get(User, uid) if uid else None

    def login_required(view):
        def wrapper(*args, **kwargs):
            if not current_user():
                return redirect(url_for("login"))
            return view(*args, **kwargs)
        wrapper.__name__ = view.__name__
        return wrapper

    def rupiah(n):
        return f"{int(n):,}".replace(",", ".")

    app.jinja_env.filters["rupiah"] = rupiah

    def cart():
        return session.setdefault("cart", {})

    def cart_items():
        items, total = [], 0
        for pid, qty in cart().items():
            prod = db.session.get(Product, int(pid))
            if not prod:
                continue
            subtotal = prod.price * qty
            items.append({"product": prod, "qty": qty, "subtotal": subtotal})
            total += subtotal
        return items, total

    # -- auth ----------------------------------------------------------
    @app.route("/login", methods=["GET", "POST"])
    def login():
        if request.method == "POST":
            email = request.form.get("email", "").strip().lower()
            password = request.form.get("password", "")
            key = (request.remote_addr or "?", email)
            now = time.time()
            attempts = [t for t in _login_attempts.get(key, [])
                        if now - t < LOGIN_WINDOW]
            if len(attempts) >= LOGIN_LIMIT:
                flash("Terlalu banyak percobaan gagal. Coba lagi 15 menit.",
                      "error")
                return render_template("login.html")
            user = User.query.filter_by(email=email).first()
            if user and check_password_hash(user.password_hash, password):
                _login_attempts.pop(key, None)
                session.clear()
                session["user_id"] = user.id
                return redirect(url_for("kasir"))
            attempts.append(now)
            _login_attempts[key] = attempts
            flash("Email atau password salah", "error")
        return render_template("login.html")

    @app.route("/login/demo", methods=["POST"])
    def login_demo():
        # Login demo di sisi server: password demo tidak pernah
        # dikirim ke browser (dulu ada sebagai hidden input di HTML).
        user = User.query.filter_by(email=DEMO_EMAIL).first()
        if not user:
            flash("Akun demo belum dibuat", "error")
            return redirect(url_for("login"))
        session.clear()
        session["user_id"] = user.id
        return redirect(url_for("kasir"))

    @app.route("/logout")
    def logout():
        session.clear()
        return redirect(url_for("login"))

    @app.route("/")
    def index():
        return redirect(url_for("kasir" if current_user() else "login"))

    # -- kasir / POS ---------------------------------------------------
    @app.route("/kasir")
    @login_required
    def kasir():
        user = current_user()
        q = request.args.get("q", "").strip()
        query = Product.query.filter_by(user_id=user.id)
        if q:
            like = f"%{q}%"
            query = query.filter(
                db.or_(Product.name.ilike(like), Product.sku.ilike(like)))
        products = query.order_by(Product.name).all()
        items, total = cart_items()
        return render_template("kasir.html", products=products,
                               items=items, total=total, q=q)

    @app.route("/cart/add", methods=["POST"])
    @login_required
    def cart_add():
        user = current_user()
        try:
            pid = int(request.form.get("product_id", 0))
            qty = int(request.form.get("qty", 1))
        except ValueError:
            flash("Jumlah tidak valid", "error")
            return redirect(url_for("kasir"))
        prod = Product.query.filter_by(id=pid, user_id=user.id).first()
        if not prod or qty < 1:
            flash("Produk tidak ditemukan", "error")
            return redirect(url_for("kasir"))
        c = cart()
        c[str(pid)] = c.get(str(pid), 0) + qty
        session["cart"] = c
        return redirect(url_for("kasir"))

    @app.route("/cart/remove", methods=["POST"])
    @login_required
    def cart_remove():
        c = cart()
        c.pop(request.form.get("product_id", ""), None)
        session["cart"] = c
        return redirect(url_for("kasir"))

    @app.route("/cart/clear", methods=["POST"])
    @login_required
    def cart_clear():
        session["cart"] = {}
        return redirect(url_for("kasir"))

    # -- checkout ------------------------------------------------------
    @app.route("/checkout", methods=["POST"])
    @login_required
    def checkout():
        user = current_user()
        items, total = cart_items()
        if not items:
            flash("Keranjang masih kosong", "error")
            return redirect(url_for("kasir"))
        if (user.email == DEMO_EMAIL
                and Sale.query.filter_by(user_id=user.id).count()
                >= DEMO_MAX_SALES):
            flash(DEMO_LIMIT_MSG.format(batas=DEMO_MAX_SALES,
                                        apa="transaksi"), "error")
            return redirect(url_for("kasir"))
        method = request.form.get("method", "tunai")
        if method not in ("tunai", "qris"):
            flash("Metode bayar tidak dikenal", "error")
            return redirect(url_for("kasir"))
        try:
            cash = int(request.form.get("cash_received") or 0)
        except ValueError:
            cash = 0
        if method == "tunai" and cash < total:
            flash("Uang yang diterima kurang dari total belanja", "error")
            return render_template("kasir.html", products=_products(user),
                                   items=items, total=total, q="")
        # Stok tunai dikurangi sekarang; stok QRIS baru dikurangi saat
        # pelanggan dikonfirmasi bayar (qris_paid), supaya penjualan
        # QRIS yang batal tidak mengunci stok. Untuk QRIS, cek saja
        # ketersediaan stok di sini (tanpa mengurangi).
        if method == "tunai":
            # Kurangi stok secara atomik: hanya berhasil bila stok cukup.
            for it in items:
                rows = db.session.execute(
                    db.update(Product).where(
                        Product.id == it["product"].id,
                        Product.user_id == user.id,
                        Product.stock >= it["qty"],
                    ).values(stock=Product.stock - it["qty"])
                ).rowcount
                if rows == 0:
                    db.session.rollback()
                    flash(f"Stok tidak cukup untuk {it['product'].name}",
                          "error")
                    return render_template("kasir.html",
                                           products=_products(user),
                                           items=items, total=total, q="")
        else:
            for it in items:
                prod = db.session.get(Product, it["product"].id)
                if (not prod or prod.user_id != user.id
                        or prod.stock < it["qty"]):
                    flash(f"Stok tidak cukup untuk {it['product'].name}",
                          "error")
                    return render_template("kasir.html",
                                           products=_products(user),
                                           items=items, total=total, q="")
        sale = Sale(user_id=user.id, total=total, method=method,
                    cash_received=cash if method == "tunai" else 0,
                    change=cash - total if method == "tunai" else 0,
                    status="lunas" if method == "tunai" else "menunggu")
        db.session.add(sale)
        db.session.flush()
        for it in items:
            db.session.add(SaleItem(
                sale_id=sale.id, product_id=it["product"].id,
                name=it["product"].name, price=it["product"].price,
                qty=it["qty"], subtotal=it["subtotal"]))
        db.session.commit()
        session["cart"] = {}
        return redirect(url_for("struk", sale_id=sale.id))

    def _products(user):
        return Product.query.filter_by(user_id=user.id).order_by(
            Product.name).all()

    @app.route("/sale/<int:sale_id>/qris-paid", methods=["POST"])
    @login_required
    def qris_paid(sale_id):
        sale = Sale.query.filter_by(id=sale_id,
                                    user_id=current_user().id).first_or_404()
        if sale.method == "qris" and sale.status == "menunggu":
            # Stok baru dikurangi di sini (atomik, hanya bila stok
            # cukup). Bila stok sudah habis, penjualan tetap menunggu.
            for it in sale.items:
                rows = db.session.execute(
                    db.update(Product).where(
                        Product.id == it.product_id,
                        Product.user_id == sale.user_id,
                        Product.stock >= it.qty,
                    ).values(stock=Product.stock - it.qty)
                ).rowcount
                if rows == 0:
                    db.session.rollback()
                    flash(f"Stok tidak cukup untuk {it.name}", "error")
                    return redirect(url_for("struk", sale_id=sale.id))
            sale.status = "lunas"
            db.session.commit()
        return redirect(url_for("struk", sale_id=sale.id))

    # -- struk ---------------------------------------------------------
    @app.route("/struk/<int:sale_id>")
    @login_required
    def struk(sale_id):
        sale = Sale.query.filter_by(id=sale_id,
                                    user_id=current_user().id).first_or_404()
        qr = _qr_pattern(sale.id)
        return render_template("struk.html", sale=sale, qr=qr)

    def _qr_pattern(seed):
        # Pola QR dummy (SIMULASI): 21x21 dari hash id struk.
        digest = hashlib.sha256(f"kasirku-sim-{seed}".encode()).digest()
        bits = "".join(f"{b:08b}" for b in digest)
        cells = [bits[i % len(bits)] == "1" for i in range(21 * 21)]
        return [cells[i * 21:(i + 1) * 21] for i in range(21)]

    # -- laporan -------------------------------------------------------
    @app.route("/laporan")
    @login_required
    def laporan():
        user = current_user()
        today = date.today()
        start = datetime(today.year, today.month, today.day)
        sales = (Sale.query.filter_by(user_id=user.id)
                 .filter(Sale.created_at >= start)
                 .order_by(Sale.created_at.desc()).all())
        total = sum(s.total for s in sales)
        best = {}
        for s in sales:
            for it in s.items:
                best[it.name] = best.get(it.name, 0) + it.qty
        top = sorted(best.items(), key=lambda kv: -kv[1])[:5]
        per_kasir = {}
        for s in sales:
            per_kasir[s.user.name] = per_kasir.get(s.user.name, 0) + s.total
        return render_template("laporan.html", sales=sales, total=total,
                               top=top, per_kasir=per_kasir, today=today)

    # -- produk --------------------------------------------------------
    @app.route("/produk")
    @login_required
    def produk():
        return render_template("produk.html",
                               products=_products(current_user()))

    @app.route("/produk/tambah", methods=["POST"])
    @login_required
    def produk_tambah():
        user = current_user()
        name = request.form.get("name", "").strip()
        sku = request.form.get("sku", "").strip().upper()
        try:
            price = int(request.form.get("price") or 0)
            stock = int(request.form.get("stock") or 0)
        except ValueError:
            flash("Harga atau stok tidak valid", "error")
            return redirect(url_for("produk"))
        if not name or not sku or price < 0 or stock < 0:
            flash("Isi nama, SKU, harga dan stok dengan benar", "error")
            return redirect(url_for("produk"))
        if Product.query.filter_by(user_id=user.id, sku=sku).first():
            flash("SKU sudah dipakai", "error")
            return redirect(url_for("produk"))
        if (user.email == DEMO_EMAIL
                and Product.query.filter_by(user_id=user.id).count()
                >= DEMO_MAX_PRODUCTS):
            flash(DEMO_LIMIT_MSG.format(batas=DEMO_MAX_PRODUCTS,
                                        apa="produk"), "error")
            return redirect(url_for("produk"))
        db.session.add(Product(user_id=user.id, sku=sku, name=name,
                               price=price, stock=stock))
        db.session.commit()
        return redirect(url_for("produk"))

    # -- CLI -----------------------------------------------------------
    @app.cli.command("reset-demo")
    def reset_demo_command():
        # Hapus SEMUA data milik demo saja, lalu isi ulang produk contoh.
        # Aman dijalankan berulang: jalankan kedua kali hasilnya sama.
        with app.app_context():
            demo = User.query.filter_by(email=DEMO_EMAIL).first()
            if demo:
                sale_ids = [s.id for s in Sale.query.filter_by(
                    user_id=demo.id).all()]
                if sale_ids:
                    SaleItem.query.filter(
                        SaleItem.sale_id.in_(sale_ids)).delete(
                            synchronize_session=False)
                Sale.query.filter_by(user_id=demo.id).delete()
                Product.query.filter_by(user_id=demo.id).delete()
                db.session.commit()
            seed_demo()
        print("Akun demo direset: produk contoh kembali 10.")

    @app.cli.command("init-db")
    def init_db_command():
        import click
        seed = click.confirm("Seed akun demo + produk contoh?", default=False)
        with app.app_context():
            db.create_all()
            if seed:
                seed_demo()
        print("Database siap.")

    return app


# -- models ------------------------------------------------------------
class User(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    email = db.Column(db.String(120), unique=True, nullable=False)
    name = db.Column(db.String(80), nullable=False)
    password_hash = db.Column(db.String(200), nullable=False)

    def set_password(self, password):
        self.password_hash = generate_password_hash(password)


class Product(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    sku = db.Column(db.String(20), nullable=False)
    name = db.Column(db.String(120), nullable=False)
    price = db.Column(db.Integer, nullable=False)  # rupiah
    stock = db.Column(db.Integer, nullable=False, default=0)


class Sale(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    total = db.Column(db.Integer, nullable=False)
    method = db.Column(db.String(10), nullable=False)  # tunai | qris
    cash_received = db.Column(db.Integer, nullable=False, default=0)
    change = db.Column(db.Integer, nullable=False, default=0)
    status = db.Column(db.String(20), nullable=False, default="lunas")
    created_at = db.Column(db.DateTime, nullable=False,
                           default=datetime.utcnow)
    user = db.relationship("User")
    items = db.relationship("SaleItem", backref="sale", lazy=True)


class SaleItem(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    sale_id = db.Column(db.Integer, db.ForeignKey("sale.id"), nullable=False)
    product_id = db.Column(db.Integer, nullable=False)
    name = db.Column(db.String(120), nullable=False)
    price = db.Column(db.Integer, nullable=False)
    qty = db.Column(db.Integer, nullable=False)
    subtotal = db.Column(db.Integer, nullable=False)


def seed_demo():
    """Akun demo + produk contoh, data terisolasi per user."""
    demo = User.query.filter_by(email=DEMO_EMAIL).first()
    if not demo:
        demo = User(email=DEMO_EMAIL, name="Kasir Demo")
        demo.set_password(DEMO_PASSWORD)
        db.session.add(demo)
        db.session.commit()
    if Product.query.filter_by(user_id=demo.id).count() == 0:
        for sku, name, price, stock in SEED_PRODUCTS:
            db.session.add(Product(user_id=demo.id, sku=sku, name=name,
                                   price=price, stock=stock))
        db.session.commit()


if __name__ == "__main__":
    create_app().run(debug=os.environ.get("FLASK_DEBUG") == "1")
