// KasirKu — hanya perilaku kecil: sembunyikan kolom uang tunai saat QRIS dipilih.
document.addEventListener("DOMContentLoaded", function () {
  var printBtn = document.getElementById("print-btn");
  if (printBtn) {
    printBtn.addEventListener("click", function () { window.print(); });
  }
  var method = document.getElementById("method");
  var cashField = document.getElementById("cash-field");
  if (!method || !cashField) return;
  function toggle() {
    cashField.style.display = method.value === "qris" ? "none" : "";
  }
  method.addEventListener("change", toggle);
  toggle();
});
