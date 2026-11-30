/* Printable sheet of QR labels, one per asset. Each QR points at that asset's public verify page. */
(function () {
  function esc(s) { return String(s == null ? "" : s).replace(/[&<>"]/g, function (c) { return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]; }); }
  var grid = document.getElementById("grid");
  document.getElementById("print").addEventListener("click", function () { window.print(); });
  fetch("/api/assets").then(function (r) { return r.json(); }).then(function (assets) {
    grid.innerHTML = assets.map(function (a) {
      return '<figure class="qr-card"><img src="/api/qr/' + encodeURIComponent(a.id) + '.svg" alt="QR code for ' + esc(a.id) + '" width="160" height="160">' +
        "<figcaption><b>" + esc(a.id) + "</b><span>" + esc(a.name) + '</span><small>Scan to verify the latest inspection</small><small lang="hi">सत्यापित करने के लिए स्कैन करें</small></figcaption></figure>';
    }).join("") || '<div class="card muted">No assets yet.</div>';
  }).catch(function () { grid.innerHTML = '<div class="card muted">Could not load assets.</div>'; });
})();
