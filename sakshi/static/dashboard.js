const C = SakshiCore, $ = id => document.getElementById(id), api = p => fetch("/api" + p).then(r => r.json());
const esc = s => String(s ?? "").replace(/[&<>"]/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
const when = s => s ? s.replace("T", " ").replace("Z", "") : "-";
let FLAGS = [];
const TIP = { assets: "Roads, drains, streetlights and water points tracked in this ledger.", records: "Every inspection, repair and citizen report. Each is signed and chained to the one before it.", checkpoints: "Signed fingerprints that seal batches of records so history cannot be quietly rewritten.", open_defects: "Defects reported and not yet marked repaired. Click a row below for the full history.", overdue_defects: "Open defects past their repair deadline." };
const SCT = { 1: "1 - unsafe, needs urgent repair", 2: "2 - poor, repair soon", 3: "3 - fair, keep an eye on it", 4: "4 - good", 5: "5 - very good" };
const DT = { critical: "Critical: unsafe for the public. Short repair deadline.", major: "Major: needs repair, not an immediate danger.", overdue: "The repair deadline has passed and the defect is still open.", ok: "Open, but still inside its repair deadline." };
const sc = n => n == null ? '<span class="muted">-</span>' : `<span class="score s${n}" tabindex="0" data-tip="${SCT[n]}">${n}</span>`;

async function load() {
  const [st, defects, assets, cps, audit, risk] = await Promise.all([api("/stats"), api("/defects"), api("/assets"), api("/checkpoints"), api("/audit"), api("/risk-flags")]);
  FLAGS = risk.flags;
  $("stats").innerHTML = [["assets", "Assets"], ["records", "Signed records"], ["checkpoints", "Checkpoints"], ["open_defects", "Open defects"], ["overdue_defects", "Past deadline"]]
    .map(([k, l]) => `<div class="card stat" tabindex="0" data-tip="${TIP[k]}"><b${k === "overdue_defects" && st[k] ? ' style="color:var(--red)"' : ""}>${st[k]}</b><span>${l}</span></div>`).join("");
  const b = $("integrity"); b.className = "banner " + (audit.ok ? "ok" : "bad");
  b.innerHTML = audit.ok ? `<b style="color:var(--green)">Ledger intact.</b> <span>${audit.records} records re-verified (device signatures, hash chain, ${audit.checkpoints} signed checkpoints). ${audit.unsealed_records} newest record(s) not yet sealed.</span>`
    : `<b style="color:var(--red)">Tampering detected.</b> <span>${audit.problems.map(esc).join("; ")}</span>`;
  $("defects").innerHTML = defects.length ? defects.map(d => `<tr class="click" data-a="${esc(d.asset_id)}"><td><b>${esc(d.asset_id)}</b><br><span class="muted">${esc(d.asset_name)}</span></td>
    <td><span class="pill ${d.severity === "critical" ? "crit" : "major"}" tabindex="0" data-tip="${DT[d.severity] || ""}">${d.severity}</span></td><td>${when(d.due_at)}</td><td>${d.overdue ? '<span class="pill over" tabindex="0" data-tip="' + DT.overdue + '">overdue</span>' : '<span class="pill" tabindex="0" data-tip="' + DT.ok + '">within deadline</span>'}</td></tr>`).join("")
    : '<tr><td colspan="4" class="muted">No open defects.</td></tr>';
  const SEV = { high: "crit", medium: "major", low: "" };
  $("flags").innerHTML = risk.flags.length ? risk.flags.slice(0, 25).map(f => `<tr class="click" data-a="${esc(f.asset_id)}"><td class="mono">#${f.seq}</td><td><b>${esc(f.asset_id)}</b></td><td><span class="pill ${SEV[f.severity]}" tabindex="0" data-tip="${esc((risk.rules || {})[f.rule] || "Rule-based advisory flag: a prompt to look closer, not proof of wrongdoing.")}">${esc(f.rule.replace(/_/g, " "))}</span></td><td>${esc(f.detail)}</td></tr>`).join("") : '<tr><td colspan="4" class="muted">No flags raised.</td></tr>';
  $("assets").innerHTML = assets.map(a => `<tr class="click" data-a="${esc(a.id)}"><td><b>${esc(a.id)}</b></td><td>${esc(a.name)}</td><td>${esc(a.type.replace("_", " "))}</td><td>${when(a.last_inspected)}</td><td>${sc(a.last_score)}</td></tr>`).join("");
  $("cps").innerHTML = cps.checkpoints.length ? cps.checkpoints.slice().reverse().map(c => `<tr><td>${c.n}</td><td>${c.count} (#${c.first_seq}-${c.last_seq})</td><td>${when(c.sealed_at)}</td><td class="mono" tabindex="0" data-tip="Full Merkle root: ${c.merkle_root}">${c.merkle_root.slice(0, 24)}...</td></tr>`).join("") : '<tr><td colspan="4" class="muted">Nothing sealed yet.</td></tr>';
}

async function openAsset(id) {
  const d = await api("/assets/" + encodeURIComponent(id)); const a = d.asset;
  $("dtitle").textContent = `${a.id} - ${a.name}`;
  $("dbody").innerHTML = `<p class="muted">${esc(a.type.replace("_", " "))}${a.ward ? " - ward " + esc(a.ward) : ""} &middot; <a href="/api/qr/${esc(a.id)}.svg" target="_blank">QR label</a> &middot; <a href="/verify.html#/a/${encodeURIComponent(a.id)}">Verify page</a></p>${FLAGS.filter(f => f.asset_id === a.id).map(f => `<p><span class="pill ${f.severity === "high" ? "crit" : f.severity === "medium" ? "major" : ""}">risk flag</span> record #${f.seq}: ${esc(f.rule.replace(/_/g, " "))} - ${esc(f.detail)}</p>`).join("")}
  <table><thead><tr><th>Time (UTC)</th><th>Record</th><th>Presence</th><th>Proof</th></tr></thead><tbody>${d.history.slice().reverse().map(r => `<tr>
    <td>${when(r.client_ts)}<br><span class="muted mono">#${r.seq}</span></td>
    <td>${r.kind === "inspection" ? sc(r.payload.score) + " " : r.kind === "repair" ? '<span class="pill good">repair' + (r.payload.resolved ? " done" : " started") + "</span> " : '<span class="pill">citizen report</span> '}${esc(r.payload.note)}</td>
    <td>${r.geo_distance_m == null ? '<span class="muted">-</span>' : r.geo_distance_m <= 200 ? `<span class="pill good">${r.geo_distance_m} m from asset</span>` : `<span class="pill major">${r.geo_distance_m} m away</span>`}</td>
    <td>${r.sig ? '<span class="pill good">device-signed</span><br>' : '<span class="pill">unsigned</span><br>'}<button class="ghost" style="padding:2px 8px;margin-top:4px" data-p="${esc(r.id)}">Verify</button> <span id="p-${esc(r.id)}"></span></td></tr>`).join("") || '<tr><td colspan="4" class="muted">No records yet.</td></tr>'}</tbody></table>
  <h2>Report a problem with this asset</h2><textarea id="rnote" rows="2" maxlength="500" placeholder="What did you see?"></textarea><p><button id="rsend">Send report</button> <span id="rmsg" class="muted"></span></p>`;
  $("dbody").onclick = async e => {
    const b = e.target.closest("[data-p]"); if (!b) return; const out = $("p-" + b.dataset.p); out.textContent = "checking...";
    const p = await api("/proof/" + b.dataset.p);
    if (!p.sealed) { out.textContent = "not sealed yet - sealed in the next checkpoint"; return; }
    const ok = await C.verifyProof(p.record.hash, p.proof, p.checkpoint.merkle_root);
    out.innerHTML = ok ? `<span style="color:var(--green)">included in checkpoint #${p.checkpoint.n} (checked in your browser)</span>` : '<span style="color:var(--red)">PROOF FAILED</span>';
  };
  $("rsend").onclick = async () => {
    const r = await fetch("/api/report", { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify({ asset_id: id, note: $("rnote").value }) });
    const j = await r.json(); $("rmsg").textContent = r.ok ? "Thank you - report #" + j.seq + " recorded." : (j.detail || "Could not send"); if (r.ok) { load(); }
  };
  $("dlg").showModal();
}
$("dclose").onclick = () => $("dlg").close();
document.addEventListener("click", e => { const t = e.target.closest("tr[data-a]"); if (t) openAsset(t.dataset.a); });
load().then(() => { const q = new URLSearchParams(location.search).get("asset"); if (q) openAsset(q).catch(() => {}); });
setInterval(load, 60000);
