<div align="center">

<img src="sakshi/static/icon.svg" alt="Sakshi" width="96" height="96">

# Sakshi · साक्षी

**A public proof ledger for public assets.**
Inspection records for roads, water points, streetlights and bridges that are hard to fake, work with no network, and can be checked by anyone.

[![CI](https://github.com/preettaneja/sakshi/actions/workflows/ci.yml/badge.svg)](https://github.com/preettaneja/sakshi/actions/workflows/ci.yml)
![Tests](https://img.shields.io/badge/tests-28%20passing-2ea44f)
![Python](https://img.shields.io/badge/python-3.12-3776ab?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-009688?logo=fastapi&logoColor=white)
![PWA](https://img.shields.io/badge/PWA-offline--first-5a0fc8)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue)](LICENSE)
![Build 2036](https://img.shields.io/badge/Build%202036-Digital%20Infrastructure-ff6f00)

[Why](#why-sakshi) · [Features](#features) · [How it works](#how-it-works) · [Quick start](#quick-start) · [Tests](#tests) · [Honest limits](#honest-limits)

</div>

---

## Why Sakshi

*Sakshi* (साक्षी) means **witness**. Public assets are maintained with money the public pays for, yet the inspection record behind them is usually a paper register or a spreadsheet that anyone with edit access can quietly change.

Sakshi is small digital infrastructure that fixes that with **signatures, hashes and plain engineering**. It contains no AI and no blockchain.

| | |
|---|---|
| **Hard to fake** | Records are signed on the inspector's phone and chained together, so an edit or deletion is detectable. |
| **Works offline** | A PWA that saves records on the device and syncs when a network appears. |
| **Checkable by anyone** | Citizens verify a record in the browser. An independent auditor re-checks the whole ledger without trusting the server. |

> Built for the **Build 2036** hackathon, track **Digital Infrastructure**.

## Features

| Capability | How it works |
|---|---|
| 📴 **Offline first** | The inspector app is a PWA. Records are saved in the phone (IndexedDB) and synced when a network appears. Sync is idempotent, so a retry never duplicates. |
| ✍️ **Signed on the phone** | Each phone creates a non-extractable ECDSA P-256 key. Every record is signed on the device, so not even the server admin can forge an inspector's record. |
| 🔗 **Hash-chained ledger** | Every record's hash covers the previous record. Editing or deleting anything breaks every later link. |
| 🧾 **Daily signed checkpoints** | A Merkle root over all new records is signed by the server (Ed25519) and linked to the previous checkpoint. Rewriting history needs the server key *and* every device key. |
| 🌳 **Inclusion proofs** | Any citizen can check in the browser that a record is inside a signed checkpoint (about 1 KB proof). |
| 🔍 **Independent verifier** | `sakshi/verifier.py` re-checks the whole ledger using only Python and `cryptography`. It imports no server code. |
| ⏱️ **Repair deadlines (SLA)** | A score of 1–2 opens a defect with a deadline (critical 48 h, major 7 days). Overdue defects are public. A signed repair record closes it. |
| 📍 **Proof of presence** | The distance between the phone's GPS and the asset is stored inside the chained record. |
| 🏷️ **QR asset labels** | `/api/qr/<asset>.svg` makes a printable label that opens the inspector form for that asset. |
| 📣 **Citizen reports** | Anyone can file a report on an asset. It is rate-limited and clearly marked *unsigned*. |
| 📷 **Photo evidence** | Only the SHA-256 of the photo is recorded, keeping payloads tiny for 2G/3G links. |

## How it works

```mermaid
flowchart TB
    subgraph Phone["📱 Phone (PWA, offline)"]
        A[Inspect asset] --> B["Sign record<br/>ECDSA P-256 · WebCrypto"]
        B --> C[(IndexedDB queue)]
    end
    subgraph Server["🖥️ Server (FastAPI + SQLite)"]
        D["Verify signature"] --> E["Append to hash chain"]
        E --> F["Defects and SLA"]
        E --> G["Seal Merkle checkpoint<br/>Ed25519 · chained"]
    end
    subgraph Anyone["🌍 Anyone"]
        H["Public dashboard<br/>read-only API"]
        I["verifier.py<br/>no trust in server"]
        J["Browser-side<br/>inclusion proof"]
    end
    C -- "sync (idempotent)" --> D
    G --> H
    G --> I
    G --> J
```

**Record hash**

```
SHA256( prev_hash | canonical_json({seq, server_ts, geo_distance_m, msg, sig}) )
```

`msg` is the canonical JSON the phone signed. Canonical JSON means sorted keys, no whitespace and **integers only** (coordinates are micro-degrees), so every language produces identical bytes. Node-based tests check that the browser and the Python server agree byte for byte.

## Quick start

```bash
pip install -r requirements.txt
SAKSHI_ADMIN_TOKEN=change-me uvicorn sakshi.app:get_app --factory --port 8000

# in another terminal: load a demo dataset (uses the same token)
SAKSHI_ADMIN_TOKEN=change-me python tools/seed_demo.py http://localhost:8000
```

Then open:

- <http://localhost:8000> for the public ledger
- <http://localhost:8000/inspector.html> for the field app

To register a phone, call `POST /api/enrol-codes` with the header `X-Admin-Token` and body `{"role":"inspector"}` (or `engineer`), then type the returned one-time code into the app. Phones need HTTPS (or `localhost`) for the camera, GPS and service worker.

> [!WARNING]
> If `SAKSHI_ADMIN_TOKEN` is not set, the server uses the public demo token `demo-admin` and prints a warning. Never deploy that way.

### Try the trust model

```bash
python sakshi/verifier.py http://localhost:8000    # audit the live ledger independently
python tools/tamper_demo.py http://localhost:8000  # watch a dishonest edit get caught
python tools/bench.py 2000                         # throughput numbers on your machine
```

### Docker

```bash
docker build -t sakshi .
docker run -p 8000:8000 -v sakshi-data:/data -e SAKSHI_ADMIN_TOKEN=change-me sakshi
```

## Tests

```bash
pip install -r requirements-dev.txt && python -m pytest -q
```

**28 tests** run in CI on every push. They cover:

- signature checks, roles, revocation and one-time enrolment codes
- idempotent sync and validation
- SLA escalation and closure, and rate limiting
- Merkle proofs for every leaf of trees of size 1–17
- **tamper detection**: an edited record, a deleted record, a deleted sealed tail, a fully re-computed forged chain, and a forged checkpoint
- browser and server byte-compatibility for signing and canonical JSON

## Honest limits

Read this before relying on Sakshi. It is a pilot, and these are known gaps.

- **Unsealed tail.** Records not yet covered by a checkpoint can be removed by whoever controls the server without detection until the next seal. Seal often and publish checkpoint roots somewhere the operator cannot edit (a second witness server, a public repo, a newspaper notice).
- **A malicious operator can still withhold** records or refuse to seal. Sakshi makes *alteration* detectable, not *omission before sealing*.
- **A stolen unlocked phone can sign** until an admin revokes it. The key cannot be copied off the device, but it can be used on it.
- **GPS presence is evidence, not proof.** GPS can be spoofed. Photo hashes prove a file existed, not what it shows.
- **Citizen reports are unauthenticated** and only rate-limited per IP.
- **Pilot-grade operations.** Single-node SQLite and one shared admin token. There is no user login, audit of admin actions, or key rotation yet.
- The Dockerfile and browser UI were smoke-tested in headless Chrome. The Docker image itself was not built in the sandbox.

## Project layout

```
sakshi/
├── sakshi/
│   ├── core.py        # crypto and ledger primitives
│   ├── store.py       # ledger + defects (SQLite)
│   ├── app.py         # FastAPI API
│   ├── verifier.py    # independent auditor
│   ├── devsim.py      # simulated phone
│   └── static/        # PWA inspector app and public dashboard
├── tools/             # seed_demo, tamper_demo, bench
├── tests/             # ledger, tamper and JS-interop tests
├── Dockerfile
└── .github/workflows/ci.yml
```

## License

[MIT](LICENSE)
