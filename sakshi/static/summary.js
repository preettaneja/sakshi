/* Dashboard summary charts (inline SVG, no libraries, CSP-safe). */
(function () {
  var el = document.getElementById("summary"); if (!el) return;
  var api = function (p) { return fetch("/api" + p).then(function (r) { return r.json(); }); };
  function esc(s) { return String(s == null ? "" : s).replace(/[&<>"]/g, function (c) { return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]; }); }
  function donut(parts, total, centre, label) {
    var R = 54, C = 2 * Math.PI * R, off = 0, segs = "";
    parts.forEach(function (p) {
      if (!p.n) return; var len = C * p.n / total;
      segs += '<circle class="seg ' + p.cls + '" cx="70" cy="70" r="' + R + '" stroke-dasharray="' + len.toFixed(2) + " " + (C - len).toFixed(2) + '" stroke-dashoffset="' + (-off).toFixed(2) + '" transform="rotate(-90 70 70)"><title>' + esc(p.label) + ": " + p.n + "</title></circle>"; off += len;
    });
    return '<svg class="donut" viewBox="0 0 140 140" role="img" aria-label="' + esc(label) + '"><circle class="seg track" cx="70" cy="70" r="' + R + '"/>' + segs +
      '<text x="70" y="68" text-anchor="middle" class="d-num">' + centre + '</text><text x="70" y="86" text-anchor="middle" class="d-lab">' + esc(label) + "</text></svg>";
  }
  function legend(parts, total, noun) {
    return '<ul class="legend">' + parts.map(function (p) { return '<li tabindex="0" data-tip="' + p.n + " of " + total + " " + noun + " (" + Math.round(100 * p.n / (total || 1)) + '%)"><i class="sw ' + p.cls + '"></i><span>' + esc(p.label) + "</span><b>" + p.n + "</b></li>"; }).join("") + "</ul>";
  }
  function bars(rows) {
    var max = Math.max.apply(null, rows.map(function (r) { return r.n; }).concat([1]));
    return '<ul class="bars">' + rows.map(function (r) { return '<li tabindex="0" data-tip="' + r.n + " flag(s) raised by this rule" + '"><span class="b-l">' + esc(r.label) + '</span><span class="b-t"><span class="b-f ' + (r.cls || "") + '" style="width:' + Math.round(100 * r.n / max) + '%"></span></span><b>' + r.n + "</b></li>"; }).join("") + "</ul>";
  }
  function render(assets, defects, flags, st) {
    var cond = [
      { label: "Good (4-5)", cls: "c-good", n: 0 }, { label: "Fair (3)", cls: "c-fair", n: 0 },
      { label: "Poor (1-2)", cls: "c-poor", n: 0 }, { label: "Not inspected", cls: "c-none", n: 0 }];
    assets.forEach(function (a) { var s = a.last_score; if (s == null) cond[3].n++; else if (s >= 4) cond[0].n++; else if (s === 3) cond[1].n++; else cond[2].n++; });
    var healthy = cond[0].n, total = assets.length || 1;
    var over = defects.filter(function (d) { return d.overdue; }).length;
    var dparts = [{ label: "Past deadline", cls: "c-poor", n: over }, { label: "Within deadline", cls: "c-fair", n: defects.length - over }];
    var rules = {}; flags.forEach(function (f) { var k = f.rule.replace(/_/g, " "); rules[k] = (rules[k] || 0) + 1; });
    var rrows = Object.keys(rules).map(function (k) { return { label: k, n: rules[k], cls: "c-poor" }; }).sort(function (a, b) { return b.n - a.n; });
    el.innerHTML =
      '<div class="card sum"><h3>Asset condition</h3><div class="sum-body">' + donut(cond, total, Math.round(100 * healthy / total) + "%", "in good shape") + legend(cond, total, "assets") + "</div></div>" +
      '<div class="card sum"><h3>Open defects</h3><div class="sum-body">' + (defects.length ? donut(dparts, defects.length, defects.length, "open") + legend(dparts, defects.length, "open defects") : '<p class="muted">No open defects.</p>') + "</div></div>" +
      '<div class="card sum"><h3>Risk flags by rule <span class="pill">advisory</span></h3>' + (rrows.length ? bars(rrows) : '<p class="muted">No flags raised.</p>') +
      '<p class="muted sm">' + (st.records || 0) + " signed records checked against " + (st.checkpoints || 0) + " sealed checkpoints.</p></div>";
  }
  function load() {
    Promise.all([api("/assets"), api("/defects"), api("/risk-flags"), api("/stats")]).then(function (r) { render(r[0], r[1], r[2].flags || [], r[3]); }).catch(function () {});
  }
  load(); setInterval(load, 60000);
})();
