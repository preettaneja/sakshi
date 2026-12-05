#!/usr/bin/env python3
"""External witness: copy a server's signed checkpoints into a file you keep somewhere the operator cannot edit.

    python tools/witness.py https://your-sakshi-server witness/

Appends each NEW checkpoint to <dir>/checkpoints.jsonl and pins the server's public key in <dir>/server_public_key.txt.
If the server ever reports a checkpoint that differs from one already witnessed, or fewer checkpoints than before,
or a different key, it prints an ALERT and exits with status 2: history was rewritten after the fact.
Run it on a schedule (see .github/workflows/witness.yml) and commit the file to a public repo.

    python tools/witness.py --demo https://your-demo-server witness/

--demo is for a demo deployment whose disk is wiped on restart (for example Render's free plan), which gives the
server a fresh key and a fresh ledger. A key change then starts a new epoch instead of failing: the old key and
checkpoints move to <dir>/epochs/<time>/ and the reset is logged in <dir>/resets.log, so it stays public. A changed
or cut history under the SAME key still raises an ALERT. An unreachable server is a warning, not a failure.
Never use --demo for a real deployment: there a key change must be treated as an alarm.
"""
import base64, json, os, sys, time, urllib.request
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


def fetch(url, tries=4, wait=20):
    """GET a JSON document, retrying so a sleeping free-plan server has time to wake up."""
    for i in range(tries):
        try:
            with urllib.request.urlopen(url, timeout=90) as r:
                return json.load(r)
        except (OSError, ValueError) as e:
            if i == tries - 1:
                raise
            print(f"fetch failed ({e}); retrying in {wait * (i + 1)} s")
            time.sleep(wait * (i + 1))

def new_epoch(outdir, keyfile, log, old_key, new_key, now=None):
    """Archive the witnessed epoch of a demo server that was reset, and log the reset publicly."""
    stamp = now or datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    dest = os.path.join(outdir, "epochs", stamp)
    os.makedirs(dest, exist_ok=True)
    for f in (keyfile, log):
        if os.path.exists(f):
            os.replace(f, os.path.join(dest, os.path.basename(f)))
    with open(os.path.join(outdir, "resets.log"), "a") as f:
        f.write(f"{stamp} demo server reset: key {old_key} -> {new_key}; previous epoch in epochs/{stamp}/\n")
    print(f"NOTICE: server key changed (demo reset); previous epoch archived in {dest}")

def main(argv):
    demo = "--demo" in argv
    argv = [a for a in argv if a != "--demo"]
    if len(argv) != 2:
        print(__doc__); return 2
    base, outdir = argv[0].rstrip("/"), argv[1]
    os.makedirs(outdir, exist_ok=True)
    try:
        data = fetch(base + "/api/checkpoints", **({} if demo else {"tries": 1}))
    except (OSError, ValueError) as e:
        if not demo:
            raise
        print(f"::warning::witness could not reach {base} ({e}); nothing witnessed this run")
        return 0
    keyfile, log = os.path.join(outdir, "server_public_key.txt"), os.path.join(outdir, "checkpoints.jsonl")
    if os.path.exists(keyfile):
        pinned = open(keyfile).read().strip()
        if pinned != data["server_public_key"]:
            if not demo:
                print("ALERT: the server's public key changed since it was first witnessed"); return 2
            new_epoch(outdir, keyfile, log, pinned, data["server_public_key"])
    if not os.path.exists(keyfile):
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
