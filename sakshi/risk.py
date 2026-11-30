"""Rule-based risk flags.

These are plain, transparent checks over data already in the ledger. They are NOT machine learning
and they are advisory: a flag means "a human should look at this", never "this record is false".
Every rule is listed in RULES so a reader can see exactly what is checked.
"""
from . import core
from .store import GEO_LIMIT_M, parse_ts

RULES = {
    "far_from_asset": "The phone's GPS was more than 200 m from the asset when the record was signed (high above 1 km).",
    "no_location": "An inspection of an asset with known coordinates was signed with no GPS position.",
    "implausible_travel": "The same phone signed at two different assets faster than a vehicle could travel between them (over 120 km/h).",
    "rapid_signing": "The same phone signed two records less than 20 seconds apart.",
    "burst": "The same phone signed 8 or more records within 10 minutes.",
    "reused_photo": "The photo fingerprint was already attached to an earlier record.",
    "backdated": "The record reached the server more than 72 hours after it was signed.",
}
SEVERITY_ORDER = {"high": 0, "medium": 1, "low": 2}
RAPID_S, BURST_N, BURST_WINDOW_S, MAX_KMH, BACKDATE_H = 20, 8, 600, 120, 72


def compute(records, assets, devices=None):
    """Return {label, rules, flags[], summary{}} for all signed field records."""
    by_asset = {a["id"]: a for a in assets}
    field = [r for r in records if r["kind"] in ("inspection", "repair") and r.get("device_id")]
    flags = []

    def flag(r, rule, severity, detail):
        flags.append({"seq": r["seq"], "record_id": r["id"], "asset_id": r["asset_id"], "device_id": r["device_id"],
                      "rule": rule, "severity": severity, "detail": detail})

    for r in field:
        a = by_asset.get(r["asset_id"]) or {}
        g = r.get("geo_distance_m")
        if g is not None and g > GEO_LIMIT_M:
            flag(r, "far_from_asset", "high" if g > 1000 else "medium", f"{g} m from the asset")
        if r["kind"] == "inspection" and g is None and a.get("lat_e6") is not None:
            flag(r, "no_location", "low", "no GPS position was signed with this inspection")
        lag_h = (parse_ts(r["server_ts"]) - parse_ts(r["client_ts"])).total_seconds() / 3600
        if lag_h > BACKDATE_H:
            flag(r, "backdated", "low", f"uploaded {lag_h:.0f} h after it was signed")

    first_photo = {}
    for r in sorted(field, key=lambda x: x["seq"]):
        ph = r["payload"].get("photo_sha256")
        if not ph:
            continue
        if ph in first_photo:
            flag(r, "reused_photo", "high", f"same photo fingerprint as record #{first_photo[ph]}")
        else:
            first_photo[ph] = r["seq"]

    by_dev = {}
    for r in field:
        by_dev.setdefault(r["device_id"], []).append(r)
    for recs in by_dev.values():
        recs = sorted(recs, key=lambda x: (parse_ts(x["client_ts"]), x["seq"]))
        times = [parse_ts(x["client_ts"]).timestamp() for x in recs]
        lo = 0
        for i, r in enumerate(recs):
            while times[i] - times[lo] > BURST_WINDOW_S:
                lo += 1
            if i - lo + 1 >= BURST_N:
                flag(r, "burst", "medium", f"{i - lo + 1} records within 10 minutes")
            if i == 0:
                continue
            prev, dt = recs[i - 1], max(times[i] - times[i - 1], 0)
            if dt < RAPID_S:
                flag(r, "rapid_signing", "medium", f"{int(dt)} s after the previous record from this phone")
            pa, ca = by_asset.get(prev["asset_id"]) or {}, by_asset.get(r["asset_id"]) or {}
            if prev["asset_id"] != r["asset_id"] and pa.get("lat_e6") is not None and ca.get("lat_e6") is not None:
                dist = core.haversine_m(pa["lat_e6"], pa["lon_e6"], ca["lat_e6"], ca["lon_e6"])
                kmh = dist / 1000 / (max(dt, 1) / 3600)
                if dist >= 500 and kmh > MAX_KMH:
                    flag(r, "implausible_travel", "high", f"{dist / 1000:.1f} km from the previous asset in {max(int(dt), 1)} s")

    flags.sort(key=lambda f: (SEVERITY_ORDER[f["severity"]], -f["seq"]))
    summary = {"total": len(flags), "by_severity": {}, "by_rule": {}}
    for f in flags:
        summary["by_severity"][f["severity"]] = summary["by_severity"].get(f["severity"], 0) + 1
        summary["by_rule"][f["rule"]] = summary["by_rule"].get(f["rule"], 0) + 1
    return {"label": "Rule-based risk flags. Advisory only: not machine learning, and not proof that a record is false.",
            "rules": RULES, "flags": flags, "summary": summary}
