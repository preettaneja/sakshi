# Digital public infrastructure alignment

Sakshi is built as a small public utility that any city can run and anyone can audit.

| DPI principle | How Sakshi meets it | Honest limit |
|---|---|---|
| **Open API** | Every read is public and unauthenticated. OpenAPI docs at `/docs`. Full ledger at `/api/export`. | Writes need an enrolled phone or an admin token. |
| **Verify without trusting the operator** | `sakshi/verifier.py` imports no server code. The public page `verify.html` checks records in the visitor's browser. | Browser Ed25519 support varies. Unsupported browsers skip that one check. |
| **Open standards** | ECDSA P-256, Ed25519, SHA-256, Merkle trees, `did:jwk` identifiers and a W3C VC-shaped record at `/api/records/{id}/credential`. | The proof is over canonical JSON, so the credential is VC-style, not conformant. |
| **Public checkpoints** | Signed, chained checkpoints at `/api/checkpoints`, mirrored to `witness/` by a scheduled workflow. | Needs `SAKSHI_URL` set on a deployed server. |
| **Works where networks don't** | Offline-first PWA, tiny payloads, photo fingerprints instead of photos. | Enrolment needs a network once. |
| **Inclusive** | Hindi and English on the field app and the public verify page. | Hindi only on the main labels so far. |
| **Data minimisation** | No citizen contact data stored. Photos never leave the phone. | Inspector names appear in the export. |
| **No lock-in** | MIT licence, plain JSON, SQLite, one Docker image. | |

Not claimed: integration with national identity, consent or payment rails, or any official certification.
