import json, sqlite3
from sakshi import core, verifier
from conftest import ADMIN


def sync(c, *recs): return c.post("/api/sync", json={"records": list(recs)}).json()["results"]


def test_signed_record_accepted_and_idempotent(env):
    d = env.enrol()
    r = d.inspection("RD-0001", 4, "smooth surface", ts="2026-11-29T09:00:00Z")
    assert sync(env, r)[0]["status"] == "accepted"
    assert sync(env, r)[0]["status"] == "duplicate"          # retry after flaky network is harmless
    assert env.get("/api/stats").json()["records"] == 1


def test_same_id_different_content_conflicts(env):
    d = env.enrol()
    r = d.inspection("RD-0001", 4, rid="fixedid-0001", ts="2026-11-29T09:00:00Z")
    sync(env, r)
    r2 = d.inspection("RD-0001", 1, rid="fixedid-0001", ts="2026-11-29T09:00:00Z")
    assert sync(env, r2)[0]["code"] == 409


def test_bad_signature_rejected(env):
    d = env.enrol()
    r = d.inspection("RD-0001", 4, ts="2026-11-29T09:00:00Z")
    r["payload"]["score"] = 1                                  # tampered after signing
    assert sync(env, r)[0]["code"] == 403


def test_other_devices_signature_rejected(env):
    a, b = env.enrol(name="a"), env.enrol(name="b")
    r = a.inspection("RD-0001", 4, ts="2026-11-29T09:00:00Z"); r["device_id"] = b.device_id
    assert sync(env, r)[0]["status"] == "rejected"


def test_roles_enforced(env):
    insp, eng = env.enrol("inspector"), env.enrol("engineer")
    assert sync(env, insp.repair("RD-0001", ts="2026-11-29T09:00:00Z"))[0]["code"] == 403
    assert sync(env, eng.inspection("RD-0001", 3, ts="2026-11-29T09:00:00Z"))[0]["code"] == 403


def test_revoked_device_rejected(env):
    d = env.enrol()
    env.post(f"/api/devices/{d.device_id}/revoke", headers=ADMIN)
    assert sync(env, d.inspection("RD-0001", 3, ts="2026-11-29T09:00:00Z"))[0]["code"] == 403


def test_enrol_code_is_single_use(env):
    code = env.post("/api/enrol-codes", headers=ADMIN, json={"role": "inspector"}).json()["code"]
    from sakshi.devsim import DeviceSim
    d = DeviceSim()
    assert env.post("/api/devices/enrol", json={"code": code, "name": "x", "public_key": d.jwk}).status_code == 201
    assert env.post("/api/devices/enrol", json={"code": code, "name": "y", "public_key": d.jwk}).status_code == 403


def test_admin_endpoints_need_token(env):
    assert env.post("/api/enrol-codes", json={"role": "inspector"}).status_code == 401
    assert env.post("/api/checkpoints/seal", headers={"X-Admin-Token": "wrong"}).status_code == 401


def test_validation(env, clock):
    d = env.enrol()
    assert sync(env, d.inspection("RD-0001", 9, ts="2026-11-29T09:00:00Z"))[0]["code"] == 422
    assert sync(env, d.inspection("NOPE", 3, ts="2026-11-29T09:00:00Z"))[0]["code"] == 404
    assert sync(env, d.inspection("RD-0001", 3, ts=clock.iso(hours=2)))[0]["code"] == 422     # future timestamp
    assert sync(env, d.record("RD-0001", "inspection", {"score": 3, "extra": 1}, ts="2026-11-29T09:00:00Z"))[0]["code"] == 422
    import pytest
    with pytest.raises(ValueError):                                                          # floats can't even be signed
        d.record("RD-0001", "inspection", {"score": 3, "lat_e6": 1.5}, ts="2026-11-29T09:00:00Z")


def test_geo_presence_is_recorded(env):
    d = env.enrol()
    near = d.inspection("RD-0001", 4, lat_e6=22719700, lon_e6=75857700, ts="2026-11-29T09:00:00Z")
    far = d.inspection("RD-0001", 4, lat_e6=22800000, lon_e6=75900000, ts="2026-11-29T09:01:00Z")
    sync(env, near, far)
    h = env.get("/api/assets/RD-0001").json()["history"]
    assert h[0]["geo_distance_m"] < 50 and h[1]["geo_distance_m"] > 5000


def test_defect_sla_lifecycle(env, clock):
    insp, eng = env.enrol("inspector"), env.enrol("engineer")
    sync(env, insp.inspection("RD-0001", 2, "deep pothole", ts="2026-11-29T09:00:00Z"))
    d = env.get("/api/defects").json()
    assert len(d) == 1 and d[0]["severity"] == "major" and not d[0]["overdue"]
    sync(env, insp.inspection("RD-0001", 1, "road collapsed", ts="2026-11-29T09:30:00Z"))   # escalates
    d = env.get("/api/defects").json()
    assert len(d) == 1 and d[0]["severity"] == "critical" and d[0]["due_at"] == "2026-12-01T09:30:00Z"
    clock.advance(hours=49)
    assert env.get("/api/defects").json()[0]["overdue"] is True
    assert env.get("/api/stats").json()["overdue_defects"] == 1
    sync(env, eng.repair("RD-0001", True, "resurfaced", ts=clock.iso()))
    assert env.get("/api/defects").json() == []
    assert env.get("/api/stats").json()["closed_defects"] == 1


def test_citizen_report_and_rate_limit(env):
    for i in range(3):
        assert env.post("/api/report", json={"asset_id": "WP-0007", "note": f"no water {i}"}).status_code == 201
    assert env.post("/api/report", json={"asset_id": "WP-0007", "note": "again"}).status_code == 429
    h = env.get("/api/assets/WP-0007").json()["history"]
    assert h[0]["kind"] == "citizen_report" and h[0]["sig"] is None


def test_citizen_cannot_forge_field_records(env):
    assert env.post("/api/report", json={"asset_id": "WP-0007", "note": "x", "id": "abcdefgh1"}).status_code == 201
    d = env.enrol()
    r = d.inspection("RD-0001", 3, ts="2026-11-29T09:00:00Z")
    r["kind"] = "citizen_report"; r["payload"] = {"note": "hi"}
    assert sync(env, r)[0]["status"] == "rejected"


def test_qr_label(env):
    r = env.get("/api/qr/RD-0001.svg")
    assert r.status_code == 200 and r.text.startswith("<svg") and env.get("/api/qr/NOPE.svg").status_code == 404


def _populate(env, n=7):
    d = env.enrol()
    for i in range(n):
        sync(env, d.inspection("RD-0001" if i % 2 else "WP-0007", 3 + i % 3, f"check {i}", ts=f"2026-11-29T09:{i:02d}:00Z"))
    return d


def test_seal_and_audit_clean(env):
    _populate(env)
    cp = env.post("/api/checkpoints/seal", headers=ADMIN).json()
    assert cp["count"] == 7 and cp["n"] == 1
    assert env.post("/api/checkpoints/seal", headers=ADMIN).status_code == 409   # nothing new
    _populate(env, 3)
    env.post("/api/checkpoints/seal", headers=ADMIN)
    rep = env.get("/api/audit").json()
    assert rep["ok"] and rep["records"] == 10 and rep["checkpoints"] == 2


def test_merkle_inclusion_proof(env):
    _populate(env)
    env.post("/api/checkpoints/seal", headers=ADMIN)
    rid = env.get("/api/assets/RD-0001").json()["history"][1]["id"]
    p = env.get(f"/api/proof/{rid}").json()
    assert p["sealed"] and core.verify_proof(p["record"]["hash"], p["proof"], p["checkpoint"]["merkle_root"])
    assert verifier.check_proof(p["record"]["hash"], p["proof"], p["checkpoint"]["merkle_root"])
    assert not core.verify_proof(core.sha256_hex("x"), p["proof"], p["checkpoint"]["merkle_root"])


def test_merkle_every_leaf_every_size():
    for n in range(1, 18):
        leaves = [core.sha256_hex(str(i)) for i in range(n)]
        root = core.merkle_root(leaves)
        for i in range(n):
            assert core.verify_proof(leaves[i], core.merkle_proof(leaves, i), root), (n, i)


def test_unsealed_record_has_no_proof_yet(env):
    d = _populate(env, 1)
    rid = env.get("/api/assets/WP-0007").json()["history"][0]["id"]
    assert env.get(f"/api/proof/{rid}").json()["sealed"] is False


# ---------------------------------------------------------------- tamper detection
def _db(env): return sqlite3.connect(env.store.db.execute("PRAGMA database_list").fetchone()[2])


def _tamper(env, sql, *args):
    con = _db(env); con.execute(sql, args); con.commit(); con.close()


def _setup(env):
    _populate(env)
    env.post("/api/checkpoints/seal", headers=ADMIN)
    _populate(env, 2)
    assert env.get("/api/audit").json()["ok"]


def test_detects_edited_score(env):
    _setup(env)
    _tamper(env, "UPDATE records SET payload=? WHERE seq=3", json.dumps({"score": 5, "note": "all fine"}, sort_keys=True, separators=(",", ":")))
    rep = env.get("/api/audit").json()
    assert not rep["ok"] and any("seq 3" in p for p in rep["problems"])


def test_detects_deleted_record(env):
    _setup(env)
    _tamper(env, "DELETE FROM records WHERE seq=2")
    rep = env.get("/api/audit").json()
    assert not rep["ok"] and any("missing or reordered" in p or "missing" in p for p in rep["problems"])


def test_detects_deleted_tail_of_sealed_range(env):
    _setup(env)
    _tamper(env, "DELETE FROM records WHERE seq=7")
    rep = env.get("/api/audit").json()
    assert not rep["ok"] and any("checkpoint 1" in p for p in rep["problems"])


def test_detects_rewritten_chain_without_server_key(env):
    """Attacker edits a record AND recomputes every later hash: the signed checkpoint still exposes it."""
    _setup(env)
    exp = env.get("/api/export").json()
    recs = exp["records"]
    recs[2]["payload"] = {"score": 5, "note": "fine"}
    prev = recs[1]["hash"]
    for r in recs[2:]:
        r["prev_hash"] = prev
        msg = {"v": 1, "id": r["id"], "asset_id": r["asset_id"], "kind": r["kind"], "device_id": r["device_id"], "client_ts": r["client_ts"], "payload": r["payload"]}
        r["hash"] = core.sha256_hex(prev + "|" + core.canon({"seq": r["seq"], "server_ts": r["server_ts"], "geo_distance_m": r["geo_distance_m"], "msg": msg, "sig": r["sig"]}))
        prev = r["hash"]
    rep = verifier.audit(exp)
    assert not rep["ok"]
    assert any("signature invalid" in p for p in rep["problems"])          # device never signed the new content
    assert any("checkpoint 1" in p for p in rep["problems"])               # sealed root no longer matches


def test_detects_forged_checkpoint(env):
    _setup(env)
    exp = env.get("/api/export").json()
    exp["checkpoints"][0]["merkle_root"] = core.sha256_hex("forged")
    rep = verifier.audit(exp)
    assert not rep["ok"] and any("checkpoint 1" in p for p in rep["problems"])


def test_cli_verifier(env, tmp_path):
    _setup(env)
    f = tmp_path / "e.json"; f.write_text(json.dumps(env.get("/api/export").json()))
    assert verifier.main([str(f)]) == 0
    exp = json.loads(f.read_text()); exp["records"][0]["payload"]["note"] = "edited"; f.write_text(json.dumps(exp))
    assert verifier.main([str(f)]) == 1
