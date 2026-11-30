/* Public "Verify this record" page: a citizen scans the QR label on an asset and sees, with checks run in
   their own browser, whether the latest inspection is genuine and unaltered. */
const C = SakshiCore, $ = id => document.getElementById(id);
const esc = s => String(s ?? "").replace(/[&<>"]/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
const when = s => s ? s.replace("T", " ").replace("Z", " UTC") : "-";
const get = async p => { const r = await fetch("/api" + p); if (!r.ok) throw new Error(((await r.json().catch(() => ({}))).detail) || ("HTTP " + r.status)); return r.json(); };

const LABELS = {
  fingerprint: ["Record contents match their fingerprint", "रिकॉर्ड की सामग्री फ़िंगरप्रिंट से मेल खाती है"],
  signature: ["Signed by an enrolled inspector phone", "पंजीकृत निरीक्षक फ़ोन द्वारा हस्ताक्षरित"],
  revoked: ["That phone was revoked after signing - treat with care", "हस्ताक्षर के बाद उस फ़ोन को रद्द किया गया"],
  checkpoint: ["Waiting to be sealed in the next signed checkpoint", "अगले हस्ताक्षरित चेकपॉइंट में सील होना बाकी"],
  inclusion: ["Included in a signed public checkpoint", "हस्ताक्षरित सार्वजनिक चेकपॉइंट में शामिल"],
  checkpoint_sig: ["Checkpoint carries the server's signature", "चेकपॉइंट पर सर्वर के हस्ताक्षर हैं"],
};
const ICON = { ok: ["✔", "var(--green)"], fail: ["✘", "var(--red)"], warn: ["!", "var(--amber)"], pending: ["…", "var(--amber)"], skip: ["–", "var(--mut)"] };
const HEAD = {
  verified: ["VERIFIED", "सत्यापित", "This inspection record is genuine and has not been altered.", "var(--green)", "ok"],
  pending: ["SIGNED, NOT YET SEALED", "हस्ताक्षरित, अभी सील नहीं", "The phone's signature is valid. The record joins a public checkpoint at the next seal.", "var(--amber)", ""],
  failed: ["NOT VERIFIED", "सत्यापित नहीं", "A check failed. Do not rely on this record. Please tell the municipal office.", "var(--red)", "bad"],
};
const sc = n => `<span class="score s${n}">${n}</span>`;

async function run() {
  const out = $("out"), m = location.hash.match(/#\/a\/(.+)/);
  if (!m) { out.innerHTML = '<b>No asset in the link.</b> <span class="muted">Scan the QR label on the asset.</span>'; return; }
  const id = decodeURIComponent(m[1]).toUpperCase();
  let d;
  try { d = await get("/assets/" + encodeURIComponent(id)); } catch (e) { out.innerHTML = `<b>Asset ${esc(id)} was not found.</b> <span class="muted">${esc(e.message)}</span>`; return; }
  const a = d.asset, last = d.history.filter(r => r.kind === "inspection").pop();
  const defect = d.defects.find(x => !x.closed_record);
  let html = `<h2 style="margin-top:0">${esc(a.name)}</h2><p class="muted">${esc(a.id)} &middot; ${esc(a.type.replace("_", " "))}${a.ward ? " &middot; ward " + esc(a.ward) : ""}</p>`;
  if (!last) {
    out.innerHTML = html + '<div class="banner"><b>No inspection recorded yet.</b> <span lang="hi">अभी तक कोई निरीक्षण दर्ज नहीं।</span></div>' + links(a.id, null); return;
  }
  const p = await get("/proof/" + encodeURIComponent(last.id)), res = await C.verifyRecord(p), h = HEAD[res.status];
  html += `<div class="banner ${h[4]}" style="flex-direction:column;align-items:flex-start"><b style="font-size:20px;color:${h[3]}">${h[0]} <span lang="hi">· ${h[1]}</span></b><span>${h[2]}</span></div>
  <p><b>Latest inspection:</b> ${sc(last.payload.score)} on ${when(last.client_ts)}<br>${esc(last.payload.note)}</p>`;
  if (defect) html += `<p><span class="pill ${defect.severity === "critical" ? "crit" : "major"}">${esc(defect.severity)} defect open</span> repair due ${when(defect.due_at)}${defect.overdue ? ' <span class="pill over">overdue</span>' : ""}</p>`;
  html += "<h2>Checks run in your browser <span lang=\"hi\" class=\"muted\">· आपके ब्राउज़र में की गई जाँच</span></h2><div class=\"card\">" + res.checks.map(c => {
    const [g, col] = ICON[c.state], l = LABELS[c.id] || [c.id, ""];
    return `<div class="row" style="padding:3px 0"><b style="color:${col};width:18px">${g}</b><span>${l[0]}${c.state === "skip" ? " <span class=muted>(not supported by this browser)</span>" : ""}<br><span class="muted" lang="hi" style="font-size:12px">${l[1]}</span>${c.detail ? `<br><span class="muted">${esc(c.detail)}</span>` : ""}</span></div>`;
  }).join("") + "</div>";
  try { const au = await get("/audit"); html += `<p class="muted" style="font-size:13px">Whole-ledger audit reported by the server: ${au.ok ? "intact" : "<b style='color:var(--red)'>problems found</b>"} (${au.records} records). Anyone can re-check it independently with <code>verifier.py</code>.</p>`; } catch (e) { /* optional */ }
  out.innerHTML = html + links(a.id, last.id);
}
function links(aid, rid) {
  return `<p class="row" style="margin-top:14px"><a class="btn" href="/?asset=${encodeURIComponent(aid)}">Full history &amp; report a problem</a>${rid ? `<a class="btn ghost" href="/api/records/${encodeURIComponent(rid)}/credential" style="text-decoration:none">Signed record (JSON)</a>` : ""}<a class="btn ghost" href="/inspector.html#/a/${encodeURIComponent(aid)}" style="text-decoration:none;color:var(--ink)">Field staff: inspector app</a></p>`;
}
run().catch(e => { $("out").innerHTML = `<b>Could not verify.</b> <span class="muted">${esc(e.message)}</span>`; });
