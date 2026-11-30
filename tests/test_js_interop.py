"""Browser signing code (run under Node's WebCrypto) must be accepted by the Python server."""
import json, shutil, subprocess, os, pytest
from conftest import ADMIN
from sakshi import core

STATIC = os.path.join(os.path.dirname(__file__), "..", "sakshi", "static")
pytestmark = pytest.mark.skipif(not shutil.which("node"), reason="node not installed")


def node(script):
    out = subprocess.run(["node", "-e", script], capture_output=True, text=True, cwd=STATIC, timeout=60)
    assert out.returncode == 0, out.stderr
    return out.stdout.strip()


def test_canon_matches_python():
    samples = [{"b": 1, "a": [1, 2, {"z": None, "y": True}], "n": "नमस्ते \"q\" \\ \n é"}, {"x": -5, "s": ""}]
    for s in samples:
        js = node(f"const C=require('./sakshi-core.js');process.stdout.write(C.canon({json.dumps(s, ensure_ascii=False)}))")
        assert js == core.canon(s)


def test_js_rejects_floats():
    node("const C=require('./sakshi-core.js');try{C.canon({a:1.5});process.exit(1)}catch(e){}")


def test_browser_signed_record_accepted_by_server(env):
    """Node (WebCrypto) plays the phone: it makes a key, we enrol it, it signs, the server accepts."""
    code = env.post("/api/enrol-codes", headers=ADMIN, json={"role": "inspector"}).json()["code"]
    script = """
    const C=require('./sakshi-core.js');
    (async()=>{
      const k=await C.newDeviceKey();
      const rl=require('readline').createInterface({input:process.stdin});
      console.log(JSON.stringify({jwk:k.publicJwk}));
      rl.on('line',async l=>{
        const rec=await C.makeRecord(k.privateKey,l.trim(),'RD-0001','inspection',{score:2,note:'crack \\u2014 नमस्ते',lat_e6:22719650,lon_e6:75857700},'2026-11-29T09:00:00Z');
        console.log(JSON.stringify(rec)); process.exit(0);
      });
    })()"""
    p = subprocess.Popen(["node", "-e", script], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, cwd=STATIC)
    jwk = json.loads(p.stdout.readline())["jwk"]
    dev = env.post("/api/devices/enrol", json={"code": code, "name": "js-phone", "public_key": jwk}).json()["device_id"]
    p.stdin.write(dev + "\n"); p.stdin.flush()
    rec = json.loads(p.stdout.readline()); p.wait(timeout=30)
    res = env.post("/api/sync", json={"records": [rec]}).json()["results"][0]
    assert res["status"] == "accepted", res
    assert env.get("/api/defects").json()[0]["severity"] == "major"
    rec["payload"]["score"] = 5                                   # tamper -> must be refused
    rec["id"] = "tampered-0001"
    assert env.post("/api/sync", json={"records": [rec]}).json()["results"][0]["code"] == 403


def test_js_merkle_proof_matches_server(env):
    from sakshi.devsim import DeviceSim
    code = env.post("/api/enrol-codes", headers=ADMIN, json={"role": "inspector"}).json()["code"]
    d = DeviceSim(); d.device_id = env.post("/api/devices/enrol", json={"code": code, "name": "x", "public_key": d.jwk}).json()["device_id"]
    env.post("/api/sync", json={"records": [d.inspection("RD-0001", 4, f"n{i}", ts=f"2026-11-29T09:0{i}:00Z") for i in range(5)]})
    env.post("/api/checkpoints/seal", headers=ADMIN)
    rid = env.get("/api/assets/RD-0001").json()["history"][3]["id"]
    p = env.get(f"/api/proof/{rid}").json()
    ok = node(f"const C=require('./sakshi-core.js');C.verifyProof({json.dumps(p['record']['hash'])},{json.dumps(p['proof'])},{json.dumps(p['checkpoint']['merkle_root'])}).then(v=>process.stdout.write(String(v)))")
    bad = node(f"const C=require('./sakshi-core.js');C.verifyProof('{'ab'*32}',{json.dumps(p['proof'])},{json.dumps(p['checkpoint']['merkle_root'])}).then(v=>process.stdout.write(String(v)))")
    assert ok == "true" and bad == "false"
