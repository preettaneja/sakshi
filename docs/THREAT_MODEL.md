# Limits and threat model

Sakshi makes records **hard to fake and easy to check**. It does not make inspectors honest. This page says exactly
what is and is not proven, so a reviewer can judge it on candour.

## What Sakshi proves

| Claim | Why it holds |
|---|---|
| A record was **not altered after it was signed** | Each record carries the phone's ECDSA P-256 signature and is chained by hash to the previous one. Editing any field breaks the signature and every later link. |
| A **missing record shows up** | Records are numbered and chained. Deleting one breaks the chain. Once sealed, a signed checkpoint also fixes how many records it covers. |
| A record **came from an enrolled phone** and not from the server admin | The private key is non-extractable on the phone. The server only stores the public key, so it cannot sign for an inspector. |
| A record **existed by a given checkpoint** | A Merkle inclusion proof (about 1 KB) ties it to a checkpoint signed by the server and published in `witness/`. |
| Anyone can **re-check all of this without trusting the server** | `sakshi/verifier.py` imports no server code. The public page `verify.html` re-runs the checks in the visitor's browser. |

## What Sakshi does not prove

- **A dishonest inspector can still sign something false.** The ledger proves who signed what, not that it is true.
  Mitigations that make lying costly: GPS presence distance stored in the chain, photo fingerprints, rule-based risk
  flags (far from asset, impossible travel, reused photo, bursts), public repair deadlines and citizen reports.
- **GPS can be spoofed and a photo hash proves only that a file existed.** Neither proves what a photo shows.
  An AI-generated image still cannot be signed by an un-enrolled device, but an enrolled inspector could attach one.
- **Omission before sealing.** A malicious operator can refuse to accept or seal records. Alteration is detectable, silent omission of a record the server never accepted is not.

## "What if a device key is stolen?"

The key cannot be copied off the phone, but a stolen unlocked phone can sign until it is revoked. An admin revokes
the device (`POST /api/devices/{id}/revoke`). The server rejects every new record from it from that moment.
Earlier records stay valid and the verify page shows a warning that the phone was revoked afterwards.

## "What if the server is compromised?"

- It **cannot forge an inspector's record**: it has no device private keys.
- It **can** delete or rewrite the **unsealed tail**, and withhold records. Seal often (`SAKSHI_AUTOSEAL_MINUTES`).
- If it rewrites **sealed** history, `verifier.py` fails: the Merkle roots and the signed, chained checkpoints no longer
  match the records. If the attacker also holds the server signing key and re-signs a rewritten chain, the copy of each
  checkpoint hash kept by the external witness (`witness/`, tweets, notices) no longer matches, and the witness job fails.
- Residual risk: the device registry is an admin act. A compromised admin could enrol a rogue phone. There is no audit
  log of admin actions yet, and enrolment is visible in `/api/export`.

## Other known gaps

| Area | Status |
|---|---|
| Admin access | One shared token, throttled per IP. No per-user login or key rotation yet. |
| Privacy | Citizen contact details are never stored on the public ledger. Inspector display names are public in `/api/export`. Use pseudonyms if that is a concern. |
| Availability | Single-node SQLite. Fine for a pilot, not a hardened government deployment. |
| Risk flags | Heuristics with false positives. They tell a supervisor where to look and never label a record false. |
| VC export | VC-style envelope with a did:jwk issuer. The signature is over canonical JSON, not a JSON-LD Data Integrity proof, so it is not a conformant VC. |
