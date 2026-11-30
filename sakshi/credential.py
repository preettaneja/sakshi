"""Verifiable-credential-style export of a signed record.

The envelope follows the W3C VC data model shape (issuer, validFrom, credentialSubject, proof) and
identifies the signing phone with a did:jwk. Honest limit: the signature is over Sakshi's canonical JSON,
not over RDF-canonicalised JSON-LD, so this is "VC-style" and not a conformant Data Integrity proof.
`sakshi/verifier.py --credential file.json` checks it with nothing but Python and `cryptography`.
"""
from . import core

PROOF_TYPE = "SakshiEcdsaP256CanonicalJsonSignature2026"
NOTE = ("VC-style envelope. The proof is an ECDSA P-256 signature over Sakshi canonical JSON (sorted keys, "
        "integers only), not a JSON-LD Data Integrity proof.")
TYPES = {"inspection": "SakshiInspectionRecord", "repair": "SakshiRepairRecord"}


def build(p, base_url):
    """p is the dict returned by Store.proof(); returns the credential dict."""
    r, dev = p["record"], p["device"]
    did = core.did_jwk(dev["jwk"])
    msg = {"v": 1, "id": r["id"], "asset_id": r["asset_id"], "kind": r["kind"], "device_id": r["device_id"],
           "client_ts": r["client_ts"], "payload": r["payload"]}
    cred = {
        "@context": ["https://www.w3.org/ns/credentials/v2", {"@vocab": "https://github.com/preettaneja/sakshi#"}],
        "type": ["VerifiableCredential", TYPES[r["kind"]]],
        "id": f"{base_url}/api/records/{r['id']}/credential",
        "issuer": did,
        "validFrom": r["client_ts"],
        "credentialSubject": {"id": f"urn:sakshi:asset:{r['asset_id']}", "kind": r["kind"], "payload": r["payload"]},
        "proof": {"type": PROOF_TYPE, "created": r["client_ts"], "verificationMethod": did + "#0",
                  "proofPurpose": "assertionMethod", "signedMessage": core.canon(msg),
                  "proofValue": "u" + core.b64u(core.b64d(r["sig"]))},
        "sakshiLedger": {"recordId": r["id"], "deviceId": r["device_id"], "seq": r["seq"], "server_ts": r["server_ts"],
                         "geo_distance_m": r["geo_distance_m"], "prev_hash": r["prev_hash"], "hash": r["hash"],
                         "deviceRevoked": dev["revoked"], "sealed": p["sealed"], "checkpoint": p["checkpoint"],
                         "inclusionProof": p["proof"], "serverPublicKey": p.get("server_public_key")},
        "sakshiNote": NOTE,
    }
    return cred
