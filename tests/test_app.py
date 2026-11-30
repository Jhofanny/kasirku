"""Unittest KasirKu — alur kasir end-to-end (tanpa browser)."""
import os
import unittest

os.environ["SECRET_KEY"] = "test-secret-kasirku"

import app as appmod  # noqa: E402


class KasirTestCase(unittest.TestCase):
    def setUp(self):
        self.app = appmod.create_app(
            {
                "TESTING": True,
                "SQLALCHEMY_DATABASE_URI": "sqlite:///:memory:",
                "SECRET_KEY": "test-secret-kasirku",
                "WTF_CSRF_ENABLED": True,
            }
        )
        self.client = self.app.test_client()
        with self.app.app_context():
            appmod.db.create_all()
            appmod.seed_demo()

    def tearDown(self):
        with self.app.app_context():
            appmod.db.session.remove()
            appmod.db.drop_all()

    # -- helpers ---------------------------------------------------------
    def _csrf(self):
        resp = self.client.get("/login")
        self.assertEqual(resp.status_code, 200)
        with self.client.session_transaction() as sess:
            return sess["csrf_token"]

    def login_demo(self):
        token = self._csrf()
        resp = self.client.post(
            "/login",
            data={"email": "demo@kasir.local", "password": "Demo12345!",
                  "csrf_token": token},
            follow_redirects=False,
        )
        self.assertEqual(resp.status_code, 302, resp.get_data(as_text=True))
        return resp

    def add_product(self, sku, name="Produk Tes", price=10000, stock=100):
        token = self._csrf()
        return self.client.post(
            "/produk/tambah",
            data={"sku": sku, "name": name, "price": price, "stock": stock,
                  "csrf_token": token},
            follow_redirects=False,
        )

    def login_as(self, email, password):
        token = self._csrf()
        resp = self.client.post(
            "/login",
            data={"email": email, "password": password,
                  "csrf_token": token},
            follow_redirects=False,
        )
        self.assertEqual(resp.status_code, 302, resp.get_data(as_text=True))
        return resp

    def make_user(self, email, name="Lain"):
        with self.app.app_context():
            u = appmod.User(email=email, name=name)
            u.set_password("Lain12345!")
            appmod.db.session.add(u)
            appmod.db.session.commit()
            return u.id

    def demo_product_count(self):
        with self.app.app_context():
            demo = appmod.User.query.filter_by(
                email="demo@kasir.local").first()
            return appmod.Product.query.filter_by(
                user_id=demo.id).count()

    def demo_sale_count(self):
        with self.app.app_context():
            demo = appmod.User.query.filter_by(
                email="demo@kasir.local").first()
            return appmod.Sale.query.filter_by(user_id=demo.id).count()

    def one_sale(self, product_id=7, qty=1, cash=10000):
        self.add_to_cart(product_id, qty)
        resp = self.checkout("tunai", cash)
        self.assertEqual(resp.status_code, 302,
                         resp.get_data(as_text=True))
        self.assertIn("/struk/", resp.headers["Location"])
        return resp

    def add_to_cart(self, product_id, qty=1):
        token = self._csrf()
        return self.client.post(
            "/cart/add",
            data={"product_id": product_id, "qty": qty, "csrf_token": token},
            follow_redirects=False,
        )

    def checkout(self, method="tunai", cash=0):
        token = self._csrf()
        return self.client.post(
            "/checkout",
            data={"method": method, "cash_received": cash,
                  "csrf_token": token},
            follow_redirects=False,
        )

    # -- tests -----------------------------------------------------------
    def test_login_berhasil(self):
        self.login_demo()
        resp = self.client.get("/kasir")
        self.assertEqual(resp.status_code, 200)
        self.assertIn("Kasir", resp.get_data(as_text=True))

    def test_login_gagal_password_salah(self):
        token = self._csrf()
        resp = self.client.post(
            "/login",
            data={"email": "demo@kasir.local", "password": "salah",
                  "csrf_token": token},
        )
        self.assertEqual(resp.status_code, 200)
        self.assertIn("Email atau password salah",
                      resp.get_data(as_text=True))

    def test_kasir_butuh_login(self):
        resp = self.client.get("/kasir", follow_redirects=False)
        self.assertEqual(resp.status_code, 302)
        self.assertIn("/login", resp.headers["Location"])

    def test_tambah_ke_keranjang(self):
        self.login_demo()
        resp = self.add_to_cart(1, 2)
        self.assertEqual(resp.status_code, 302)
        resp = self.client.get("/kasir")
        html = resp.get_data(as_text=True)
        self.assertIn("Oli Mesin 10W-40", html)
        self.assertIn("130.000", html)  # 2 x 65.000

    def test_checkout_tunai_kembalian_benar(self):
        self.login_demo()
        self.add_to_cart(1, 1)  # 65.000
        resp = self.checkout("tunai", 100000)
        self.assertEqual(resp.status_code, 302)
        location = resp.headers["Location"]
        self.assertIn("/struk/", location)
        resp = self.client.get(location)
        html = resp.get_data(as_text=True)
        self.assertIn("35.000", html)  # kembalian 100.000 - 65.000
        self.assertIn("Lunas", html)
        with self.app.app_context():
            prod = appmod.Product.query.get(1)
            self.assertEqual(prod.stock, 23)  # stok berkurang 24 -> 23

    def test_checkout_tunai_uang_kurang_ditolak(self):
        self.login_demo()
        self.add_to_cart(1, 1)
        resp = self.checkout("tunai", 50000)
        self.assertEqual(resp.status_code, 200)
        self.assertIn("Uang yang diterima kurang",
                      resp.get_data(as_text=True))
        with self.app.app_context():
            self.assertEqual(appmod.Product.query.get(1).stock, 24)

    def test_checkout_tidak_bisa_bikin_stok_negatif(self):
        self.login_demo()
        # produk 4 (Rantai Motor) stok 10, coba beli 11
        self.add_to_cart(4, 11)
        resp = self.checkout("tunai", 2000000)
        self.assertEqual(resp.status_code, 200)
        self.assertIn("Stok tidak cukup", resp.get_data(as_text=True))
        with self.app.app_context():
            self.assertEqual(appmod.Product.query.get(4).stock, 10)
            self.assertEqual(appmod.Sale.query.count(), 0)

    def test_qris_simulasi(self):
        self.login_demo()
        self.add_to_cart(2, 2)  # 2 x 18.000 = 36.000
        resp = self.checkout("qris", 0)
        self.assertEqual(resp.status_code, 302)
        location = resp.headers["Location"]
        resp = self.client.get(location)
        html = resp.get_data(as_text=True)
        self.assertIn("Menunggu pembayaran", html)
        self.assertIn("SIMULASI", html)
        self.assertIn("QRIS", html)
        # kasir menandai sudah dibayar
        sale_id = int(location.rsplit("/", 1)[1])
        token = self._csrf()
        resp = self.client.post(
            f"/sale/{sale_id}/qris-paid",
            data={"csrf_token": token}, follow_redirects=False,
        )
        self.assertEqual(resp.status_code, 302)
        resp = self.client.get(location)
        self.assertIn("Lunas", resp.get_data(as_text=True))

    def test_qris_tidak_kurangi_stok_sebelum_bayar(self):
        self.login_demo()
        self.add_to_cart(2, 2)  # 2 x 18.000 = 36.000
        resp = self.checkout("qris", 0)
        self.assertEqual(resp.status_code, 302)
        location = resp.headers["Location"]
        sale_id = int(location.rsplit("/", 1)[1])
        with self.app.app_context():
            # stok belum berkurang, penjualan masih menunggu
            self.assertEqual(appmod.Product.query.get(2).stock, 40)
            self.assertEqual(appmod.Sale.query.get(sale_id).status,
                             "menunggu")
        # kasir menandai sudah dibayar -> stok baru berkurang
        token = self._csrf()
        resp = self.client.post(
            f"/sale/{sale_id}/qris-paid",
            data={"csrf_token": token}, follow_redirects=False,
        )
        self.assertEqual(resp.status_code, 302)
        with self.app.app_context():
            self.assertEqual(appmod.Product.query.get(2).stock, 38)
            self.assertEqual(appmod.Sale.query.get(sale_id).status, "lunas")

    def test_qris_paid_gagal_bila_stok_habis(self):
        self.login_demo()
        self.add_to_cart(2, 2)
        resp = self.checkout("qris", 0)
        sale_id = int(resp.headers["Location"].rsplit("/", 1)[1])
        with self.app.app_context():
            # stok habis sebelum pelanggan bayar
            prod = appmod.Product.query.get(2)
            prod.stock = 0
            appmod.db.session.commit()
        token = self._csrf()
        resp = self.client.post(
            f"/sale/{sale_id}/qris-paid",
            data={"csrf_token": token}, follow_redirects=True,
        )
        self.assertEqual(resp.status_code, 200)
        self.assertIn("Menunggu pembayaran", resp.get_data(as_text=True))
        with self.app.app_context():
            self.assertEqual(appmod.Sale.query.get(sale_id).status,
                             "menunggu")
            self.assertEqual(appmod.Product.query.get(2).stock, 0)

    def test_login_demo_route_tanpa_password(self):
        # halaman login tidak lagi memuat password demo
        resp = self.client.get("/login")
        html = resp.get_data(as_text=True)
        self.assertNotIn("Demo12345!", html)
        self.assertIn("/login/demo", html)
        # tombol demo login lewat server, tanpa password di form
        token = self._csrf()
        resp = self.client.post(
            "/login/demo", data={"csrf_token": token},
            follow_redirects=False,
        )
        self.assertEqual(resp.status_code, 302)
        self.assertIn("/kasir", resp.headers["Location"])
        resp = self.client.get("/kasir")
        self.assertEqual(resp.status_code, 200)

    def test_rate_limit_per_ip_di_balik_proxy(self):
        # 5x gagal dari IP 1.1.1.1 -> percobaan ke-6 diblokir
        for _ in range(5):
            token = self._csrf()
            self.client.post(
                "/login",
                data={"email": "demo@kasir.local", "password": "salah",
                      "csrf_token": token},
                headers={"X-Forwarded-For": "1.1.1.1"},
            )
        token = self._csrf()
        resp = self.client.post(
            "/login",
            data={"email": "demo@kasir.local",
                  "password": "Demo12345!", "csrf_token": token},
            headers={"X-Forwarded-For": "1.1.1.1"},
        )
        self.assertEqual(resp.status_code, 200)
        self.assertIn("Terlalu banyak percobaan gagal",
                      resp.get_data(as_text=True))
        # IP lain tidak ikut terkunci
        token = self._csrf()
        resp = self.client.post(
            "/login",
            data={"email": "demo@kasir.local",
                  "password": "Demo12345!", "csrf_token": token},
            headers={"X-Forwarded-For": "2.2.2.2"},
            follow_redirects=False,
        )
        self.assertEqual(resp.status_code, 302)
        self.assertIn("/kasir", resp.headers["Location"])

    def test_laporan_harian(self):
        self.login_demo()
        self.add_to_cart(1, 1)
        self.checkout("tunai", 100000)
        self.add_to_cart(2, 3)
        self.checkout("tunai", 100000)
        resp = self.client.get("/laporan")
        html = resp.get_data(as_text=True)
        self.assertIn("119.000", html)  # 65.000 + 54.000
        self.assertIn("Busi NGK", html)  # produk terlaris (3 pcs)

    def test_csrf_ditolak_tanpa_token(self):
        self.login_demo()
        resp = self.client.post(
            "/cart/add", data={"product_id": 1, "qty": 1},
            follow_redirects=False,
        )
        self.assertEqual(resp.status_code, 400)

    def test_produk_hanya_milik_sendiri(self):
        # user kedua tidak melihat produk demo
        with self.app.app_context():
            u = appmod.User(email="lain@kasir.local", name="Lain")
            u.set_password("Lain12345!")
            appmod.db.session.add(u)
            appmod.db.session.commit()
        token = self._csrf()
        self.client.post(
            "/login",
            data={"email": "lain@kasir.local", "password": "Lain12345!",
                  "csrf_token": token},
        )
        resp = self.client.get("/kasir")
        self.assertNotIn("Oli Mesin 10W-40", resp.get_data(as_text=True))


    # -- reset-demo + batas data demo ------------------------------------
    def test_reset_demo_menghapus_data_demo_dan_kembalikan_10_produk(self):
        self.login_demo()
        # data demo: 1 produk tambahan + 1 transaksi
        self.add_product("TAM-001", "Produk Tambahan")
        self.one_sale()
        self.assertEqual(self.demo_product_count(), 11)
        self.assertEqual(self.demo_sale_count(), 1)
        # data user lain: 1 produk, harus tetap ada setelah reset
        other_id = self.make_user("lain@kasir.local")
        with self.app.app_context():
            appmod.db.session.add(appmod.Product(
                user_id=other_id, sku="LAI-001", name="Produk Lain",
                price=5000, stock=5))
            appmod.db.session.commit()
        runner = self.app.test_cli_runner()
        result = runner.invoke(args=["reset-demo"])
        self.assertEqual(result.exit_code, 0, result.output)
        self.assertEqual(self.demo_product_count(), 10)
        self.assertEqual(self.demo_sale_count(), 0)
        with self.app.app_context():
            self.assertEqual(appmod.SaleItem.query.count(), 0)
            self.assertIsNotNone(appmod.User.query.filter_by(
                email="lain@kasir.local").first())
            self.assertEqual(
                appmod.Product.query.filter_by(
                    user_id=other_id).count(), 1)
            names = sorted(p.name for p in appmod.Product.query.filter_by(
                user_id=appmod.User.query.filter_by(
                    email="demo@kasir.local").first().id).all())
            self.assertEqual(names, sorted(n for _, n, _, _ in
                                           appmod.SEED_PRODUCTS))
        # idempotent: dijalankan lagi, tetap 10 produk contoh
        result = runner.invoke(args=["reset-demo"])
        self.assertEqual(result.exit_code, 0, result.output)
        self.assertEqual(self.demo_product_count(), 10)
        self.assertEqual(self.demo_sale_count(), 0)

    def test_demo_maksimal_20_produk(self):
        self.login_demo()
        for i in range(10):  # 10 contoh + 10 baru = 20
            resp = self.add_product(f"BAR-{i:03d}", f"Barang {i}")
            self.assertEqual(resp.status_code, 302)
        self.assertEqual(self.demo_product_count(), 20)
        resp = self.client.post(
            "/produk/tambah",
            data={"sku": "BAR-999", "name": "Barang 21", "price": 1000,
                  "stock": 1, "csrf_token": self._csrf()},
            follow_redirects=True,
        )
        self.assertEqual(resp.status_code, 200)
        self.assertIn("Akun demo maksimal 20 produk",
                      resp.get_data(as_text=True))
        self.assertEqual(self.demo_product_count(), 20)

    def test_demo_maksimal_50_sale(self):
        self.login_demo()
        for _ in range(50):
            self.one_sale(product_id=7, qty=1, cash=10000)
        self.assertEqual(self.demo_sale_count(), 50)
        self.add_to_cart(7, 1)
        resp = self.checkout("tunai", 10000)
        self.assertEqual(resp.status_code, 302)
        self.assertIn("/kasir", resp.headers["Location"])
        resp = self.client.get("/kasir")
        self.assertIn("Akun demo maksimal 50 transaksi",
                      resp.get_data(as_text=True))
        self.assertEqual(self.demo_sale_count(), 50)

    def test_user_non_demo_boleh_lewati_batas(self):
        other_id = self.make_user("lain@kasir.local")
        with self.app.app_context():
            demo = appmod.User.query.filter_by(
                email="demo@kasir.local").first()
            for i in range(20):
                appmod.db.session.add(appmod.Product(
                    user_id=other_id, sku=f"LAI-{i:03d}",
                    name=f"Produk Lain {i}", price=1000, stock=100))
            prod = appmod.Product.query.filter_by(
                user_id=demo.id).first()
            for _ in range(50):
                sale = appmod.Sale(user_id=other_id, total=3500,
                                   method="tunai", cash_received=10000,
                                   change=6500, status="lunas")
                appmod.db.session.add(sale)
                appmod.db.session.flush()
                appmod.db.session.add(appmod.SaleItem(
                    sale_id=sale.id, product_id=prod.id, name=prod.name,
                    price=prod.price, qty=1, subtotal=prod.price))
            appmod.db.session.commit()
        self.login_as("lain@kasir.local", "Lain12345!")
        # produk ke-21 user non-demo tetap boleh
        resp = self.add_product("LAI-999", "Produk Lain 21")
        self.assertEqual(resp.status_code, 302)
        with self.app.app_context():
            self.assertEqual(appmod.Product.query.filter_by(
                user_id=other_id).count(), 21)
        # checkout ke-51 user non-demo tetap boleh (produk demo dipakai
        # sebagai isi keranjang tidak relevan; pakai produk sendiri)
        with self.app.app_context():
            own = appmod.Product.query.filter_by(
                user_id=other_id, sku="LAI-000").first()
            own_id, own_stock = own.id, own.stock
        self.add_to_cart(own_id, 1)
        resp = self.checkout("tunai", 10000)
        self.assertEqual(resp.status_code, 302)
        self.assertIn("/struk/", resp.headers["Location"])
        with self.app.app_context():
            self.assertEqual(appmod.Sale.query.filter_by(
                user_id=other_id).count(), 51)


if __name__ == "__main__":
    unittest.main()
