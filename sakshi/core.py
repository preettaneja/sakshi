"""Shared primitives: canonical JSON, hashing, Merkle trees, signatures, geo."""
import base64, hashlib, json, math
from cryptography.hazmat.primitives.asymmetric import ec, ed25519
from cryptography.hazmat.primitives.asymmetric.utils import encode_dss_signature
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.exceptions import InvalidSignature

GENESIS = "0" * 64


def canon(obj) -> str:
    """Canonical JSON: sorted keys, no spaces, UTF-8. Floats are forbidden so
    that every client language produces byte-identical output."""
    _no_floats(obj)
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def _no_floats(o):
    if isinstance(o, float):
        raise ValueError("floats are not allowed in signed data; use integers")
    if isinstance(o, dict):
        for v in o.values():
            _no_floats(v)
    elif isinstance(o, (list, tuple)):
        for v in o:
            _no_floats(v)


def sha256_hex(data) -> str:
    if isinstance(data, str):
        data = data.encode("utf-8")
    return hashlib.sha256(data).hexdigest()


def b64d(s: str) -> bytes:
    s = s.replace("-", "+").replace("_", "/")
    return base64.b64decode(s + "=" * (-len(s) % 4))


def b64e(b: bytes) -> str:
    return base64.b64encode(b).decode()


def b64u(b: bytes) -> str:
    """URL-safe base64 without padding (used by did:jwk and multibase 'u' values)."""
    return base64.urlsafe_b64encode(b).rstrip(b"=").decode()


def did_jwk(jwk: dict) -> str:
    """did:jwk identifier for a device's public key (see the did:jwk method)."""
    pub = {k: jwk[k] for k in ("crv", "kty", "x", "y")}
    return "did:jwk:" + b64u(json.dumps(pub, separators=(",", ":"), sort_keys=True).encode())


# ---------------------------------------------------------------- Merkle tree
def _leaf(h_hex): return hashlib.sha256(b"\x00" + bytes.fromhex(h_hex)).digest()
def _node(a, b): return hashlib.sha256(b"\x01" + a + b).digest()


def merkle_root(leaves_hex):
    if not leaves_hex:
        raise ValueError("empty tree")
    level = [_leaf(h) for h in leaves_hex]
    while len(level) > 1:
        nxt = [_node(level[i], level[i + 1]) for i in range(0, len(level) - 1, 2)]
        if len(level) % 2:
            nxt.append(level[-1])          # unpaired node is carried up
        level = nxt
    return level[0].hex()


def merkle_proof(leaves_hex, index):
    level = [_leaf(h) for h in leaves_hex]
    proof = []
    while len(level) > 1:
        if index % 2 == 0:
            if index + 1 < len(level):
                proof.append({"side": "R", "hash": level[index + 1].hex()})
        else:
            proof.append({"side": "L", "hash": level[index - 1].hex()})
        nxt = [_node(level[i], level[i + 1]) for i in range(0, len(level) - 1, 2)]
        if len(level) % 2:
            nxt.append(level[-1])
        level, index = nxt, index // 2
    return proof


def verify_proof(leaf_hex, proof, root_hex):
    cur = _leaf(leaf_hex)
    for step in proof:
        sib = bytes.fromhex(step["hash"])
        cur = _node(sib, cur) if step["side"] == "L" else _node(cur, sib)
    return cur.hex() == root_hex


# ----------------------------------------------------------------- signatures
def verify_device_sig(jwk: dict, message: str, sig_b64: str) -> bool:
    """ECDSA P-256 / SHA-256, signature in WebCrypto raw r||s form."""
    try:
        pub = ec.EllipticCurvePublicNumbers(
            int.from_bytes(b64d(jwk["x"]), "big"),
            int.from_bytes(b64d(jwk["y"]), "big"), ec.SECP256R1()).public_key()
        raw = b64d(sig_b64)
        if len(raw) != 64:
            return False
        der = encode_dss_signature(int.from_bytes(raw[:32], "big"), int.from_bytes(raw[32:], "big"))
        pub.verify(der, message.encode("utf-8"), ec.ECDSA(hashes.SHA256()))
        return True
    except (InvalidSignature, ValueError, KeyError, TypeError):
        return False


def valid_p256_jwk(jwk) -> bool:
    try:
        if jwk.get("kty") != "EC" or jwk.get("crv") != "P-256":
            return False
        ec.EllipticCurvePublicNumbers(int.from_bytes(b64d(jwk["x"]), "big"),
                                      int.from_bytes(b64d(jwk["y"]), "big"), ec.SECP256R1()).public_key()
        return True
    except Exception:
        return False


def load_or_create_server_key(path):
    import os
    if os.path.exists(path):
        with open(path, "rb") as f:
            return serialization.load_pem_private_key(f.read(), password=None)
    key = ed25519.Ed25519PrivateKey.generate()
    pem = key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                            serialization.NoEncryption())
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "wb") as f:
        f.write(pem)
    return key


def ed_pub_b64(key) -> str:
    return b64e(key.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw))


# ------------------------------------------------------------------------ geo
def haversine_m(lat1_e6, lon1_e6, lat2_e6, lon2_e6) -> int:
    la1, lo1, la2, lo2 = (math.radians(v / 1e6) for v in (lat1_e6, lon1_e6, lat2_e6, lon2_e6))
    a = math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2
    return int(round(2 * 6371000 * math.asin(math.sqrt(min(1.0, max(0.0, a))))))
