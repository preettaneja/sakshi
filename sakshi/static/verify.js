/* Public "Verify this record" page: a citizen scans the QR label on an asset and sees, with checks run in
   their own browser, whether the latest inspection is genuine and unaltered. Language: EN or Hindi-first. */
const C = SakshiCore, $ = id => document.getElementById(id);
const esc = s => String(s == null ? "" : s).replace(/[&<>"]/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
const when = s => s ? s.replace("T", " ").replace("Z", " UTC") : "-";
const get = async p => { const r = await fetch("/api" + p); if (!r.ok) throw new Error(((await r.json().catch(() => ({}))).detail) || ("HTTP " + r.status)); return r.json(); };
const mode = () => document.documentElement.getAttribute("data-lang") === "en" ? "en" : "hi";
/* t([english, hindi]) -> English only, or Hindi with the English underneath as a small secondary line. */
const t = p => mode() === "en" || !p[1] ? esc(p[0]) : '<span lang="hi">' + esc(p[1]) + '</span><small class="alt">' + esc(p[0]) + "</small>";

const LABELS = {
  fingerprint: ["Record contents match their fingerprint", "रिकॉर्ड की सामग्री फ़िंगरप्रिंट से मेल खाती है"],
  signature: ["Signed by an enrolled inspector phone", "पंजीकृत निरीक्षक फ़ोन द्वारा हस्ताक्षरित"],
  revoked: ["That phone was revoked after signing - treat with care", "हस्ताक्षर के बाद उस फ़ोन को रद्द किया गया"],
  checkpoint: ["Waiting to be sealed in the next signed checkpoint", "अगले हस्ताक्षरित चेकपॉइंट में सील होना बाकी"],
  inclusion: ["Included in a signed public checkpoint", "हस्ताक्षरित सार्वजनिक चेकपॉइंट में शामिल"],
  checkpoint_sig: ["Checkpoint carries the server's signature", "चेकपॉइंट पर सर्वर के हस्ताक्षर हैं"],
};
const ICON = { ok: ["✔", "ok"], fail: ["✘", "fail"], warn: ["!", "warn"], pending: ["…", "warn"], skip: ["–", "skip"] };
const HEAD = {
  verified: [["VERIFIED", "सत्यापित"], ["This inspection record is genuine and has not been altered.", "यह निरीक्षण रिकॉर्ड असली है और इसमें कोई बदलाव नहीं हुआ है।"], "ok", "✔"],
  pending: [["SIGNED, NOT YET SEALED", "हस्ताक्षरित, अभी सील नहीं"], ["The phone's signature is valid. The record joins a public checkpoint at the next seal.", "फ़ोन का हस्ताक्षर सही है। अगली सील पर रिकॉर्ड सार्वजनिक चेकपॉइंट में जुड़ जाएगा।"], "warn", "…"],
  failed: [["NOT VERIFIED", "सत्यापित नहीं"], ["A check failed. Do not rely on this record. Please tell the municipal office.", "एक जाँच विफल रही। इस रिकॉर्ड पर भरोसा न करें। कृपया नगर निगम कार्यालय को बताएं।"], "bad", "✘"],
};
const UI = {
  eyebrow: ["Public verification", "सार्वजनिक सत्यापन"], flowT: ["How this record is protected", "यह रिकॉर्ड कैसे सुरक्षित है"],
  flow: [
    [["Fingerprinted", "फ़िंगरप्रिंट"], ["Every record gets a unique hash, so any later edit is detectable.", "हर रिकॉर्ड का एक अनोखा हैश बनता है, इसलिए बाद में हुआ बदलाव पकड़ में आ जाता है।"]],
    [["Signed on the phone", "फ़ोन पर हस्ताक्षर"], ["The inspector's phone signs it with a key that never leaves the device.", "निरीक्षक का फ़ोन इसे ऐसी कुंजी से हस्ताक्षरित करता है जो फ़ोन से बाहर नहीं जाती।"]],
    [["Chained and sealed", "जंजीर में जुड़ा और सील"], ["Records are linked in order and sealed into a signed public checkpoint.", "रिकॉर्ड क्रम से जुड़ते हैं और हस्ताक्षरित सार्वजनिक चेकपॉइंट में सील होते हैं।"]],
    [["Checked by you", "आपके द्वारा जाँचा गया"], ["Your browser repeats every check, so you do not have to trust anyone.", "आपका ब्राउज़र हर जाँच दोहराता है, इसलिए किसी पर भरोसा करना ज़रूरी नहीं।"]],
  ],
  asset: ["Asset", "संपत्ति"], ward: ["Ward", "वार्ड"], latest: ["Latest inspection", "नवीनतम निरीक्षण"], outOf: ["out of 5", "5 में से"],
  none: ["No inspection recorded yet.", "अभी तक कोई निरीक्षण दर्ज नहीं।"], checks: ["Checks run in your browser", "आपके ब्राउज़र में की गई जाँच"],
  skip: ["not supported by this browser", "इस ब्राउज़र में समर्थित नहीं"], defect: ["defect open", "दोष खुला"], due: ["Repair due", "मरम्मत की अंतिम तिथि"], overdue: ["overdue", "समय सीमा पार"],
  audit: ["Whole-ledger audit", "पूरी बही की जाँच"], intact: ["Intact", "सुरक्षित"], problems: ["Problems found", "समस्याएं मिलीं"], records: ["records re-verified by the server", "रिकॉर्ड सर्वर ने दोबारा जाँचे"],
  history: ["Full history & report a problem", "पूरा इतिहास और शिकायत दर्ज करें"], json: ["Signed record (JSON)", "हस्ताक्षरित रिकॉर्ड (JSON)"], staff: ["Field staff: inspector app", "फ़ील्ड स्टाफ: निरीक्षक ऐप"],
  how: ["These checks run on your device, not on our server. You do not need to trust us.", "ये जाँचें आपके अपने डिवाइस पर चलती हैं, हमारे सर्वर पर नहीं। आपको हम पर भरोसा करने की ज़रूरत नहीं।"],
};
/* tp(): Hindi only (short, inline contexts such as pills). */
const tp = p => mode() === "en" || !p[1] ? esc(p[0]) : '<span lang="hi">' + esc(p[1]) + "</span>";
let DATA = null;

function ring(score) {
  const R = 34, C2 = 2 * Math.PI * R, len = C2 * score / 5, cls = score >= 4 ? "c-good" : score === 3 ? "c-fair" : "c-poor";
  return '<svg class="v-ring" viewBox="0 0 80 80" role="img" aria-label="' + score + ' / 5"><circle class="seg track" cx="40" cy="40" r="' + R + '"/><circle class="seg ' + cls + '" cx="40" cy="40" r="' + R + '" stroke-dasharray="' + len.toFixed(1) + " " + (C2 - len).toFixed(1) + '" transform="rotate(-90 40 40)"/><text x="40" y="47" text-anchor="middle" class="v-num">' + score + "</text></svg>";
}
function links(aid, rid) {
  return '<div class="v-actions"><a class="btn" href="/?asset=' + encodeURIComponent(aid) + '">' + t(UI.history) + "</a>" +
    (rid ? '<a class="btn ghost" href="/api/records/' + encodeURIComponent(rid) + '/credential">' + t(UI.json) + "</a>" : "") +
    '<a class="btn ghost" href="/inspector.html#/a/' + encodeURIComponent(aid) + '">' + t(UI.staff) + "</a></div>";
}
function render() {
  const out = $("out"), d = DATA; if (!d) return;
  const a = d.asset, head = '<div class="card v-asset"><span class="v-badge">' + esc(a.id.slice(0, 2)) + "</span><div><h1>" + esc(a.name) + '</h1><div class="v-chips"><span class="pill">' + esc(a.id) + '</span><span class="pill">' + esc(a.type.replace("_", " ")) + "</span>" + (a.ward ? '<span class="pill">' + tp(UI.ward) + " " + esc(a.ward) + "</span>" : "") + "</div></div></div>";
  if (!d.last) { out.innerHTML = '<div class="v-grid"><div class="v-col">' + head + '<div class="banner"><b>' + t(UI.none) + "</b></div></div><div class=\"v-col\">" + links(a.id, null) + "</div></div>"; return; }
  const h = HEAD[d.res.status], l = d.last, df = d.defect;
  const verdict = '<div class="v-verdict ' + h[2] + '"><span class="v-ic">' + h[3] + "</span><div><b>" + t(h[0]) + "</b><p>" + t(h[1]) + "</p></div></div>";
  const insp = '<div class="card v-insp">' + ring(l.payload.score) + "<div><h3>" + t(UI.latest) + '</h3><div class="v-when">' + esc(when(l.client_ts)) + '</div><p class="muted">' + esc(l.payload.note) + "</p></div></div>";
  const defect = df ? '<div class="card v-defect"><span class="pill ' + (df.severity === "critical" ? "crit" : "major") + '">' + esc(df.severity) + " " + tp(UI.defect) + "</span>" +
    '<div class="v-when">' + tp(UI.due) + ": " + esc(when(df.due_at)) + "</div>" + (df.overdue ? '<span class="pill over">' + tp(UI.overdue) + "</span>" : "") + "</div>" : "";
  const rows = d.res.checks.map(c => {
    const ic = ICON[c.state], lb = LABELS[c.id] || [c.id, ""];
    return '<li class="v-check ' + ic[1] + '"><span class="v-dot">' + ic[0] + "</span><div>" + t(lb) + (c.state === "skip" ? ' <span class="muted">(' + t(UI.skip) + ")</span>" : "") + (c.detail ? '<div class="muted">' + esc(c.detail) + "</div>" : "") + "</div></li>";
  }).join("");
  const au = d.audit ? '<div class="card v-audit"><div class="v-big ' + (d.audit.ok ? "ok" : "bad") + '">' + (d.audit.ok ? "✔ " + t(UI.intact) : "✘ " + t(UI.problems)) + "</div><div class=\"muted\">" + d.audit.records + " " + tp(UI.records) + "</div><div class=\"muted\"><code>verifier.py</code></div></div>" : "";
  const chips = '<div class="v-chips"><span class="pill">' + esc(a.id) + '</span><span class="pill">' + esc(a.type.replace("_", " ")) + "</span>" + (a.ward ? '<span class="pill">' + tp(UI.ward) + " " + esc(a.ward) + "</span>" : "") + "</div>";
  const hero = '<section class="v-hero"><div><span class="eyebrow">' + tp(UI.eyebrow) + '</span><div class="v-asset"><span class="v-badge">' + esc(a.id.slice(0, 2)) + "</span><div><h1>" + esc(a.name) + "</h1>" + chips + "</div></div></div>" + verdict + "</section>";
  const flow = '<div class="card"><h2>' + t(UI.flowT) + '</h2><ol class="v-flow">' + UI.flow.map((s, i) => "<li><span>" + (i + 1) + "</span><div><b>" + t(s[0]) + "</b><p>" + tp(s[1]) + "</p></div></li>").join("") + "</ol></div>";
  out.innerHTML = hero + '<div class="v-grid"><div class="v-col">' + insp + defect + flow + '</div><div class="v-col"><div class="card"><h2>' + t(UI.checks) + '</h2><ul class="v-checks">' + rows + '</ul><p class="muted v-how">' + t(UI.how) + "</p></div>" + au + links(a.id, l.id) + "</div></div>";
}
async function run() {
  const out = $("out"), m = location.hash.match(/#\/a\/(.+)/);
  if (!m) { out.innerHTML = '<div class="card"><b>No asset in the link.</b> <span class="muted">Scan the QR label on the asset.</span></div>'; return; }
  const id = decodeURIComponent(m[1]).toUpperCase();
  let d;
  try { d = await get("/assets/" + encodeURIComponent(id)); } catch (e) { out.innerHTML = '<div class="card"><b>Asset ' + esc(id) + ' was not found.</b> <span class="muted">' + esc(e.message) + "</span></div>"; return; }
  const last = d.history.filter(r => r.kind === "inspection").pop();
  DATA = { asset: d.asset, last: last || null, defect: d.defects.find(x => !x.closed_record) || null, res: null, audit: null };
  if (last) { const p = await get("/proof/" + encodeURIComponent(last.id)); DATA.res = await C.verifyRecord(p); try { DATA.audit = await get("/audit"); } catch (e) { /* optional */ } }
  render();
}
window.addEventListener("sakshi-lang", render);
window.addEventListener("hashchange", () => location.reload());
run().catch(e => { $("out").innerHTML = '<div class="card"><b>Could not verify.</b> <span class="muted">' + esc(e.message) + "</span></div>"; });
