"""In-process demo dataset (same story as tools/seed_demo.py, no HTTP needed).

Used when the server starts with SAKSHI_SEED_DEMO=1 so a freshly deployed demo is never empty.
Includes a few deliberately suspicious records so the rule-based risk flags have something to show.
"""
from datetime import timedelta
from .devsim import DeviceSim
from .store import Store, fmt, parse_ts

ASSETS = [("RD-0001", "road", "MG Road, km 4 carriageway", "W12", 22.7196, 75.8577),
          ("RD-0002", "road", "AB Road service lane", "W12", 22.7290, 75.8690),
          ("WP-0007", "water_point", "Hand pump, Ward 3 market", "W03", 22.7240, 75.8600),
          ("WP-0011", "water_point", "Community tap, Ward 5", "W05", 22.7101, 75.8450),
          ("SL-0031", "streetlight", "Streetlight cluster, Palasia", "W08", 22.7240, 75.8830),
          ("SL-0032", "streetlight", "Streetlight, Vijay Nagar chowk", "W09", 22.7533, 75.8937),
          ("BR-0003", "bridge", "Footbridge over Khan river", "W02", 22.7188, 75.8480),
          ("DR-0014", "drain", "Storm drain, Rajwada", "W01", 22.7185, 75.8553)]
PHOTO = "ab" * 32


def seed(store: Store):
    """Fill an empty store. Returns True if it seeded, False if data already existed."""
    if store.db.execute("SELECT COUNT(*) FROM assets").fetchone()[0]:
        return False
    now = store.clock()
    ts = lambda **k: fmt(now - timedelta(**k))
    for a in ASSETS:
        store.add_asset({"id": a[0], "type": a[1], "name": a[2], "ward": a[3], "lat_e6": round(a[4] * 1e6), "lon_e6": round(a[5] * 1e6)})

    def phone(role, name):
        d = DeviceSim(name)
        d.device_id = store.enrol(store.new_enrol_code(role), name, d.jwk)["device_id"]
        return d

    ravi, meena, eng = phone("inspector", "Ravi (ward 12)"), phone("inspector", "Meena (ward 3/5)"), phone("engineer", "Eng. Sharma (PWD)")
    pos = {a[0]: (round(a[4] * 1e6), round(a[5] * 1e6)) for a in ASSETS}
    near = lambda aid, d=20: (pos[aid][0] + d, pos[aid][1])
    recs = []
    for day in range(13, 0, -1):
        for who, aids in ((ravi, ["RD-0001", "RD-0002", "DR-0014"]), (meena, ["WP-0007", "WP-0011", "SL-0031"])):
            aid = aids[day % len(aids)]
            recs.append(who.inspection(aid, 4 if day % 3 else 5, "routine check", ts(days=day, hours=3), *near(aid)))
    recs += [ravi.inspection("RD-0001", 2, "deep pothole on left lane", ts(days=6), *near("RD-0001")),
             ravi.inspection("RD-0001", 1, "pothole has grown, bikes swerving", ts(days=5, hours=2), *near("RD-0001")),
             meena.inspection("WP-0007", 2, "handle loose, low flow", ts(days=1, hours=5), *near("WP-0007", 15)),
             meena.inspection("SL-0031", 2, "3 of 6 lamps dark", ts(days=4), *near("SL-0031")),
             eng.repair("SL-0031", True, "lamps replaced, driver reset", ts(days=3, hours=6)),
             ravi.inspection("DR-0014", 1, "drain blocked, water on road", ts(hours=30), *near("DR-0014")),
             meena.inspection("BR-0003", 3, "railing rust, monitor", ts(days=2), 22718000, 75849000)]
    # three records that trip the advisory risk rules (far from asset, reused photo, impossible travel)
    far = meena.inspection("WP-0011", 4, "tap fine", ts(hours=20), 22760000, 75900000)
    p1 = ravi.record("RD-0002", "inspection", {"score": 4, "note": "service lane ok", "photo_sha256": PHOTO,
                                                 "lat_e6": pos["RD-0002"][0], "lon_e6": pos["RD-0002"][1]}, ts(hours=9))
    p2 = ravi.record("SL-0032", "inspection", {"score": 4, "note": "all lamps lit", "photo_sha256": PHOTO,
                                                 "lat_e6": pos["SL-0032"][0], "lon_e6": pos["SL-0032"][1]}, fmt(now - timedelta(hours=8, minutes=59)))
    recs += [far, p1, p2]
    real_clock = store.clock
    for r in sorted(recs, key=lambda x: x["client_ts"]):          # replay as if each phone synced soon after signing
        store.clock = lambda r=r: parse_ts(r["client_ts"]) + timedelta(seconds=30)
        store.append(r)
    store.clock = real_clock
    store.seal()
    store.append({"id": "rep_demo0001", "asset_id": "WP-0011", "kind": "citizen_report", "client_ts": fmt(now),
                  "payload": {"note": "Tap drips all night, wasting water."}}, citizen=True)
    store.append(meena.inspection("WP-0011", 3, "dripping tap confirmed (recorded offline in a basement)", ts(hours=2), *near("WP-0011")))
    store.seal()
    return True
