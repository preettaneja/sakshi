#!/usr/bin/env python3
"""External witness: copy a server's signed checkpoints into a file you keep somewhere the operator cannot edit.

    python tools/witness.py https://your-sakshi-server witness/

Appends each NEW checkpoint to <dir>/checkpoints.jsonl and pins the server's public key in <dir>/server_public_key.txt.
If the server ever reports a checkpoint that differs from one already witnessed, or fewer checkpoints than before,
or a different key, it prints an ALERT and exits with status 2: history was rewritten after the fact.
Run it on a schedule (see .github/workflows/witness.yml) and commit the file to a public repo.
"""
import base64, json, os, sys, urllib.request
from datetime import datetime, timezone
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric import ed25519

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from sakshi import verifier as v  # standalone module: only needs `cryptography`

KEYS = ("n", "first_seq", "last_seq", "count", "merkle_root", "head_hash", "prev_checkpoint_hash", "sealed_at")


def check(c, pub, prev_hash):
    """Return None if checkpoint c is internally valid and links to prev_hash, else a reason."""
    body = {k: c[k] for k in KEYS}
    if c["prev_checkpoint_hash"] != prev_hash:
        return "previous-checkpoint link broken"
    if v.sha(v.canon(body)) != c["hash"]:
        return "hash mismatch"
    try:
        pub.verify(base64.b64decode(c["signature"]), v.canon(body).encode())
    except (InvalidSignature, ValueError):
        return "server signature invalid"
    return None


def merge(witnessed, fetched, server_key_b64, now=None):
    """Compare what the server reports with what was already witnessed. Returns (new_entries, problems)."""
    now = now or datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    problems, new = [], []
    try:
        pub = ed25519.Ed25519PublicKey.from_public_bytes(base64.b64decode(server_key_b64))
    except ValueError:
        return [], ["server public key is malformed"]
    if len(fetched) < len(witnessed):
        problems.append(f"server reports {len(fetched)} checkpoints but {len(witnessed)} were witnessed: history was cut")
    known, prev = {w["n"]: w for w in witnessed}, v.GENESIS
    for c in sorted(fetched, key=lambda c: c["n"]):
        err = check(c, pub, prev)
        if err:
            problems.append(f"checkpoint {c['n']}: {err}")
        if c["n"] in known:
            if known[c["n"]]["hash"] != c["hash"]:
                problems.append(f"checkpoint {c['n']}: differs from the witnessed copy (history was rewritten)")
        else:
            new.append({**{k: c[k] for k in KEYS}, "hash": c["hash"], "signature": c["signature"], "witnessed_at": now})
        prev = c["hash"]
    return new, problems


def main(argv):
    if len(argv) != 2:
        print(__doc__); return 2
    base, outdir = argv[0].rstrip("/"), argv[1]
    os.makedirs(outdir, exist_ok=True)
    with urllib.request.urlopen(base + "/api/checkpoints", timeout=30) as r:
        data = json.load(r)
    keyfile, log = os.path.join(outdir, "server_public_key.txt"), os.path.join(outdir, "checkpoints.jsonl")
    if os.path.exists(keyfile):
        pinned = open(keyfile).read().strip()
        if pinned != data["server_public_key"]:
            print("ALERT: the server's public key changed since it was first witnessed"); return 2
    else:
        open(keyfile, "w").write(data["server_public_key"] + "\n")
    witnessed = [json.loads(x) for x in open(log) if x.strip()] if os.path.exists(log) else []
    new, problems = merge(witnessed, data["checkpoints"], data["server_public_key"])
    for p in problems:
        print("ALERT:", p)
    if problems:
        return 2
    with open(log, "a") as f:
        for e in new:
            f.write(json.dumps(e, sort_keys=True) + "\n")
    print(f"witnessed {len(witnessed) + len(new)} checkpoints ({len(new)} new)")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
