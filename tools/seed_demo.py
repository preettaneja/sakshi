#!/usr/bin/env python3
"""Fill a running Sakshi server with a realistic demo dataset.

    SAKSHI_ADMIN_TOKEN=demo-admin python tools/seed_demo.py http://localhost:8000
It enrols simulated phones, creates assets, replays two weeks of field work (including an
offline batch with old timestamps), opens/escalates/closes defects, files citizen reports and seals checkpoints.
"""
import json, os, sys, urllib.request
from datetime import datetime, timedelta, timezone
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from sakshi.devsim import DeviceSim

BASE = (sys.argv[1] if len(sys.argv) > 1 else "http://localhost:8000").rstrip("/")
TOKEN = os.environ.get("SAKSHI_ADMIN_TOKEN", "demo-admin")


def call(method, path, body=None, admin=False):
    req = urllib.request.Request(BASE + path, method=method, data=json.dumps(body).encode() if body is not None else None,
                                 headers={"content-type": "application/json", **({"X-Admin-Token": TOKEN} if admin else {})})
    try:
        with urllib.request.urlopen(req) as r: return json.load(r)
    except urllib.error.HTTPError as e:
        raise SystemExit(f"{method} {path} -> {e.code} {e.read().decode()}")


ASSETS = [("RD-0001", "road", "MG Road, km 4 carriageway", "W12", 22.7196, 75.8577), ("RD-0002", "road", "AB Road service lane", "W12", 22.7290, 75.8690),
          ("WP-0007", "water_point", "Hand pump, Ward 3 market", "W03", 22.7240, 75.8600), ("WP-0011", "water_point", "Community tap, Ward 5", "W05", 22.7101, 75.8450),
          ("SL-0031", "streetlight", "Streetlight cluster, Palasia", "W08", 22.7240, 75.8830), ("SL-0032", "streetlight", "Streetlight, Vijay Nagar chowk", "W09", 22.7533, 75.8937),
          ("BR-0003", "bridge", "Footbridge over Khan river", "W02", 22.7188, 75.8480), ("DR-0014", "drain", "Storm drain, Rajwada", "W01", 22.7185, 75.8553)]
now = datetime.now(timezone.utc)
ts = lambda **k: (now - timedelta(**k)).strftime("%Y-%m-%dT%H:%M:%SZ")
for a in ASSETS:
    try: call("POST", "/api/assets", {"id": a[0], "type": a[1], "name": a[2], "ward": a[3], "lat_e6": round(a[4] * 1e6), "lon_e6": round(a[5] * 1e6)}, admin=True)
    except SystemExit as e:
        if "409" not in str(e): raise


def phone(role, name):
    code = call("POST", "/api/enrol-codes", {"role": role}, admin=True)["code"]
    d = DeviceSim(name); d.device_id = call("POST", "/api/devices/enrol", {"code": code, "name": name, "public_key": d.jwk})["device_id"]; return d


ravi, meena, eng = phone("inspector", "Ravi (ward 12)"), phone("inspector", "Meena (ward 3/5)"), phone("engineer", "Eng. Sharma (PWD)")
pos = {a[0]: (round(a[4] * 1e6), round(a[5] * 1e6)) for a in ASSETS}
near = lambda aid, d=20: (pos[aid][0] + d, pos[aid][1])
recs = []
for day in range(13, 0, -1):                                   # routine checks, mostly good
    for who, aids in ((ravi, ["RD-0001", "RD-0002", "DR-0014"]), (meena, ["WP-0007", "WP-0011", "SL-0031"])):
        aid = aids[day % len(aids)]
        recs.append(who.inspection(aid, 4 if day % 3 else 5, "routine check", ts(days=day, hours=3), *near(aid)))
recs += [ravi.inspection("RD-0001", 2, "deep pothole on left lane", ts(days=6), *near("RD-0001")),
         ravi.inspection("RD-0001", 1, "pothole has grown, bikes swerving", ts(days=5, hours=2), *near("RD-0001")),
         meena.inspection("WP-0007", 2, "handle loose, low flow", ts(days=1, hours=5), *near("WP-0007", 15)),
         meena.inspection("SL-0031", 2, "3 of 6 lamps dark", ts(days=4), *near("SL-0031")),
         eng.repair("SL-0031", True, "lamps replaced, driver reset", ts(days=3, hours=6)),
         ravi.inspection("DR-0014", 1, "drain blocked, water on road", ts(hours=30), *near("DR-0014")),
         meena.inspection("BR-0003", 3, "railing rust, monitor", ts(days=2), 22718000, 75849000)]   # ~0.2 km away: presence flag shows
res = call("POST", "/api/sync", {"records": recs[:200]})["results"]
print("synced", sum(r["status"] == "accepted" for r in res), "accepted,", [r for r in res if r["status"] == "rejected"] or "none rejected")
call("POST", "/api/checkpoints/seal", admin=True)
call("POST", "/api/report", {"asset_id": "WP-0011", "note": "Tap drips all night, wasting water."})
late = [meena.inspection("WP-0011", 3, "dripping tap confirmed (recorded offline in a basement)", ts(hours=2), *near("WP-0011"))]
print("offline batch:", call("POST", "/api/sync", {"records": late + late})["results"])   # resend = harmless duplicate
call("POST", "/api/checkpoints/seal", admin=True)
print(json.dumps(call("GET", "/api/stats"), indent=1)); print("audit ok:", call("GET", "/api/audit")["ok"])
