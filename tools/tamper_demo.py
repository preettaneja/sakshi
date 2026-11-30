#!/usr/bin/env python3
"""Show tamper detection live (good for the demo video):
    python tools/tamper_demo.py http://localhost:8000
Downloads the ledger, quietly rewrites one inspection score the way a dishonest insider would, then audits both copies."""
import json, os, sys, urllib.request
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from sakshi import verifier

base = (sys.argv[1] if len(sys.argv) > 1 else "http://localhost:8000").rstrip("/")
exp = json.load(urllib.request.urlopen(base + "/api/export"))
print("Honest ledger  ->", "INTACT" if verifier.audit(exp)["ok"] else "PROBLEMS")
victim = next(r for r in exp["records"] if r["kind"] == "inspection" and r["payload"]["score"] <= 2)
print(f"\nInsider edits record #{victim['seq']} on {victim['asset_id']}: score {victim['payload']['score']} -> 5, note rewritten")
victim["payload"].update(score=5, note="all good")
rep = verifier.audit(exp)
print("Edited ledger  ->", "INTACT" if rep["ok"] else "TAMPERING DETECTED")
for p in rep["problems"]: print("   -", p)
