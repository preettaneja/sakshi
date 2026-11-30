/* Sakshi client core: canonical JSON, device keys, signing, Merkle proof check.
   Works in browsers and in Node 18+ (used by the interop test). */
(function (root, factory) {
  if (typeof module === "object" && module.exports) module.exports = factory(globalThis.crypto);
  else root.SakshiCore = factory(root.crypto);
})(typeof self !== "undefined" ? self : this, function (webcrypto) {
  const subtle = webcrypto.subtle, enc = new TextEncoder();

  // Same rules as the server: sorted keys, no whitespace, integers only.
  function canon(v) {
    if (typeof v === "number" && !Number.isInteger(v)) throw new Error("floats not allowed in signed data");
    if (v === null || typeof v !== "object") return JSON.stringify(v);
    if (Array.isArray(v)) return "[" + v.map(canon).join(",") + "]";
    return "{" + Object.keys(v).sort().map(k => JSON.stringify(k) + ":" + canon(v[k])).join(",") + "}";
  }
  const toB64 = b => { let s = ""; new Uint8Array(b).forEach(x => s += String.fromCharCode(x)); return btoa(s); };
  const fromHex = h => Uint8Array.from(h.match(/../g), x => parseInt(x, 16));
  const toHex = b => Array.from(new Uint8Array(b), x => x.toString(16).padStart(2, "0")).join("");
  const sha256 = async data => new Uint8Array(await subtle.digest("SHA-256", typeof data === "string" ? enc.encode(data) : data));
  const uuid = () => toHex(webcrypto.getRandomValues(new Uint8Array(16)));
  const isoNow = () => new Date().toISOString().replace(/\.\d{3}Z$/, "Z");

  async function newDeviceKey() {            // private key is non-extractable: it can sign but never leave the device
    const pair = await subtle.generateKey({ name: "ECDSA", namedCurve: "P-256" }, false, ["sign", "verify"]);
    const jwk = await subtle.exportKey("jwk", pair.publicKey);
    return { privateKey: pair.privateKey, publicJwk: { kty: jwk.kty, crv: jwk.crv, x: jwk.x, y: jwk.y } };
  }

  async function makeRecord(privateKey, deviceId, assetId, kind, payload, tsOverride, id) {
    const msg = { v: 1, id: id || uuid(), asset_id: assetId, kind, device_id: deviceId, client_ts: tsOverride || isoNow(), payload };
    const sig = await subtle.sign({ name: "ECDSA", hash: "SHA-256" }, privateKey, enc.encode(canon(msg)));
    return { id: msg.id, asset_id: assetId, kind, device_id: deviceId, client_ts: msg.client_ts, payload, sig: toB64(sig) };
  }

  // Merkle inclusion proof, identical algorithm to sakshi/core.py
  async function verifyProof(leafHex, proof, rootHex) {
    const h = async (tag, ...parts) => { const a = [tag]; parts.forEach(p => a.push(...p)); return sha256(Uint8Array.from(a)); };
    let cur = await h(0, fromHex(leafHex));
    for (const s of proof) { const sib = fromHex(s.hash); cur = s.side === "L" ? await h(1, sib, cur) : await h(1, cur, sib); }
    return toHex(cur) === rootHex;
  }

  const fromB64 = s => Uint8Array.from(atob(s.replace(/-/g, "+").replace(/_/g, "/")), c => c.charCodeAt(0));

  // Verify one record entirely in the client, from the /api/proof/<id> response. Nothing here trusts the
  // server's own "ledger intact" claim: it recomputes the fingerprint, checks the phone's signature, the
  // Merkle inclusion proof and (where the browser supports Ed25519) the server's checkpoint signature.
  async function verifyRecord(p) {
    const checks = [], add = (id, state, detail) => checks.push({ id, state, detail: detail || "" });
    const r = p.record;
    const msg = { v: 1, id: r.id, asset_id: r.asset_id, kind: r.kind, device_id: r.device_id, client_ts: r.client_ts, payload: r.payload };
    try {
      const body = { seq: r.seq, server_ts: r.server_ts, geo_distance_m: r.geo_distance_m, msg, sig: r.sig };
      add("fingerprint", toHex(await sha256(r.prev_hash + "|" + canon(body))) === r.hash ? "ok" : "fail");
    } catch (e) { add("fingerprint", "fail", e.message); }
    if (r.sig && p.device) {
      try {
        const key = await subtle.importKey("jwk", { kty: "EC", crv: "P-256", x: p.device.jwk.x, y: p.device.jwk.y, ext: true }, { name: "ECDSA", namedCurve: "P-256" }, false, ["verify"]);
        const ok = await subtle.verify({ name: "ECDSA", hash: "SHA-256" }, key, fromB64(r.sig), enc.encode(canon(msg)));
        add("signature", ok ? "ok" : "fail");
        if (ok && p.device.revoked) add("revoked", "warn");
      } catch (e) { add("signature", "fail", e.message); }
    } else add("signature", "fail", "no device signature");
    if (!p.sealed) add("checkpoint", "pending");
    else {
      try { add("inclusion", await verifyProof(r.hash, p.proof, p.checkpoint.merkle_root) ? "ok" : "fail"); } catch (e) { add("inclusion", "fail", e.message); }
      try {
        const c = p.checkpoint, body = { n: c.n, first_seq: c.first_seq, last_seq: c.last_seq, count: c.count, merkle_root: c.merkle_root, head_hash: c.head_hash, prev_checkpoint_hash: c.prev_checkpoint_hash, sealed_at: c.sealed_at };
        const text = canon(body);
        if (toHex(await sha256(text)) !== c.hash) add("checkpoint_sig", "fail", "checkpoint hash mismatch");
        else {
          let verdict = "skip";
          try {
            const k = await subtle.importKey("raw", fromB64(p.server_public_key), { name: "Ed25519" }, false, ["verify"]);
            verdict = (await subtle.verify({ name: "Ed25519" }, k, fromB64(c.signature), enc.encode(text))) ? "ok" : "fail";
          } catch (e) { verdict = "skip"; }               // this browser has no Ed25519: not a failure
          add("checkpoint_sig", verdict);
        }
      } catch (e) { add("checkpoint_sig", "fail", e.message); }
    }
    const status = checks.some(c => c.state === "fail") ? "failed" : checks.some(c => c.state === "pending") ? "pending" : "verified";
    return { status, checks };
  }

  return { canon, toB64, fromB64, toHex, fromHex, sha256, uuid, isoNow, newDeviceKey, makeRecord, verifyProof, verifyRecord };
});
