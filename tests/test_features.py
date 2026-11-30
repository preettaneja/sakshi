"""Risk flags, VC-style credential, public verify logic, demo seed, hardening."""
import json, os, shutil, subprocess
import pytest
from conftest import ADMIN
from sakshi import core, risk, verifier
from sakshi.app import create_app
from sakshi.demo import seed
from sakshi.devsim import DeviceSim
from fastapi.testclient import TestClient

STATIC = os.path.join(os.path.dirname(__file__), "..", "sakshi", "static")


def sync(c, *recs): return c.post("/api/sync", json={"records": list(recs)}).json()["results"]


def rules(env): return {(f["seq"], f["rule"]) for f in env.get("/api/risk-flags").json()["flags"]}


# ------------------------------------------------------------------ risk flags
def test_far_from_asset_flag(env):
    d = env.enrol()
    sync(env, d.inspection("RD-0001", 4, lat_e6=22719700, lon_e6=75857700, ts="2026-11-29T09:00:00Z"),
         d.inspection("RD-0001", 4, lat_e6=22800000, lon_e6=75900000, ts="2026-11-29T09:30:00Z"))
    f = env.get("/api/risk-flags").json()["flags"]
    assert [(x["seq"], x["rule"], x["severity"]) for x in f] == [(2, "far_from_asset", "high")]


def test_implausible_travel_and_rapid_signing(env):
    d = env.enrol()
    sync(env, d.inspection("RD-0001", 4, lat_e6=22719600, lon_e6=75857700, ts="2026-11-29T09:00:00Z"),
         d.inspection("WP-0007", 4, lat_e6=22724000, lon_e6=75860000, ts="2026-11-29T09:00:05Z"))
    assert rules(env) >= {(2, "implausible_travel"), (2, "rapid_signing")}


def test_reused_photo_flag(env):
    d, ph = env.enrol(), "cd" * 32
    sync(env, d.record("RD-0001", "inspection", {"score": 4, "photo_sha256": ph}, ts="2026-11-29T09:00:00Z"),
         d.record("WP-0007", "inspection", {"score": 4, "photo_sha256": ph}, ts="2026-11-29T09:30:00Z"))
    assert (2, "reused_photo") in rules(env) and (1, "reused_photo") not in rules(env)


def test_burst_flag(env):
    d = env.enrol()
    sync(env, *[d.inspection("RD-0001", 4, ts=f"2026-11-29T09:{i:02d}:{(i * 7) % 40 + 10:02d}Z") for i in range(9)])
    assert any(r == "burst" for _, r in rules(env))


def test_backdated_and_no_location_are_low(env):
    d = env.enrol()
    sync(env, d.inspection("RD-0001", 4, ts="2026-11-20T09:00:00Z"))
    got = {f["rule"]: f["severity"] for f in env.get("/api/risk-flags").json()["flags"]}
    assert got == {"no_location": "low", "backdated": "low"}


def test_clean_records_raise_nothing_and_output_is_labelled(env):
    d = env.enrol()
    sync(env, d.inspection("RD-0001", 4, lat_e6=22719700, lon_e6=75857700, ts="2026-11-29T09:00:00Z"))
    out = env.get("/api/risk-flags").json()
    assert out["flags"] == [] and "not machine learning" in out["label"] and set(out["rules"]) == set(risk.RULES)


# ----------------------------------------------------------------- credentials
def _sealed_credential(env):
    d = env.enrol()
    r = d.inspection("RD-0001", 3, "fair", lat_e6=22719700, lon_e6=75857700, ts="2026-11-29T09:00:00Z")
    sync(env, r); env.post("/api/checkpoints/seal", headers=ADMIN)
    return r, env.get(f"/api/records/{r['id']}/credential").json()


def test_credential_shape_and_standalone_verification(env, tmp_path):
    r, cred = _sealed_credential(env)
    assert cred["type"] == ["VerifiableCredential", "SakshiInspectionRecord"] and cred["issuer"].startswith("did:jwk:")
    assert cred["proof"]["verificationMethod"] == cred["issuer"] + "#0" and cred["credentialSubject"]["id"] == "urn:sakshi:asset:RD-0001"
    assert verifier.verify_credential(cred) == []
    f = tmp_path / "c.json"; f.write_text(json.dumps(cred))
    assert verifier.main(["--credential", str(f)]) == 0


def test_credential_detects_tampering(env):
    _, cred = _sealed_credential(env)
    bad = json.loads(json.dumps(cred)); bad["credentialSubject"]["payload"]["score"] = 5
    assert verifier.verify_credential(bad)
    bad = json.loads(json.dumps(cred)); bad["sakshiLedger"]["checkpoint"]["merkle_root"] = "11" * 32
    assert verifier.verify_credential(bad)


def test_unsigned_record_has_no_credential(env):
    rid = env.post("/api/report", json={"asset_id": "WP-0007", "note": "leak"}).json()["id"]
    assert env.get(f"/api/records/{rid}/credential").status_code == 404
    assert env.get("/api/records/nope/credential").status_code == 404


# ------------------------------------------------------- browser-side verifying
@pytest.mark.skipif(not shutil.which("node"), reason="node not installed")
def test_browser_verify_record_matches_server(env, tmp_path):
    d = env.enrol()
    a, b = d.inspection("RD-0001", 3, ts="2026-11-29T09:00:00Z"), d.inspection("WP-0007", 4, ts="2026-11-29T09:05:00Z")
    sync(env, a); env.post("/api/checkpoints/seal", headers=ADMIN); sync(env, b)
    sealed, pending = env.get(f"/api/proof/{a['id']}").json(), env.get(f"/api/proof/{b['id']}").json()
    tampered = json.loads(json.dumps(sealed)); tampered["record"]["payload"]["score"] = 5
    forged_sig = json.loads(json.dumps(sealed)); forged_sig["checkpoint"]["signature"] = core.b64e(b"\x00" * 64)
    (tmp_path / "in.json").write_text(json.dumps([sealed, pending, tampered, forged_sig]))
    script = f"const C=require('./sakshi-core.js');const ps=JSON.parse(require('fs').readFileSync({json.dumps(str(tmp_path / 'in.json'))}));" \
             "(async()=>{const o=[];for(const p of ps)o.push((await C.verifyRecord(p)).status);console.log(JSON.stringify(o))})()"
    out = subprocess.run(["node", "-e", script], capture_output=True, text=True, cwd=STATIC, timeout=60)
    assert out.returncode == 0, out.stderr
    assert json.loads(out.stdout) == ["verified", "pending", "failed", "failed"]


# ----------------------------------------------------------------- demo & infra
def test_demo_seed_is_clean_and_shows_flags(tmp_path):
    app = create_app(str(tmp_path), "t", seed_demo=True)
    c = TestClient(app)
    st = c.get("/api/stats").json()
    assert st["assets"] == 8 and st["records"] > 25 and st["checkpoints"] == 2
    assert c.get("/api/audit").json()["ok"]
    got = {f["rule"] for f in c.get("/api/risk-flags").json()["flags"]}
    assert got == {"far_from_asset", "reused_photo", "implausible_travel"}
    assert seed(app.state.store) is False                          # never seeds twice
    assert create_app(str(tmp_path), "t", seed_demo=True).state.store.stats()["records"] == st["records"]


def test_demo_enrol_endpoint_is_off_by_default(env, tmp_path):
    assert env.post("/api/demo/enrol-code", json={}).status_code == 404
    assert env.get("/api/health").json()["demo"] is False
    c = TestClient(create_app(str(tmp_path), "t", demo_open_enrol=True))
    code = c.post("/api/demo/enrol-code", json={"role": "inspector"}).json()["code"]
    assert c.post("/api/devices/enrol", json={"code": code, "name": "x", "public_key": DeviceSim().jwk}).status_code == 201
    assert c.get("/api/health").json()["demo"] is True


def test_qr_points_to_public_verify_page(env):
    from sakshi.app import qr_target
    assert qr_target("https://x.example/", "RD-0001") == "https://x.example/verify.html#/a/RD-0001"
    assert env.get("/verify.html").status_code == 200 and env.get("/verify.js").status_code == 200
    assert env.get("/api/qr/RD-0001.svg").status_code == 200


def test_security_headers(env):
    h = env.get("/").headers
    assert h["x-content-type-options"] == "nosniff" and "frame-ancestors 'none'" in h["content-security-policy"] and h["x-frame-options"] == "DENY"


def test_hardening_validation(env):
    d = env.enrol()
    assert sync(env, d.inspection("RD-0001", 3, lat_e6=99_000_000, lon_e6=0, ts="2026-11-29T09:00:00Z"))[0]["code"] == 422
    assert sync(env, d.inspection("RD-0001", 3, lat_e6=1, ts="2026-11-29T09:00:00Z"))[0]["code"] == 422
    r = d.inspection("RD-0001", 3, ts="2026-11-29T09:00:00Z"); r["sig"] = 12345
    assert sync(env, r)[0]["code"] == 422
    r = d.inspection("RD-0001", 3, ts="2026-11-29T09:00:00Z"); r["asset_id"] = ["x"]
    assert sync(env, r)[0]["code"] == 422
    r = d.inspection("RD-0001", 3, ts="2026-11-29T09:00:00Z"); r["device_id"] = 5
    assert sync(env, r)[0]["code"] == 422
    for bad in ({"id": "rd-1", "type": "road", "name": "x"}, {"id": "A/B", "type": "road", "name": "x"},
                {"id": "OK-1", "type": "road", "name": "x", "lat_e6": 1}, {"id": "OK-2", "type": "road", "name": "x", "lat_e6": 91_000_000, "lon_e6": 0}):
        assert env.post("/api/assets", headers=ADMIN, json=bad).status_code == 422
    assert env.post("/api/assets", headers=ADMIN, json={"id": "OK-3", "type": "road", "name": "x"}).status_code == 201


def test_citizen_contact_is_never_published(env):
    rid = env.post("/api/report", json={"asset_id": "WP-0007", "note": "leak", "contact": "9999999999"}).json()["id"]
    assert "contact" not in env.get(f"/api/records/{rid}/credential").text and "9999999999" not in env.get("/api/export").text


def test_admin_brute_force_is_throttled(env):
    codes = [env.post("/api/enrol-codes", headers={"X-Admin-Token": "bad"}, json={}).status_code for _ in range(22)]
    assert codes[0] == 401 and codes[-1] == 429
    assert env.post("/api/enrol-codes", headers=ADMIN, json={}).status_code == 429     # locked out per IP for the window


def test_audit_cache_serves_repeat_calls(tmp_path):
    c = TestClient(create_app(str(tmp_path), "t", audit_cache_s=60))
    assert c.get("/api/audit").json() == c.get("/api/audit").json() and c.get("/api/audit").json()["ok"]
