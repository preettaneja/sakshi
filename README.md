<div align="center">

<img src="sakshi/static/icon.svg" alt="Sakshi" width="96" height="96">

# Sakshi · साक्षी

**A public proof ledger for public assets, built for the age of AI-generated fakes.**
Inspection records for roads, drains, streetlights and water points that are hard to forge, work with no network, and can be checked by anyone.

[![CI](https://github.com/preettaneja/sakshi/actions/workflows/ci.yml/badge.svg)](https://github.com/preettaneja/sakshi/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/python-3.12-3776ab?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-009688?logo=fastapi&logoColor=white)
![PWA](https://img.shields.io/badge/PWA-offline--first-5a0fc8)
![हिन्दी](https://img.shields.io/badge/English%20%2B-%E0%A4%B9%E0%A4%BF%E0%A4%A8%E0%A5%8D%E0%A4%A6%E0%A5%80-e8590c)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue)](LICENSE)
![Build 2036](https://img.shields.io/badge/Build%202036-Digital%20Infrastructure-ff6f00)

**[▶ Live demo](https://sakshi-ih7u.onrender.com)** · [Verify a record](https://sakshi-ih7u.onrender.com/verify.html#/a/RD-0001) · [Why](#why-sakshi) · [Features](#features) · [How it works](#how-it-works) · [Quick start](#quick-start) · [Deploy a demo](#deploy-a-live-demo) · [Threat model](#limits-and-threat-model) · [Pilot](#pilot-indore) · [Team](#team)

</div>

---

## Why Sakshi

*Sakshi* (साक्षी) means **witness**. Public assets are maintained with money the public pays for, yet the inspection record behind them is usually a paper register or a spreadsheet that anyone with edit access can quietly change. Today a report can also be fabricated in minutes, with generated text and generated photos.

Sakshi answers with **signatures, hashes and plain engineering**. The point is not to detect fakes with more AI. It is to make a record **verifiable**: a fabricated report cannot carry a valid signature from an enrolled inspector's phone, and an edited one no longer matches its fingerprint.

| | |
|---|---|
| **Hard to fake** | Records are signed on the inspector's phone and chained together, so an edit or deletion is detectable. |
| **Works offline** | A bilingual (English and Hindi) PWA that saves records on the device and syncs when a network appears. |
| **Checkable by anyone** | Scan the QR label on an asset and your own browser verifies the latest record. An independent auditor re-checks the whole ledger without trusting the server. |

> Built for the **Build 2036** hackathon, track **Digital Infrastructure** (verifiable trust layers, AI-resilient integrity, civic governance).

## Features

| Capability | How it works |
|---|---|
| 📴 **Offline first** | The inspector app is a PWA. Records are saved in the phone (IndexedDB) and synced when a network appears. Sync is idempotent, so a retry never duplicates. |
| ✍️ **Signed on the phone** | Each phone creates a non-extractable ECDSA P-256 key. Every record is signed on the device, so not even the server admin can forge an inspector's record. |
| 🔗 **Hash-chained ledger** | Every record's hash covers the previous record. Editing or deleting anything breaks every later link. |
| 🧾 **Signed checkpoints** | A Merkle root over all new records is signed by the server (Ed25519) and linked to the previous checkpoint. Sealing can run automatically (`SAKSHI_AUTOSEAL_MINUTES`). |
| ✅ **"Verify this record" page** | The QR label opens a public page, in Hindi and English, that re-checks the latest inspection in the visitor's browser: fingerprint, phone signature, Merkle proof, checkpoint signature. |
| 🔍 **Independent verifier** | `sakshi/verifier.py` re-checks the whole ledger using only Python and `cryptography`. It imports no server code. |
| 🪪 **Verifiable-credential-style records** | `GET /api/records/{id}/credential` returns a W3C VC-shaped document with a `did:jwk` issuer. Check one on its own with `verifier.py --credential`. |
| 🚩 **Rule-based risk flags** | Plain rules, not machine learning, flag records signed far from the asset, impossible travel, rapid signing, bursts, reused photos and late uploads. Advisory only. |
| ⏱️ **Repair deadlines (SLA)** | A score of 1–2 opens a defect with a deadline (critical 48 h, major 7 days). Overdue defects are public. A signed repair record closes it. |
| 📍 **Proof of presence** | The distance between the phone's GPS and the asset is stored inside the chained record. |
| 🏷️ **QR asset labels** | `/api/qr/<asset>.svg` makes a printable label that opens the public verify page for that asset. |
| 📣 **Citizen reports** | Anyone can file a report on an asset. It is rate-limited and clearly marked *unsigned*. No contact details are stored. |
| 📷 **Photo evidence** | Only the SHA-256 of the photo is recorded, keeping payloads tiny for 2G/3G links. |
| 🌐 **Open API and public witness** | Every read is public with OpenAPI docs at `/docs`. `tools/witness.py` mirrors signed checkpoints to a public file ([`witness/`](witness)). See [docs/DPI.md](docs/DPI.md). |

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
        J["Browser-side<br/>verify page"]
        K["Public witness log<br/>checkpoint hashes"]
    end
    C -- "sync (idempotent)" --> D
    G --> H
    G --> I
    G --> J
    G --> K
```

**Record hash**

```
SHA256( prev_hash | canonical_json({seq, server_ts, geo_distance_m, msg, sig}) )
```

`msg` is the canonical JSON the phone signed. Canonical JSON means sorted keys, no whitespace and **integers only** (coordinates are micro-degrees), so every language produces identical bytes. Node-based tests check that the browser and the Python server agree byte for byte.

### Rule-based risk flags

Seven transparent rules run over data already in the ledger (list them at `GET /api/risk-flags`). They are heuristics, so they are labelled **advisory**: a flag tells a supervisor where to look first and never calls a record false.

| Rule | Fires when |
|---|---|
| `far_from_asset` | GPS was more than 200 m from the asset (high above 1 km) |
| `implausible_travel` | One phone signed at two assets faster than 120 km/h would allow |
| `rapid_signing` | Two records from one phone less than 20 s apart |
| `burst` | 8 or more records from one phone within 10 minutes |
| `reused_photo` | The photo fingerprint was already used on an earlier record |
| `no_location` | An inspection of a mapped asset carries no GPS |
| `backdated` | The record reached the server more than 72 h after it was signed |

## Quick start

```bash
pip install -r requirements.txt
SAKSHI_ADMIN_TOKEN=change-me SAKSHI_SEED_DEMO=1 SAKSHI_DEMO_OPEN_ENROL=1 \
  uvicorn sakshi.app:get_app --factory --port 8000
```

`SAKSHI_SEED_DEMO=1` fills an empty ledger with a realistic dataset, including a few deliberately suspicious records so the risk flags have something to show. Then open:

- <http://localhost:8000> for the public ledger
- <http://localhost:8000/verify.html#/a/RD-0001> for the citizen verify page
- <http://localhost:8000/inspector.html> for the field app (press **Get a demo code** to register a phone)

To seed a running server over HTTP instead, use `SAKSHI_ADMIN_TOKEN=change-me python tools/seed_demo.py http://localhost:8000`.
To register a phone for real use, call `POST /api/enrol-codes` with the header `X-Admin-Token` and body `{"role":"inspector"}` (or `engineer`), then type the returned one-time code into the app. Phones need HTTPS (or `localhost`) for the camera, GPS and service worker.

> [!WARNING]
> If `SAKSHI_ADMIN_TOKEN` is not set, the server uses the public demo token `demo-admin` and prints a warning. Never deploy that way. Never set `SAKSHI_DEMO_OPEN_ENROL` on a real deployment: it lets anyone register a phone.

### Try the trust model

```bash
python sakshi/verifier.py http://localhost:8000    # audit the live ledger independently
python tools/tamper_demo.py http://localhost:8000  # watch a dishonest edit get caught
python tools/bench.py 2000                         # throughput numbers on your machine
curl localhost:8000/api/records/<id>/credential > rec.json && python sakshi/verifier.py --credential rec.json
```

### Configuration

| Variable | Default | Purpose |
|---|---|---|
| `SAKSHI_ADMIN_TOKEN` | `demo-admin` (warns) | Secret for admin endpoints. Failed attempts are throttled per IP. |
| `SAKSHI_DATA` | `./data` | Folder for the SQLite ledger and the server signing key. |
| `SAKSHI_AUTOSEAL_MINUTES` | `0` (off) | Seal a checkpoint automatically at this interval when there are new records. |
| `SAKSHI_AUDIT_CACHE_SECONDS` | `20` | Cache the whole-ledger audit so the dashboard stays cheap on a large ledger. |
| `SAKSHI_SEED_DEMO` | off | Seed an empty ledger with the demo dataset at start-up. |
| `SAKSHI_DEMO_OPEN_ENROL` | off | Demo only: public "Get a demo code" button. |
| `PORT` | `8000` | Listen port in the Docker image (Render, Railway and Fly set it for you). |

### Docker

```bash
docker build -t sakshi .
docker run -p 8000:8000 -v sakshi-data:/data -e SAKSHI_ADMIN_TOKEN=change-me sakshi
```

The image runs as a non-root user and has a health check. CI builds it and smoke-tests it on every push.

## Deploy a live demo

Live now: **https://sakshi-ih7u.onrender.com** (Render free plan: the first request after idle can take about a minute to wake the service).

The repo ships with [`render.yaml`](render.yaml). On Render choose **New + → Blueprint**, pick this repository and apply. It builds the Docker image, generates a random admin token, seeds the demo data and turns on auto-sealing. Railway and Fly.io also work straight from the Dockerfile: set `SAKSHI_ADMIN_TOKEN`, `SAKSHI_SEED_DEMO=1`, `SAKSHI_DEMO_OPEN_ENROL=1` and `SAKSHI_AUTOSEAL_MINUTES=30`.

On a free plan the ledger resets when the service restarts, and the seed recreates it. For a real pilot attach a persistent volume at `/data` and drop the two demo variables.

To witness the live server's checkpoints in this repo, set the repository variable `SAKSHI_URL` to the deployed address. The `witness` workflow then runs every six hours and commits new checkpoints to [`witness/`](witness).

## Tests

```bash
pip install -r requirements-dev.txt && ruff check . && python -m pytest -q
```

**50 tests** run in CI on every push, alongside lint and a Docker build with a smoke test. They cover:

- signature checks, roles, revocation and one-time enrolment codes
- idempotent sync, validation and input hardening (coordinate ranges, asset ids, malformed fields)
- SLA escalation and closure, rate limiting and admin brute-force throttling
- Merkle proofs for every leaf of trees of size 1–17
- **tamper detection**: an edited record, a deleted record, a deleted sealed tail, a fully re-computed forged chain, and a forged checkpoint
- every risk-flag rule, the VC-style credential and its standalone verifier
- browser-side verification matching the server, including a tampered payload and a forged checkpoint signature
- the external witness catching rewritten and truncated history
- browser and server byte-compatibility for signing and canonical JSON

## Limits and threat model

Read [docs/THREAT_MODEL.md](docs/THREAT_MODEL.md) before relying on Sakshi. In short:

**It proves** a record was not altered after signing, a missing record shows up, a record came from an enrolled phone and not the server admin, and anyone can re-check this without trusting the operator.

**It does not prove** that an inspector told the truth. A dishonest inspector can still sign something false. GPS can be spoofed, and a photo hash proves only that a file existed.

- **Stolen device key?** The key cannot leave the phone, but a stolen unlocked phone can sign until an admin revokes it. Revoked phones are rejected immediately.
- **Compromised server?** It cannot forge inspector signatures. Rewriting sealed history fails `verifier.py` and the external witness. It can still drop the unsealed tail until the next seal, so seal often.
- **Pilot-grade operations:** single-node SQLite and one shared admin token, with no user login, admin audit log or key rotation yet.

## Pilot: Indore

A 90-day, ward-level pilot covering storm drains, streetlights and road repair deadlines, with Hindi and English throughout: [docs/PILOT_INDORE.md](docs/PILOT_INDORE.md). Alignment with digital public infrastructure principles (open API, standalone verifier, public checkpoints, open standards): [docs/DPI.md](docs/DPI.md).

## Project layout

```
sakshi/
├── sakshi/
│   ├── core.py         # crypto and ledger primitives
│   ├── store.py        # ledger + defects (SQLite)
│   ├── app.py          # FastAPI API
│   ├── risk.py         # rule-based risk flags
│   ├── credential.py   # VC-style record export
│   ├── verifier.py     # independent auditor (standalone)
│   ├── demo.py         # in-process demo dataset
│   ├── devsim.py       # simulated phone
│   └── static/         # PWA inspector, public dashboard, verify page
├── tools/              # seed_demo, tamper_demo, bench, witness
├── tests/              # ledger, tamper, features, witness, JS-interop
├── docs/               # threat model, DPI alignment, Indore pilot
├── witness/            # public checkpoint log
├── Dockerfile · render.yaml
└── .github/workflows/  # ci.yml, witness.yml
```

## Team

Built by [Preet Taneja](https://github.com/preettaneja) and [atharvguitarist](https://github.com/atharvguitarist).

## License

[MIT](LICENSE)
