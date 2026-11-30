#!/usr/bin/env python3
"""Measure ledger throughput and verification cost on this machine (in-process, no HTTP)."""
import os, sys, tempfile, time, json, statistics
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from sakshi.store import Store
from sakshi.devsim import DeviceSim
from sakshi import verifier, core

N = int(sys.argv[1]) if len(sys.argv) > 1 else 2000
with tempfile.TemporaryDirectory() as d:
    s = Store(d)
    for i in range(50):
        s.add_asset({"id": f"A-{i:04d}", "type": "road", "name": f"asset {i}", "lat_e6": 22719600, "lon_e6": 75857700})
    code = s.new_enrol_code("inspector"); dev = DeviceSim(); dev.device_id = s.enrol(code, "bench", dev.jwk)["device_id"]
    recs = [dev.inspection(f"A-{i % 50:04d}", 3 + i % 3, "bench", ts="2026-11-28T09:00:00Z", lat_e6=22719650, lon_e6=75857700) for i in range(N)]
    t = time.perf_counter()
    for r in recs: s.append(r)
    ingest = time.perf_counter() - t
    t = time.perf_counter(); s.seal(); seal = time.perf_counter() - t
    exp = s.export(); size = len(json.dumps(exp))
    t = time.perf_counter(); rep = verifier.audit(exp); audit = time.perf_counter() - t
    rid = recs[N // 2]["id"]; p = s.proof(rid)
    t = time.perf_counter(); ok = core.verify_proof(p["record"]["hash"], p["proof"], p["checkpoint"]["merkle_root"]); pv = (time.perf_counter() - t) * 1e6
    print(json.dumps({"records": N, "ingest_records_per_sec": round(N / ingest), "seal_ms": round(seal * 1000, 1),
                      "full_audit_s": round(audit, 2), "audit_records_per_sec": round(N / audit), "export_kb": round(size / 1024),
                      "proof_steps": len(p["proof"]), "proof_bytes": len(json.dumps(p["proof"])), "proof_verify_us": round(pv), "audit_ok": rep["ok"] and ok}, indent=1))
