import json, os, sys
from conftest import ADMIN
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "tools"))
import witness
from cryptography.hazmat.primitives.asymmetric import ed25519
from sakshi import core


def _cps(env, n=2):
    d = env.enrol()
    for i in range(n):
        env.post("/api/sync", json={"records": [d.inspection("RD-0001", 3, ts=f"2026-11-29T09:{i:02d}:00Z")]})
        env.post("/api/checkpoints/seal", headers=ADMIN)
    j = env.get("/api/checkpoints").json()
    return j["checkpoints"], j["server_public_key"]


def test_first_run_witnesses_everything_then_only_new(env):
    cps, key = _cps(env)
    new, problems = witness.merge([], cps, key)
    assert len(new) == 2 and not problems
    again, problems = witness.merge(new, cps, key)
    assert again == [] and not problems


def test_rewritten_checkpoint_raises_alert(env):
    cps, key = _cps(env)
    witnessed, _ = witness.merge([], cps, key)
    forged = [dict(c) for c in cps]; forged[0]["merkle_root"] = "00" * 32
    _, problems = witness.merge(witnessed, forged, key)
    assert problems


def test_cut_history_and_wrong_key_raise_alert(env):
    cps, key = _cps(env)
    witnessed, _ = witness.merge([], cps, key)
    _, problems = witness.merge(witnessed, cps[:1], key)
    assert any("cut" in p for p in problems)
    other = core.ed_pub_b64(ed25519.Ed25519PrivateKey.generate())
    _, problems = witness.merge(witnessed, cps, other)
    assert problems


def test_cli_writes_and_detects(env, tmp_path, monkeypatch):
    cps, key = _cps(env)
    class R:
        def __init__(s, d): s.d = json.dumps(d).encode()
        def read(s): return s.d
        def __enter__(s): return s
        def __exit__(s, *a): pass
    monkeypatch.setattr(witness.urllib.request, "urlopen", lambda url, timeout=0: R({"server_public_key": key, "checkpoints": cps}))
    assert witness.main(["http://x", str(tmp_path)]) == 0
    assert len((tmp_path / "checkpoints.jsonl").read_text().splitlines()) == 2
    forged = [dict(c) for c in cps]; forged[1]["hash"] = "ff" * 32
    monkeypatch.setattr(witness.urllib.request, "urlopen", lambda url, timeout=0: R({"server_public_key": key, "checkpoints": forged}))
    assert witness.main(["http://x", str(tmp_path)]) == 2
