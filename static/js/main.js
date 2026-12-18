// KasirKu — perilaku kecil + umpan balik animasi POS.
// Tanpa JS semua konten & alur tetap utuh (form server biasa).
document.addEventListener("DOMContentLoaded", function () {
  var reduced = window.matchMedia("(prefers-reduced-motion: reduce)").matches;

  var printBtn = document.getElementById("print-btn");
  if (printBtn) {
    printBtn.addEventListener("click", function () { window.print(); });
  }

  // --- Tambah ke keranjang: respons seketika + tanda untuk halaman berikutnya ---
  document.querySelectorAll(".add-form").forEach(function (form) {
    form.addEventListener("submit", function () {
      var btn = form.querySelector("button[type=submit]");
      var card = form.closest(".product-card");
      var nameEl = card ? card.querySelector(".product-name") : null;
      var idEl = form.querySelector("input[name=product_id]");
      if (btn && !btn.disabled) {
        btn.classList.add("is-added");
        btn.textContent = "✓ Ditambah";
      }
      if (card) card.classList.add("card-added");
      try {
        sessionStorage.setItem("kasirku-added", JSON.stringify({
          id: idEl ? idEl.value : "",
          name: nameEl ? nameEl.textContent.trim() : "Produk",
          ts: Date.now()
        }));
      } catch (e) { /* sessionStorage mati: alur tetap jalan */ }
    });
  });

  // --- Setelah reload: sorot baris yang baru masuk + denyut total + toast melayang ---
  try {
    var raw = sessionStorage.getItem("kasirku-added");
    if (raw) {
      sessionStorage.removeItem("kasirku-added");
      var added = JSON.parse(raw);
      if (Date.now() - added.ts < 15000) {
        var row = document.querySelector('[data-cart-product="' + added.id + '"]');
        if (row) row.classList.add("just-added");
        var total = document.querySelector(".total-value");
        if (total && !reduced) total.classList.add("total-pulse");
        var toast = document.createElement("div");
        toast.className = "cart-toast";
        toast.setAttribute("role", "status");
        toast.textContent = "✓ " + added.name + " masuk keranjang";
        document.body.appendChild(toast);
        setTimeout(function () {
          toast.classList.add("toast-out");
          setTimeout(function () { toast.remove(); }, 350);
        }, 2400);
      }
    }
  } catch (e) { /* abaikan */ }

  // --- Bayar / hapus / kosongkan: keadaan sibuk agar tidak dobel-klik ---
  document.querySelectorAll(".checkout").forEach(function (form) {
    form.addEventListener("submit", function () {
      var btn = form.querySelector(".btn.pay");
      if (btn) { btn.classList.add("is-busy"); btn.textContent = "Memproses"; }
    });
  });

  // --- Kolom uang tunai: sembunyi saat QRIS, dengan transisi halus ---
  var method = document.getElementById("method");
  var cashField = document.getElementById("cash-field");
  if (!method || !cashField) return;
  var hideTimer = null;
  function toggle() {
    if (method.value === "qris") {
      cashField.classList.add("cash-hidden");
      hideTimer = setTimeout(function () { cashField.style.display = "none"; }, reduced ? 0 : 200);
    } else {
      clearTimeout(hideTimer);
      cashField.style.display = "";
      // paksa reflow agar transisi masuk benar-benar jalan
      void cashField.offsetWidth;
      cashField.classList.remove("cash-hidden");
    }
  }
  method.addEventListener("change", toggle);
  if (method.value === "qris") { cashField.style.display = "none"; cashField.classList.add("cash-hidden"); }
});
