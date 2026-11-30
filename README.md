# Sakshi — a public proof ledger for public assets

*Sakshi* (साक्षी) means **witness**. Roads, water points, streetlights and bridges are maintained with money the public
pays for, yet the inspection record behind them is usually a paper register or a spreadsheet that anyone with edit
access can quietly change. Sakshi is small digital infrastructure that makes those records **hard to fake, usable with no
network, and checkable by anyone**. It contains no AI — only signatures, hashes and plain engineering.

Built for the *Build 2036* hackathon, track **Digital Infrastructure**.

## What it does

| Capability | How |
|---|---|
| **Works offline** | The inspector app is a PWA. Records are saved in the phone (IndexedDB) and synced when a network appears. Sync is idempotent, so a retry never duplicates. |
| **Signed on the phone** | Each phone makes an ECDSA P-256 key that is non-extractable. Every record is signed on the device, so not even the server admin can forge an inspector's record. |
| **Hash-chained ledger** | Every record's hash covers the previous record. Editing or deleting anything breaks every later link. |
| **Daily signed checkpoints** | A Merkle root over all new records is signed by the server (Ed25519) and linked to the previous checkpoint. Rewriting history requires the server key *and* every device key. |
| **Inclusion proofs** | Any citizen can check in the browser that a given record is inside a signed checkpoint (about 1 KB proof). |
| **Independent verifier** | `sakshi/verifier.py` re-checks the whole ledger using only Python + `cryptography` — it imports no server code. |
| **Repair deadlines (SLA)** | A score of 1–2 opens a defect with a deadline (critical 48 h, major 7 days). Overdue defects are public. A signed repair record closes it. |
| **Proof of presence** | The distance between the phone's GPS and the asset is stored inside the chained record. |
| **QR asset labels** | `/api/qr/<asset>.svg` produces a printable label that opens the inspector form for that asset. |
| **Citizen reports** | Anyone can file a report on an asset; it is rate-limited and clearly marked *unsigned*. |
| **Photo evidence** | Only the SHA-256 of the photo is recorded, keeping payloads tiny for 2G/3G links. |

## Run it

```bash
pip install -r requirements.txt
SAKSHI_ADMIN_TOKEN=change-me uvicorn sakshi.app:get_app --factory --port 8000
# in another terminal: load a demo dataset (uses the same token)
SAKSHI_ADMIN_TOKEN=change-me python tools/seed_demo.py http://localhost:8000
```

Open <http://localhost:8000> (public ledger) and <http://localhost:8000/inspector.html> (field app).
To register a phone: `POST /api/enrol-codes` with header `X-Admin-Token` and body `{"role":"inspector"}` (or `engineer`);
type the returned one-time code into the app. Phones need HTTPS (or `localhost`) for the camera, GPS and service worker.

```bash
python sakshi/verifier.py http://localhost:8000    # audit the live ledger independently
python tools/tamper_demo.py http://localhost:8000  # watch a dishonest edit get caught
python tools/bench.py 2000                         # throughput numbers on your machine
docker build -t sakshi . && docker run -p 8000:8000 -v sakshi-data:/data -e SAKSHI_ADMIN_TOKEN=change-me sakshi
```

If `SAKSHI_ADMIN_TOKEN` is not set the server uses the public demo token `demo-admin` and prints a warning. Never deploy that way.

## Tests

```bash
pip install -r requirements-dev.txt && python -m pytest -q
```

28 tests cover: signature checks, roles, revocation, one-time enrolment codes, idempotent sync, validation, SLA escalation and closure,
rate limiting, Merkle proofs for every leaf of trees of size 1–17, and **tamper detection** (edited record, deleted record, deleted sealed
tail, a fully re-computed forged chain, a forged checkpoint). Node-based tests check that the browser's signing and canonical JSON are
byte-compatible with the Python server.

## Design

```
 Phone (PWA, offline)            Server (FastAPI + SQLite)                Anyone
 sign -> queue -> sync  ───────► verify sig · append to hash chain ─────► read-only API, dashboard
 ECDSA P-256, WebCrypto          defects/SLA · seal Merkle checkpoint     verifier.py  (no trust in server)
                                 Ed25519-signed, chained                  browser-side inclusion proof
```

Record hash = `SHA256(prev_hash | canonical_json({seq, server_ts, geo_distance_m, msg, sig}))`, where `msg` is the canonical JSON the
phone signed. Canonical JSON = sorted keys, no whitespace, **integers only** (coordinates are micro-degrees) so every language
produces identical bytes.

## Honest limits (read before relying on it)

* **Unsealed tail.** Records not yet covered by a checkpoint can be removed by whoever controls the server without detection until the next seal. Seal often and publish checkpoint roots somewhere the operator cannot edit (a second witness server, a public repo, a newspaper notice).
* **A malicious operator can still withhold** records or refuse to seal; Sakshi makes *alteration* detectable, not *omission before sealing*.
* **A stolen unlocked phone can sign** until an admin revokes it. The key cannot be copied off the device, but it can be used on it.
* **GPS presence is evidence, not proof**; GPS can be spoofed. Photo hashes prove a file existed, not what it shows.
* **Citizen reports are unauthenticated** and only rate-limited per IP.
* Single-node SQLite and one shared admin token: fine for a pilot, not a hardened government deployment. There is no user login, audit of admin actions, or key rotation yet.
* The Dockerfile and the browser UI were smoke-tested in headless Chrome here; the Docker image itself was not built in the sandbox.

## Layout

`sakshi/core.py` primitives · `store.py` ledger + defects · `app.py` API · `verifier.py` independent auditor · `devsim.py` simulated phone ·
`static/` PWA and dashboard · `tools/` seed, tamper demo, bench · `tests/`
