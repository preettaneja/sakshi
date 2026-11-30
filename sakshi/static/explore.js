/* Dashboard extras: asset map, search/filter, sortable columns, CSV export, QR sheet link. Independent of dashboard.js. */
(function () {
  var $ = function (id) { return document.getElementById(id); };
  function esc(s) { return String(s == null ? "" : s).replace(/[&<>"]/g, function (c) { return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]; }); }
  function csv(rows) {
    return rows.map(function (r) { return r.map(function (v) { var s = v == null ? "" : String(v); if (/^[=+\-@\t\r]/.test(s)) s = "'" + s; return '"' + s.replace(/"/g, '""') + '"'; }).join(","); }).join("\r\n");
  }
  function download(name, text) {
    var a = document.createElement("a"); a.href = URL.createObjectURL(new Blob([text], { type: "text/csv;charset=utf-8" })); a.download = name;
    document.body.appendChild(a); a.click(); a.remove(); setTimeout(function () { URL.revokeObjectURL(a.href); }, 2000);
  }
  var api = function (p) { return fetch("/api" + p).then(function (r) { return r.json(); }); };

  /* ---- asset map (schematic: relative positions, not to scale; no external map tiles) */
  function drawMap(assets) {
    var box = $("map"); if (!box) return;
    var pts = assets.filter(function (a) { return a.lat_e6 != null && a.lon_e6 != null; });
    if (!pts.length) { box.innerHTML = '<p class="muted">No asset coordinates recorded yet.</p>'; return; }
    var la = pts.map(function (a) { return a.lat_e6; }), lo = pts.map(function (a) { return a.lon_e6; });
    var la0 = Math.min.apply(null, la), la1 = Math.max.apply(null, la), lo0 = Math.min.apply(null, lo), lo1 = Math.max.apply(null, lo);
    function pos(v, a, b) { return b === a ? 50 : 10 + 80 * (v - a) / (b - a); }
    var pins = pts.map(function (a) {
      var s = a.last_score, cls = s == null ? "c-none" : s >= 4 ? "c-good" : s === 3 ? "c-fair" : "c-poor";
      var tip = a.id + " - " + a.name + ". Condition: " + (s == null ? "not inspected" : s + " of 5") + (a.open_defect ? ". Open defect." : "") + " Click for history.";
      return '<button type="button" class="pin ' + cls + (a.open_defect ? " def" : "") + '" data-id="' + esc(a.id) + '" style="left:' + pos(a.lon_e6, lo0, lo1).toFixed(1) + "%;top:" + (100 - pos(a.lat_e6, la0, la1)).toFixed(1) + '%" data-tip="' + esc(tip) + '" aria-label="' + esc(a.id) + '"><span>' + esc(a.id) + "</span></button>";
    }).join("");
    box.innerHTML = '<div class="map-area">' + pins + '</div><div class="map-key"><span><i class="sw c-good"></i>Good</span><span><i class="sw c-fair"></i>Fair</span><span><i class="sw c-poor"></i>Poor</span><span><i class="sw c-none"></i>Not inspected</span><span><i class="sw ring"></i>Open defect</span><span class="muted">Schematic positions from each asset\'s GPS point</span></div>';
  }
  document.addEventListener("click", function (e) {
    var p = e.target.closest && e.target.closest(".pin"); if (!p) return;
    var row = document.querySelector('#assets tr[data-a="' + p.getAttribute("data-id").replace(/"/g, "") + '"]'); if (row) row.click();
  });

  /* ---- search + filter + sort on the assets table; CSV export */
  var state = { q: "", type: "", cond: "", sortCol: -1, dir: 1 };
  function cellText(tr, i) { var td = tr.children[i]; return td ? td.textContent.trim() : ""; }
  function applyAssets() {
    var tb = $("assets"); if (!tb) return; var rows = Array.prototype.slice.call(tb.querySelectorAll("tr[data-a]")), shown = 0;
    if (state.sortCol >= 0) {
      rows.sort(function (a, b) { var x = cellText(a, state.sortCol), y = cellText(b, state.sortCol), nx = parseFloat(x), ny = parseFloat(y); var c = (!isNaN(nx) && !isNaN(ny) && state.sortCol === 4) ? nx - ny : x.localeCompare(y); return c * state.dir; });
      rows.forEach(function (r) { tb.appendChild(r); });
    }
    rows.forEach(function (r) {
      var t = r.textContent.toLowerCase(), type = cellText(r, 2), sc = cellText(r, 4), ok = true;
      if (state.q && t.indexOf(state.q) < 0) ok = false;
      if (state.type && type !== state.type) ok = false;
      if (state.cond === "poor" && !(sc === "1" || sc === "2")) ok = false;
      if (state.cond === "fair" && sc !== "3") ok = false;
      if (state.cond === "good" && !(sc === "4" || sc === "5")) ok = false;
      r.hidden = !ok; if (ok) shown++;
    });
    var n = $("acount"); if (n) n.textContent = shown + " of " + rows.length + " assets";
  }
  function toolbar(assets) {
    var tbl = $("assets") && $("assets").closest("table"); if (!tbl || $("atools")) return;
    var types = []; assets.forEach(function (a) { var t = a.type.replace("_", " "); if (types.indexOf(t) < 0) types.push(t); });
    tbl.insertAdjacentHTML("beforebegin", '<div class="tools" id="atools"><input type="search" id="aq" placeholder="Search assets (ID, name, type)" aria-label="Search assets">' +
      '<select id="atype" aria-label="Filter by type"><option value="">All types</option>' + types.map(function (t) { return '<option value="' + esc(t) + '">' + esc(t) + "</option>"; }).join("") + "</select>" +
      '<select id="acond" aria-label="Filter by condition"><option value="">Any condition</option><option value="good">Good (4-5)</option><option value="fair">Fair (3)</option><option value="poor">Poor (1-2)</option></select>' +
      '<span class="muted" id="acount"></span><span class="grow"></span><button type="button" class="ghost" id="aexport">Export CSV</button><a class="btn ghost" href="/qr-sheet.html">Print QR labels</a></div>');
    $("aq").addEventListener("input", function (e) { state.q = e.target.value.toLowerCase().trim(); applyAssets(); });
    $("atype").addEventListener("change", function (e) { state.type = e.target.value; applyAssets(); });
    $("acond").addEventListener("change", function (e) { state.cond = e.target.value; applyAssets(); });
    $("aexport").addEventListener("click", function () {
      download("sakshi-assets.csv", csv([["id", "name", "type", "ward", "last_inspected", "last_score", "open_defect"]].concat(assets.map(function (a) { return [a.id, a.name, a.type, a.ward, a.last_inspected, a.last_score, a.open_defect ? "yes" : "no"]; }))));
    });
  }
  function sortable(tbodyId, firstCol) {
    var tb = $(tbodyId); if (!tb) return; var tbl = tb.closest("table"); if (tbl.getAttribute("data-sortable")) return; tbl.setAttribute("data-sortable", "1");
    Array.prototype.forEach.call(tbl.querySelectorAll("th"), function (th, i) {
      th.classList.add("sort"); th.tabIndex = 0; th.setAttribute("role", "button");
      function go() {
        if (tbodyId === "assets") { state.dir = state.sortCol === i ? -state.dir : 1; state.sortCol = i; applyAssets(); }
        else { var rows = Array.prototype.slice.call(tb.querySelectorAll("tr[data-a]")), d = th.getAttribute("data-dir") === "1" ? -1 : 1; th.setAttribute("data-dir", d);
          rows.sort(function (a, b) { return cellText(a, i).localeCompare(cellText(b, i)) * d; }); rows.forEach(function (r) { tb.appendChild(r); }); }
        Array.prototype.forEach.call(tbl.querySelectorAll("th"), function (h) { h.removeAttribute("aria-sort"); });
        th.setAttribute("aria-sort", (tbodyId === "assets" ? state.dir : th.getAttribute("data-dir")) == 1 ? "ascending" : "descending");
      }
      th.addEventListener("click", go); th.addEventListener("keydown", function (e) { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); go(); } });
    });
  }
  function defectsExport(defects) {
    var tbl = $("defects") && $("defects").closest("table"); if (!tbl || $("dexport")) return;
    var h = tbl.previousElementSibling; if (!h || h.tagName !== "H2") return; h.insertAdjacentHTML("beforeend", '<button type="button" class="ghost h2act" id="dexport">Export CSV</button>');
    $("dexport").addEventListener("click", function () {
      download("sakshi-open-defects.csv", csv([["asset_id", "asset_name", "severity", "due_at", "overdue"]].concat(defects.map(function (d) { return [d.asset_id, d.asset_name, d.severity, d.due_at, d.overdue ? "yes" : "no"]; }))));
    });
  }
  function boot() {
    Promise.all([api("/assets"), api("/defects")]).then(function (r) {
      drawMap(r[0]); toolbar(r[0]); defectsExport(r[1]);
      // dashboard.js re-renders tables every minute; wait for the first render, then bind and re-apply on change.
      var t = $("assets"); if (!t) return;
      function bind() { sortable("assets"); sortable("defects"); applyAssets(); }
      new MutationObserver(function () { sortable("assets"); sortable("defects"); applyAssets(); }).observe(t, { childList: true });
      bind();
    }).catch(function () {});
  }
  document.addEventListener("DOMContentLoaded", boot); setInterval(function () { api("/assets").then(drawMap).catch(function () {}); }, 60000);
})();
