/* Offline-first inspector app. Records are signed on the phone, kept in IndexedDB, and synced when a network appears. */
const C = SakshiCore, $ = id => document.getElementById(id);
const LABELS = { 1: ["Unsafe", "असुरक्षित"], 2: ["Poor", "खराब"], 3: ["Fair", "ठीक-ठाक"], 4: ["Good", "अच्छा"], 5: ["New", "नया"] };
const T = (en, hi) => en + " · " + hi;                       // bilingual message: English · Hindi
let kv, score = 0, pos = null, device = null;

function idb() { return new Promise((ok, no) => { const r = indexedDB.open("sakshi", 1);
  r.onupgradeneeded = () => { r.result.createObjectStore("kv"); r.result.createObjectStore("queue", { keyPath: "id" }); };
  r.onsuccess = () => ok(r.result); r.onerror = () => no(r.error); }); }
const tx = (st, mode, fn) => new Promise((ok, no) => { const t = kv.transaction(st, mode), s = t.objectStore(st), r = fn(s); t.oncomplete = () => ok(r && r.result); t.onerror = () => no(t.error); });
const kvGet = k => tx("kv", "readonly", s => s.get(k)), kvSet = (k, v) => tx("kv", "readwrite", s => s.put(v, k));
const qAll = () => tx("queue", "readonly", s => s.getAll()), qPut = r => tx("queue", "readwrite", s => s.put(r)), qDel = id => tx("queue", "readwrite", s => s.delete(id));
function toast(m) { const t = $("toast"); t.textContent = m; t.hidden = false; clearTimeout(toast.h); toast.h = setTimeout(() => t.hidden = true, 2800); }
const esc = s => String(s).replace(/[&<>"]/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));

async function init() {
  kv = await idb();
  if ("serviceWorker" in navigator) navigator.serviceWorker.register("/sw.js").catch(() => {});
  device = await kvGet("device");
  $("enrol").hidden = !!device; $("work").hidden = !device;
  window.addEventListener("online", () => { net(); sync(); }); window.addEventListener("offline", net); net();
  if (device) { await ready(); }
  else fetch("/api/health").then(r => r.json()).then(h => { if (h.demo) { $("demoCode").hidden = false; $("demoCode").onclick = async () => {
    const r = await fetch("/api/demo/enrol-code", { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify({ role: "inspector" }) });
    const j = await r.json(); if (r.ok) { $("code").value = j.code; if (!$("dname").value) $("dname").value = "Demo inspector"; } else toast(j.detail || "Could not get a demo code"); }; } }).catch(() => {});
}
function net() { const on = navigator.onLine; document.querySelector("#net .dot").classList.toggle("on", on); $("netTxt").textContent = on ? T("online", "ऑनलाइन") : T("offline", "ऑफ़लाइन"); }

async function ready() {
  $("who").textContent = device.name; $("role").textContent = device.role;
  $("insp").hidden = device.role !== "inspector"; $("rep").hidden = device.role !== "engineer";
  $("scores").innerHTML = [1, 2, 3, 4, 5].map(n => `<button data-n="${n}" class="">${n}<small>${LABELS[n][0]}</small><small lang="hi">${LABELS[n][1]}</small></button>`).join("");
  $("scores").onclick = e => { const b = e.target.closest("button"); if (!b) return; score = +b.dataset.n; [...$("scores").children].forEach(x => x.classList.toggle("on", x === b)); };
  const m = location.hash.match(/#\/a\/(.+)/); if (m) $("asset").value = decodeURIComponent(m[1]);
  window.addEventListener("hashchange", () => { const k = location.hash.match(/#\/a\/(.+)/); if (k) $("asset").value = decodeURIComponent(k[1]); });
  if ("BarcodeDetector" in window) { $("scan").hidden = false; $("scan").onclick = scanQR; }
  if (navigator.geolocation) navigator.geolocation.watchPosition(p => { pos = p.coords; $("gps").textContent = "GPS ±" + Math.round(p.coords.accuracy) + " m"; }, () => { $("gps").textContent = "GPS: unavailable"; }, { enableHighAccuracy: true, maximumAge: 30000 });
  await renderQueue(); sync();
}

$("doEnrol").onclick = async () => {
  const code = $("code").value.trim(), name = $("dname").value.trim(); if (!code || !name) return toast(T("Enter code and name", "कोड और नाम लिखें"));
  try {
    const k = await C.newDeviceKey();
    const r = await fetch("/api/devices/enrol", { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify({ code, name, public_key: k.publicJwk }) });
    const j = await r.json(); if (!r.ok) return toast(j.detail || T("Enrolment failed", "पंजीकरण विफल"));
    device = { id: j.device_id, role: j.role, name, privateKey: k.privateKey }; await kvSet("device", device);
    $("enrol").hidden = true; $("work").hidden = false; await ready(); toast(T("Phone registered", "फ़ोन रजिस्टर हो गया"));
  } catch (e) { toast(T("Need a network connection to register", "रजिस्टर करने के लिए नेटवर्क चाहिए")); }
};

async function scanQR() {
  try { const s = await navigator.mediaDevices.getUserMedia({ video: { facingMode: "environment" } });
    const v = document.createElement("video"); v.srcObject = s; await v.play(); const bd = new BarcodeDetector({ formats: ["qr_code"] });
    for (let i = 0; i < 100; i++) { const f = await bd.detect(v); if (f.length) { const m = f[0].rawValue.match(/#\/a\/(.+)$/); $("asset").value = m ? decodeURIComponent(m[1]) : f[0].rawValue; break; } await new Promise(r => setTimeout(r, 150)); }
    s.getTracks().forEach(t => t.stop());
  } catch (e) { toast(T("Camera not available - type the asset ID", "कैमरा उपलब्ध नहीं, आईडी लिखें")); }
}

$("save").onclick = async () => {
  const asset = $("asset").value.trim().toUpperCase(); if (!asset) return toast(T("Enter the asset ID", "संपत्ति आईडी लिखें"));
  let kind, payload = { note: $("note").value.trim() };
  if (device.role === "inspector") { if (!score) return toast(T("Choose a condition score", "स्थिति स्कोर चुनें")); kind = "inspection"; payload.score = score;
    const f = $("photo").files[0]; if (f) payload.photo_sha256 = C.toHex(await C.sha256(new Uint8Array(await f.arrayBuffer()))); }
  else { kind = "repair"; payload.resolved = $("resolved").value === "true"; }
  if (pos) { payload.lat_e6 = Math.round(pos.latitude * 1e6); payload.lon_e6 = Math.round(pos.longitude * 1e6); }
  const rec = await C.makeRecord(device.privateKey, device.id, asset, kind, payload);
  await qPut(rec); score = 0; [...$("scores").children].forEach(x => x.classList.remove("on")); $("note").value = ""; $("photo").value = "";
  toast(T("Signed and saved on this phone", "इस फ़ोन पर हस्ताक्षर कर सहेजा गया")); await renderQueue(); sync();
};

async function renderQueue() {
  const q = await qAll(); $("qn").textContent = q.length;
  $("queue").innerHTML = q.length ? q.map(r => `<div class="row" style="justify-content:space-between;padding:4px 0"><span><b>${esc(r.asset_id)}</b> ${r.kind === "inspection" ? "score " + r.payload.score : (r.payload.resolved ? "repair done" : "repair in progress")}</span><span class="muted mono">${esc(r.client_ts.slice(11, 16))}</span></div>`).join("") : '<span class="muted">Nothing waiting. · कुछ भी प्रतीक्षा में नहीं।</span>';
}

let syncing = false;
async function sync() {
  if (syncing || !navigator.onLine) return; const q = (await qAll()).filter(r => !r.rejected); if (!q.length) return; syncing = true;
  try {
    const r = await fetch("/api/sync", { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify({ records: q.slice(0, 100) }) });
    if (!r.ok) throw new Error("sync " + r.status);
    const { results } = await r.json(); let ok = 0, bad = 0;
    for (const x of results) { if (x.status === "accepted" || x.status === "duplicate") { await qDel(x.id); ok++; }
      else if (x.code >= 400 && x.code < 500 && x.code !== 429) { const rec = q.find(r => r.id === x.id); if (rec) { rec.rejected = x.reason; await qPut(rec); } bad++; } }   // kept for the user to review - never silently dropped
    if (bad) toast(T(bad + " record(s) rejected - see the list below", bad + " रिकॉर्ड अस्वीकृत"));
    if (ok) toast(T(ok + " record(s) synced", ok + " रिकॉर्ड सिंक हुए"));
  } catch (e) { /* stay queued; try again on next 'online' event */ }
  syncing = false; await renderQueue();
}
$("syncNow").onclick = sync; setInterval(sync, 30000); init();
