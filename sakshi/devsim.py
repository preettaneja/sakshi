"""Simulated field device (same signing format as the browser PWA). Used by tests and the demo seeder."""
import base64, uuid
from datetime import datetime, timezone
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.asymmetric.utils import decode_dss_signature
from . import core


def _b64u(b): return base64.urlsafe_b64encode(b).rstrip(b"=").decode()


class DeviceSim:
    def __init__(self, name="sim-device"):
        self.key = ec.generate_private_key(ec.SECP256R1())
        n = self.key.public_key().public_numbers()
        self.jwk = {"kty": "EC", "crv": "P-256", "x": _b64u(n.x.to_bytes(32, "big")), "y": _b64u(n.y.to_bytes(32, "big"))}
        self.name, self.device_id = name, None

    def record(self, asset_id, kind, payload, ts=None, rid=None):
        rec = {"id": rid or uuid.uuid4().hex, "asset_id": asset_id, "kind": kind, "device_id": self.device_id,
               "client_ts": ts or datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), "payload": payload}
        msg = {"v": 1, "id": rec["id"], "asset_id": asset_id, "kind": kind, "device_id": self.device_id,
               "client_ts": rec["client_ts"], "payload": payload}
        r, s = decode_dss_signature(self.key.sign(core.canon(msg).encode(), ec.ECDSA(hashes.SHA256())))
        rec["sig"] = core.b64e(r.to_bytes(32, "big") + s.to_bytes(32, "big"))
        return rec

    def inspection(self, asset_id, score, note="", ts=None, lat_e6=None, lon_e6=None, rid=None):
        p = {"score": score, "note": note}
        if lat_e6 is not None: p.update(lat_e6=lat_e6, lon_e6=lon_e6)
        return self.record(asset_id, "inspection", p, ts, rid)

    def repair(self, asset_id, resolved=True, note="", ts=None, rid=None):
        return self.record(asset_id, "repair", {"resolved": resolved, "note": note}, ts, rid)
