/* Shared page chrome: top bar, header/nav and footer, so every page stays consistent. */
(function () {
  var GH = "https://github.com/preettaneja/sakshi", DOCS = GH + "/blob/main/docs/";
  var L = "hi"; try { L = localStorage.getItem("sakshi-lang") || "hi"; } catch (e) { /* private mode */ }
  document.documentElement.setAttribute("data-lang", L);
  var page = document.body.getAttribute("data-page") || "", sub = document.body.getAttribute("data-sub") || "";
  function link(href, text, key, ext, tip) {
    return '<a href="' + href + '"' + (tip ? ' data-tip="' + tip + '"' : "") + (key === page ? ' class="on" aria-current="page"' : "") + (ext ? ' target="_blank" rel="noopener"' : "") + ">" + text + "</a>";
  }
  var top = '<div class="topbar"><div class="wrap"><span class="tag"><b>Build 2036</b><span>Digital Infrastructure track &middot; working prototype</span></span>' +
    '<span class="tb-r"><span class="live"><i class="dot on"></i> Public ledger live</span><a href="' + GH + '" target="_blank" rel="noopener">Open source (MIT)</a></span></div></div>';
  var lang = (page === "verify" || page === "inspector") ? '<span class="langsw" role="group" aria-label="Language"><button type="button" data-l="en">EN</button><button type="button" data-l="hi" lang="hi">हिं</button></span>' : "";
  var net = page === "inspector" ? '<span class="netpill" id="net"><span class="dot"></span> <span id="netTxt">offline</span></span>' : "";
  var head = '<header class="site"><div class="wrap"><a class="brand" href="/"><img src="icon.svg" alt="" width="30" height="30"><span><b>Sakshi</b><span class="hi" lang="hi">साक्षी</span><small>' + (sub || "public asset proof ledger") + "</small></span></a>" +
    '<nav aria-label="Main">' + link("/", "Public ledger", "ledger", 0, "Live dashboard: assets, defects, checkpoints") + link("/verify.html#/a/RD-0001", "Verify a record", "verify", 0, "Check any record yourself, no login") + link("/inspector.html", "Field app", "inspector", 0, "Offline-first app for inspectors") +
    link("/docs", "API", "api", 0, "Open API reference") + link(GH, "GitHub", "gh", true, "Source code, MIT licence") + net + lang + "</nav></div></header>";
  var foot = '<footer class="site"><div class="wrap"><div class="f-grid">' +
    '<div class="f-brand"><a class="brand" href="/"><img src="icon.svg" alt="" width="30" height="30"><span><b>Sakshi</b><span class="hi" lang="hi">साक्षी</span></span></a>' +
    "<p>A public proof ledger for public assets. Inspections are signed on the inspector's phone, chained into a tamper-evident ledger and checkable by anyone, without logging in.</p></div>" +
    '<div><h3>Product</h3><ul><li><a href="/">Public ledger</a></li><li><a href="/verify.html#/a/RD-0001">Verify a record</a></li><li><a href="/inspector.html">Field app</a></li><li><a href="/qr-sheet.html">Printable QR labels</a></li><li><a href="/docs">API reference</a></li></ul></div>' +
    '<div><h3>Trust</h3><ul><li><a href="' + DOCS + 'THREAT_MODEL.md" target="_blank" rel="noopener">Threat model &amp; limits</a></li><li><a href="' + DOCS + 'DPI.md" target="_blank" rel="noopener">DPI alignment</a></li><li><a href="' + DOCS + 'PILOT_INDORE.md" target="_blank" rel="noopener">Indore pilot plan</a></li><li><a href="' + GH + '/tree/main/witness" target="_blank" rel="noopener">External witness log</a></li></ul></div>' +
    '<div><h3>Project</h3><ul><li><a href="' + GH + '" target="_blank" rel="noopener">Source on GitHub</a></li><li><a href="' + GH + '/blob/main/LICENSE" target="_blank" rel="noopener">MIT licence</a></li><li><a href="' + GH + '/issues" target="_blank" rel="noopener">Report an issue</a></li></ul></div>' +
    '</div><div class="f-base"><span>&copy; 2026 Sakshi &middot; Built for Build 2036 (Hack2skill)</span><span>Risk flags are rule-based and advisory, not machine learning. Records are evidence, not verdicts.</span></div></div></footer>';
  document.body.insertAdjacentHTML("afterbegin", '<a class="skip" href="#main">Skip to content</a>' + top + head);
  var mainEl = document.querySelector("main"); if (mainEl) { mainEl.id = "main"; }
  function mark() { var cur = document.documentElement.getAttribute("data-lang"); Array.prototype.forEach.call(document.querySelectorAll(".langsw button"), function (b) { var on = b.getAttribute("data-l") === cur; b.classList.toggle("on", on); b.setAttribute("aria-pressed", on ? "true" : "false"); }); }
  document.addEventListener("click", function (e) {
    var b = e.target.closest && e.target.closest(".langsw button"); if (!b) return;
    var l = b.getAttribute("data-l"); document.documentElement.setAttribute("data-lang", l);
    try { localStorage.setItem("sakshi-lang", l); } catch (err) { /* ignore */ }
    mark(); window.dispatchEvent(new Event("sakshi-lang"));
  });
  mark();
  document.addEventListener("DOMContentLoaded", function () { document.body.insertAdjacentHTML("beforeend", foot); });
})();
