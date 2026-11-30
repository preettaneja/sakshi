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

  return { canon, toB64, toHex, fromHex, sha256, uuid, isoNow, newDeviceKey, makeRecord, verifyProof };
});
