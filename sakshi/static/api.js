/* API reference built live from /openapi.json, so it can never drift from the code. */
const $ = id => document.getElementById(id);
const esc = s => String(s == null ? "" : s).replace(/[&<>"]/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
$("base").textContent = location.origin;
const DESC = {
  "GET /api/assets": "List every asset with its latest condition and open defects.",
  "GET /api/assets/{aid}": "One asset with its full signed history and defects.",
  "GET /api/defects": "Open defects and their repair deadlines.",
  "GET /api/checkpoints": "Signed Merkle checkpoints sealing the ledger.",
  "GET /api/proof/{rid}": "A record with its inclusion proof, for independent verification.",
  "GET /api/records/{rid}/credential": "A record as a signed, portable verifiable credential.",
  "GET /api/risk-flags": "Advisory rule-based risk flags (not machine learning).",
  "GET /api/export": "The whole ledger as one JSON export.",
  "GET /api/audit": "Server-side re-verification of the entire ledger.",
  "GET /api/stats": "Headline counts for the dashboard.",
  "GET /api/health": "Liveness check.",
  "GET /api/qr/{aid}.svg": "Printable QR label for an asset.",
  "POST /api/sync": "Batch-submit signed records from a field phone.",
  "POST /api/report": "Public problem report from a citizen.",
  "POST /api/devices/enrol": "Enrol a phone with a one-time code.",
};
let EPS = [];
function draw() {
  const q = $("q").value.trim().toLowerCase();
  const list = EPS.filter(e => !q || (e.path + " " + e.method + " " + e.summary).toLowerCase().includes(q));
  $("count").textContent = list.length + " of " + EPS.length + " endpoints";
  $("eps").innerHTML = list.map((e, i) => {
    const prm = e.params.length ? '<div><h4>Parameters</h4><div class="prm">' + e.params.map(p => "<code>" + esc(p.name) + " (" + esc(p.in) + ")</code>").join("") + "</div></div>" : "";
    const tryit = e.method === "GET" && !e.params.some(p => p.in === "path") ? '<div><button class="ghost" data-try="' + esc(e.path) + '">Try it</button></div><pre hidden></pre>' : '<p class="muted">' + (e.method === "GET" ? "Replace the path parameter with a real ID, for example an asset ID." : "Write endpoint: needs an enrolled device signature or an admin key.") + "</p>";
    return '<details class="card ep"><summary><span class="mth ' + e.method + '">' + e.method + '</span><span class="path">' + esc(e.path) + '</span><span class="sum">' + esc(e.summary) + '</span></summary><div class="ep-body">' + prm + tryit + "</div></details>";
  }).join("") || '<div class="card muted">No endpoint matches that filter.</div>';
}
fetch("/openapi.json").then(r => r.json()).then(spec => {
  EPS = [];
  Object.keys(spec.paths).sort().forEach(p => Object.keys(spec.paths[p]).forEach(m => {
    const o = spec.paths[p][m]; if (!o || typeof o !== "object") return;
    EPS.push({ path: p, method: m.toUpperCase(), summary: DESC[m.toUpperCase() + " " + p] || "", params: o.parameters || [] });
  }));
  EPS.sort((a, b) => (a.method === "GET" ? 0 : 1) - (b.method === "GET" ? 0 : 1) || a.path.localeCompare(b.path));
  draw();
}).catch(e => { $("eps").innerHTML = '<div class="card"><b>Could not load the API description.</b> <span class="muted">' + esc(e.message) + "</span></div>"; });
$("q").addEventListener("input", draw);
$("eps").addEventListener("click", async ev => {
  const b = ev.target.closest("[data-try]"); if (!b) return;
  const pre = b.parentNode.nextElementSibling; pre.hidden = false; pre.textContent = "Loading...";
  try { const r = await fetch(b.getAttribute("data-try")); const txt = await r.text(); let out = txt; try { out = JSON.stringify(JSON.parse(txt), null, 2); } catch (e) { /* not JSON */ } pre.textContent = "HTTP " + r.status + "\n" + (out.length > 6000 ? out.slice(0, 6000) + "\n... (truncated)" : out); } catch (e) { pre.textContent = "Request failed: " + e.message; }
});
