#!/usr/bin/env python3
"""Independent verifier for a Sakshi ledger export.

Needs only Python 3 and the `cryptography` package - no Sakshi server code is
imported on purpose, so a third party can audit the ledger without trusting it.

    python sakshi/verifier.py export.json
    python sakshi/verifier.py http://localhost:8000          # fetches /api/export
    python sakshi/verifier.py export.json --proof proof.json # check one record's inclusion proof
Exit status 0 = ledger intact, 1 = problems found.
"""
import base64, hashlib, json, sys
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec, ed25519
from cryptography.hazmat.primitives.asymmetric.utils import encode_dss_signature

GENESIS = "0" * 64


def canon(o): return json.dumps(o, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
def sha(s): return hashlib.sha256(s if isinstance(s, bytes) else s.encode()).hexdigest()
def b64d(s):
    s = s.replace("-", "+").replace("_", "/"); return base64.b64decode(s + "=" * (-len(s) % 4))
def _leaf(h): return hashlib.sha256(b"\x00" + bytes.fromhex(h)).digest()
def _node(a, b): return hashlib.sha256(b"\x01" + a + b).digest()


def merkle_root(hs):
    lvl = [_leaf(h) for h in hs]
    while len(lvl) > 1:
        nxt = [_node(lvl[i], lvl[i + 1]) for i in range(0, len(lvl) - 1, 2)]
        if len(lvl) % 2: nxt.append(lvl[-1])
        lvl = nxt
    return lvl[0].hex()


def check_proof(leaf_hex, proof, root_hex):
    cur = _leaf(leaf_hex)
    for s in proof:
        sib = bytes.fromhex(s["hash"]); cur = _node(sib, cur) if s["side"] == "L" else _node(cur, sib)
    return cur.hex() == root_hex


def _dev_ok(jwk, msg, sig):
    try:
        pub = ec.EllipticCurvePublicNumbers(int.from_bytes(b64d(jwk["x"]), "big"), int.from_bytes(b64d(jwk["y"]), "big"), ec.SECP256R1()).public_key()
        raw = b64d(sig)
        pub.verify(encode_dss_signature(int.from_bytes(raw[:32], "big"), int.from_bytes(raw[32:], "big")), msg.encode(), ec.ECDSA(hashes.SHA256()))
        return len(raw) == 64
    except Exception:
        return False


def audit(exp):
    """Return a report dict: {ok, records, checkpoints, problems[]}."""
    problems = []
    devs = {d["id"]: d for d in exp.get("devices", [])}
    recs = sorted(exp.get("records", []), key=lambda r: r["seq"])
    prev, by_seq = GENESIS, {}
    for i, r in enumerate(recs, 1):
        s = r["seq"]; by_seq[s] = r
        if s != i:
            problems.append(f"seq {i}: record missing or reordered (found seq {s})"); prev = r["hash"]; continue
        msg = {"v": 1, "id": r["id"], "asset_id": r["asset_id"], "kind": r["kind"], "device_id": r["device_id"],
               "client_ts": r["client_ts"], "payload": r["payload"]}
        if r["prev_hash"] != prev:
            problems.append(f"seq {s}: chain link broken (prev_hash does not match previous record)")
        body = {"seq": s, "server_ts": r["server_ts"], "geo_distance_m": r["geo_distance_m"], "msg": msg, "sig": r["sig"]}
        if sha(r["prev_hash"] + "|" + canon(body)) != r["hash"]:
            problems.append(f"seq {s}: record content was altered (hash mismatch)")
        if r["kind"] == "citizen_report":
            if r["device_id"] is not None or r["sig"] is not None:
                problems.append(f"seq {s}: citizen report carries a device signature field")
        else:
            d = devs.get(r["device_id"])
            if not d: problems.append(f"seq {s}: signed by unknown device {r['device_id']}")
            elif not _dev_ok(d["jwk"], canon(msg), r["sig"] or ""): problems.append(f"seq {s}: device signature invalid")
        prev = r["hash"]
    try:
        pub = ed25519.Ed25519PublicKey.from_public_bytes(base64.b64decode(exp["server_public_key"]))
    except Exception:
        pub = None; problems.append("server public key missing or malformed")
    pcp, pl = GENESIS, 0
    for c in sorted(exp.get("checkpoints", []), key=lambda c: c["n"]):
        n = c["n"]
        body = {k: c[k] for k in ("n", "first_seq", "last_seq", "count", "merkle_root", "head_hash", "prev_checkpoint_hash", "sealed_at")}
        if c["prev_checkpoint_hash"] != pcp: problems.append(f"checkpoint {n}: previous-checkpoint link broken")
        if c["first_seq"] != pl + 1: problems.append(f"checkpoint {n}: gap or overlap in sealed range")
        if sha(canon(body)) != c["hash"]: problems.append(f"checkpoint {n}: checkpoint hash mismatch")
        if pub:
            try: pub.verify(base64.b64decode(c["signature"]), canon(body).encode())
            except InvalidSignature: problems.append(f"checkpoint {n}: server signature invalid")
        span = [by_seq.get(q) for q in range(c["first_seq"], c["last_seq"] + 1)]
        if any(x is None for x in span) or len(span) != c["count"]:
            problems.append(f"checkpoint {n}: sealed records are missing (deleted after sealing)")
        else:
            if merkle_root([x["hash"] for x in span]) != c["merkle_root"]: problems.append(f"checkpoint {n}: Merkle root does not match records")
            if span[-1]["hash"] != c["head_hash"]: problems.append(f"checkpoint {n}: head hash does not match records")
        pcp, pl = c["hash"], c["last_seq"]
    return {"ok": not problems, "records": len(recs), "checkpoints": len(exp.get("checkpoints", [])),
            "sealed_records": pl, "unsealed_records": max(0, len(recs) - pl), "problems": problems}


def main(argv):
    if not argv:
        print(__doc__); return 2
    src = argv[0]
    if src.startswith("http"):
        from urllib.request import urlopen
        exp = json.load(urlopen(src.rstrip("/") + "/api/export"))
    else:
        exp = json.load(open(src))
    if "--proof" in argv:
        p = json.load(open(argv[argv.index("--proof") + 1]))
        ok = p.get("sealed") and check_proof(p["record"]["hash"], p["proof"], p["checkpoint"]["merkle_root"])
        print("proof VALID" if ok else "proof INVALID"); return 0 if ok else 1
    rep = audit(exp)
    print(f"records checked: {rep['records']}  checkpoints: {rep['checkpoints']}  unsealed tail: {rep['unsealed_records']}")
    for p in rep["problems"]: print("  PROBLEM:", p)
    print("LEDGER INTACT" if rep["ok"] else f"LEDGER TAMPERED ({len(rep['problems'])} problem(s))")
    return 0 if rep["ok"] else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
