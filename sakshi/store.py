"""SQLite storage: append-only hash-chained record log, checkpoints, defects."""
import json, os, re, secrets, sqlite3, threading
from datetime import datetime, timedelta, timezone
from . import core

SLA_HOURS = {"critical": 48, "major": 168}
GEO_LIMIT_M = 200
ASSET_ID_RE = re.compile(r"^[A-Z0-9][A-Z0-9_.-]{0,39}$")
LAT_MAX, LON_MAX = 90_000_000, 180_000_000
ISO = "%Y-%m-%dT%H:%M:%SZ"

SCHEMA = """
CREATE TABLE IF NOT EXISTS assets(id TEXT PRIMARY KEY, type TEXT NOT NULL, name TEXT NOT NULL,
  ward TEXT, lat_e6 INTEGER, lon_e6 INTEGER, created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS devices(id TEXT PRIMARY KEY, name TEXT NOT NULL, role TEXT NOT NULL,
  jwk TEXT NOT NULL, enrolled_at TEXT NOT NULL, revoked INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS enrol_codes(code TEXT PRIMARY KEY, role TEXT NOT NULL, used INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS records(seq INTEGER PRIMARY KEY AUTOINCREMENT, id TEXT UNIQUE NOT NULL,
  asset_id TEXT NOT NULL, kind TEXT NOT NULL, device_id TEXT, client_ts TEXT NOT NULL, server_ts TEXT NOT NULL,
  payload TEXT NOT NULL, sig TEXT, geo_distance_m INTEGER, prev_hash TEXT NOT NULL, hash TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS rec_asset ON records(asset_id, seq);
CREATE TABLE IF NOT EXISTS checkpoints(n INTEGER PRIMARY KEY, first_seq INTEGER NOT NULL, last_seq INTEGER NOT NULL,
  count INTEGER NOT NULL, merkle_root TEXT NOT NULL, head_hash TEXT NOT NULL, prev_checkpoint_hash TEXT NOT NULL,
  sealed_at TEXT NOT NULL, signature TEXT NOT NULL, hash TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS defects(id INTEGER PRIMARY KEY AUTOINCREMENT, asset_id TEXT NOT NULL, severity TEXT NOT NULL,
  opened_record TEXT NOT NULL, opened_at TEXT NOT NULL, due_at TEXT NOT NULL, closed_record TEXT, closed_at TEXT);
"""


class Rejected(Exception):
    def __init__(self, code, msg):
        super().__init__(msg); self.code, self.msg = code, msg


def parse_ts(s):
    if not isinstance(s, str):
        raise ValueError("timestamp must be a string")
    s = s.strip()
    if s.endswith("Z"):
        s = s[:-1] + "+00:00"
    d = datetime.fromisoformat(s)
    if d.tzinfo is None:
        raise ValueError("timestamp needs a timezone (use Z)")
    return d.astimezone(timezone.utc)


def fmt(d): return d.astimezone(timezone.utc).strftime(ISO)


class Store:
    def __init__(self, data_dir, clock=None):
        os.makedirs(data_dir, exist_ok=True)
        self._path = os.path.join(data_dir, "sakshi.db")
        self._local = threading.local()          # one SQLite connection per thread: readers never see uncommitted rows
        self.db.execute("PRAGMA journal_mode=WAL")
        self.db.executescript(SCHEMA)
        self.lock = threading.RLock()
        self.clock = clock or (lambda: datetime.now(timezone.utc))
        self.key = core.load_or_create_server_key(os.path.join(data_dir, "server_key.pem"))

    @property
    def db(self):
        c = getattr(self._local, "conn", None)
        if c is None:
            c = sqlite3.connect(self._path, isolation_level=None, timeout=30)
            c.row_factory = sqlite3.Row
            self._local.conn = c
        return c

    # ------------------------------------------------------------- assets
    def add_asset(self, a):
        for f in ("id", "type", "name"):
            if not isinstance(a.get(f), str) or not a[f].strip():
                raise Rejected(422, f"asset.{f} is required")
        if not ASSET_ID_RE.match(a["id"]):
            raise Rejected(422, "asset.id must be 1-40 characters: A-Z, 0-9, '-', '_' or '.' (uppercase)")
        for f, lim in (("lat_e6", LAT_MAX), ("lon_e6", LON_MAX)):
            if a.get(f) is not None and (type(a[f]) is not int or abs(a[f]) > lim):
                raise Rejected(422, f"asset.{f} must be an integer in micro-degrees within range")
        if (a.get("lat_e6") is None) != (a.get("lon_e6") is None):
            raise Rejected(422, "asset needs both lat_e6 and lon_e6, or neither")
        with self.lock:
            try:
                self.db.execute("INSERT INTO assets VALUES(?,?,?,?,?,?,?)",
                                (a["id"], a["type"], a["name"], a.get("ward"), a.get("lat_e6"), a.get("lon_e6"), fmt(self.clock())))
            except sqlite3.IntegrityError:
                raise Rejected(409, "asset id already exists")

    def asset(self, aid):
        r = self.db.execute("SELECT * FROM assets WHERE id=?", (aid,)).fetchone()
        return dict(r) if r else None

    def assets(self):
        out = []
        for r in self.db.execute("SELECT * FROM assets ORDER BY id"):
            a = dict(r)
            last = self.db.execute("SELECT payload,client_ts FROM records WHERE asset_id=? AND kind='inspection' ORDER BY seq DESC LIMIT 1", (a["id"],)).fetchone()
            a["last_score"] = json.loads(last["payload"])["score"] if last else None
            a["last_inspected"] = last["client_ts"] if last else None
            d = self.db.execute("SELECT severity,due_at FROM defects WHERE asset_id=? AND closed_record IS NULL", (a["id"],)).fetchone()
            a["open_defect"] = dict(d) if d else None
            out.append(a)
        return out

    # ------------------------------------------------------------ devices
    def new_enrol_code(self, role):
        if role not in ("inspector", "engineer"):
            raise Rejected(422, "role must be inspector or engineer")
        code = secrets.token_urlsafe(9)
        with self.lock:
            self.db.execute("INSERT INTO enrol_codes(code,role) VALUES(?,?)", (code, role))
        return code

    def enrol(self, code, name, jwk):
        if not core.valid_p256_jwk(jwk):
            raise Rejected(422, "public_key must be a P-256 JWK")
        if not isinstance(name, str) or not name.strip():
            raise Rejected(422, "name is required")
        with self.lock:
            row = self.db.execute("SELECT * FROM enrol_codes WHERE code=? AND used=0", (code,)).fetchone()
            if not row:
                raise Rejected(403, "invalid or already used enrolment code")
            did = "dev_" + secrets.token_hex(6)
            self.db.execute("UPDATE enrol_codes SET used=1 WHERE code=?", (code,))
            pub = {"kty": "EC", "crv": "P-256", "x": jwk["x"], "y": jwk["y"]}
            self.db.execute("INSERT INTO devices VALUES(?,?,?,?,?,0)", (did, name.strip(), row["role"], json.dumps(pub), fmt(self.clock())))
        return {"device_id": did, "role": row["role"]}

    def revoke(self, did):
        with self.lock:
            n = self.db.execute("UPDATE devices SET revoked=1 WHERE id=?", (did,)).rowcount
        if not n:
            raise Rejected(404, "unknown device")

    def devices(self):
        return [{"id": r["id"], "name": r["name"], "role": r["role"], "jwk": json.loads(r["jwk"]), "revoked": bool(r["revoked"])}
                for r in self.db.execute("SELECT * FROM devices ORDER BY enrolled_at")]

    # ------------------------------------------------------------ records
    @staticmethod
    def signed_message(rec):
        return {"v": 1, "id": rec["id"], "asset_id": rec["asset_id"], "kind": rec["kind"],
                "device_id": rec.get("device_id"), "client_ts": rec["client_ts"], "payload": rec["payload"]}

    @staticmethod
    def chain_hash(prev, seq, server_ts, geo, msg, sig):
        body = {"seq": seq, "server_ts": server_ts, "geo_distance_m": geo, "msg": msg, "sig": sig}
        return core.sha256_hex(prev + "|" + core.canon(body))

    def _validate_payload(self, kind, p):
        if not isinstance(p, dict):
            raise Rejected(422, "payload must be an object")
        note = p.get("note", "")
        if not isinstance(note, str) or len(note) > 500:
            raise Rejected(422, "note must be text up to 500 characters")
        allowed = {"inspection": {"score", "note", "lat_e6", "lon_e6", "photo_sha256"},
                   "repair": {"resolved", "note", "lat_e6", "lon_e6"},
                   "citizen_report": {"note", "contact"}}[kind]
        if set(p) - allowed:
            raise Rejected(422, "unexpected payload fields: " + ", ".join(sorted(set(p) - allowed)))
        if kind == "inspection":
            if type(p.get("score")) is not int or not 1 <= p["score"] <= 5:
                raise Rejected(422, "inspection score must be an integer 1-5")
        if kind == "repair" and type(p.get("resolved")) is not bool:
            raise Rejected(422, "repair.resolved must be true or false")
        if kind == "citizen_report" and not note.strip():
            raise Rejected(422, "report needs a description")
        for f, lim in (("lat_e6", LAT_MAX), ("lon_e6", LON_MAX)):
            if f in p and (type(p[f]) is not int or abs(p[f]) > lim):
                raise Rejected(422, f"{f} must be an integer in micro-degrees within range")
        if ("lat_e6" in p) != ("lon_e6" in p):
            raise Rejected(422, "send both lat_e6 and lon_e6, or neither")
        if "contact" in p and (not isinstance(p["contact"], str) or len(p["contact"]) > 200):
            raise Rejected(422, "contact must be text up to 200 characters")
        if "photo_sha256" in p and (not isinstance(p["photo_sha256"], str) or len(p["photo_sha256"]) != 64):
            raise Rejected(422, "photo_sha256 must be a 64-char hex digest")

    def append(self, rec, *, citizen=False):
        """Validate and append one record. Idempotent on rec['id']."""
        try:
            rid, aid, kind = rec["id"], rec["asset_id"], rec["kind"]
            cts = parse_ts(rec["client_ts"])
        except (KeyError, ValueError, TypeError) as e:
            raise Rejected(422, f"malformed record: {e}")
        if not isinstance(rid, str) or not 8 <= len(rid) <= 64:
            raise Rejected(422, "id must be a unique string of 8-64 chars")
        if not isinstance(aid, str):
            raise Rejected(422, "asset_id must be text")
        if rec.get("device_id") is not None and not isinstance(rec["device_id"], str):
            raise Rejected(422, "device_id must be text")
        if rec.get("sig") is not None and not isinstance(rec["sig"], str):
            raise Rejected(422, "sig must be text")
        if kind not in ("inspection", "repair", "citizen_report"):
            raise Rejected(422, "unknown kind")
        if citizen != (kind == "citizen_report"):
            raise Rejected(403, "citizen reports use the public endpoint; field records must be signed")
        self._validate_payload(kind, rec.get("payload"))
        rec = dict(rec, device_id=None if citizen else rec.get("device_id"))
        msg = self.signed_message(rec)
        try:
            core.canon(msg)
        except ValueError as e:
            raise Rejected(422, str(e))
        with self.lock:
            existing = self.db.execute("SELECT * FROM records WHERE id=?", (rid,)).fetchone()
            if existing:
                same = (existing["asset_id"] == aid and existing["kind"] == kind and existing["client_ts"] == rec["client_ts"]
                        and existing["payload"] == core.canon(rec["payload"]) and existing["sig"] == rec.get("sig"))
                if same:
                    return {**self._row(existing), "duplicate": True}
                raise Rejected(409, "id already used by a different record")
            asset = self.asset(aid)
            if not asset:
                raise Rejected(404, "unknown asset")
            now = self.clock()
            if cts > now + timedelta(minutes=10):
                raise Rejected(422, "client_ts is in the future")
            if not citizen:
                dev = self.db.execute("SELECT * FROM devices WHERE id=?", (rec.get("device_id"),)).fetchone()
                if not dev:
                    raise Rejected(403, "unknown device")
                if dev["revoked"]:
                    raise Rejected(403, "device has been revoked")
                want = {"inspection": "inspector", "repair": "engineer"}[kind]
                if dev["role"] != want:
                    raise Rejected(403, f"{kind} records must come from a {want} device")
                if not core.verify_device_sig(json.loads(dev["jwk"]), core.canon(msg), rec.get("sig") or ""):
                    raise Rejected(403, "signature does not verify")
            geo = None
            p = rec["payload"]
            if "lat_e6" in p and "lon_e6" in p and asset["lat_e6"] is not None:
                geo = core.haversine_m(p["lat_e6"], p["lon_e6"], asset["lat_e6"], asset["lon_e6"])
            self.db.execute("BEGIN IMMEDIATE")
            try:
                last = self.db.execute("SELECT seq,hash FROM records ORDER BY seq DESC LIMIT 1").fetchone()
                seq, prev = (last["seq"] + 1, last["hash"]) if last else (1, core.GENESIS)
                sts = fmt(now)
                sig = None if citizen else rec["sig"]
                h = self.chain_hash(prev, seq, sts, geo, msg, sig)
                self.db.execute("INSERT INTO records(seq,id,asset_id,kind,device_id,client_ts,server_ts,payload,sig,geo_distance_m,prev_hash,hash)"
                                " VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
                                (seq, rid, aid, kind, msg["device_id"], rec["client_ts"], sts, core.canon(p), sig, geo, prev, h))
                self._update_defects(rid, aid, kind, p, cts, now)
                self.db.execute("COMMIT")
            except Exception:
                self.db.execute("ROLLBACK"); raise
            return {**self._row(self.db.execute("SELECT * FROM records WHERE id=?", (rid,)).fetchone()), "duplicate": False}

    def _update_defects(self, rid, aid, kind, p, cts, now):
        opened = fmt(min(cts, now))
        if kind == "inspection" and p["score"] <= 2:
            sev = "critical" if p["score"] == 1 else "major"
            due = fmt(min(cts, now) + timedelta(hours=SLA_HOURS[sev]))
            cur = self.db.execute("SELECT * FROM defects WHERE asset_id=? AND closed_record IS NULL", (aid,)).fetchone()
            if not cur:
                self.db.execute("INSERT INTO defects(asset_id,severity,opened_record,opened_at,due_at) VALUES(?,?,?,?,?)", (aid, sev, rid, opened, due))
            elif cur["severity"] == "major" and sev == "critical":
                self.db.execute("UPDATE defects SET severity='critical', due_at=? WHERE id=?", (min(due, cur["due_at"]), cur["id"]))
        elif kind == "repair" and p["resolved"]:
            self.db.execute("UPDATE defects SET closed_record=?, closed_at=? WHERE asset_id=? AND closed_record IS NULL", (rid, opened, aid))

    @staticmethod
    def _row(r):
        d = dict(r); d["payload"] = json.loads(d["payload"]); return d

    def record(self, rid):
        r = self.db.execute("SELECT * FROM records WHERE id=?", (rid,)).fetchone()
        return self._row(r) if r else None

    def history(self, aid):
        return [self._row(r) for r in self.db.execute("SELECT * FROM records WHERE asset_id=? ORDER BY seq", (aid,))]

    def records(self, since=0, limit=1000):
        return [self._row(r) for r in self.db.execute("SELECT * FROM records WHERE seq>? ORDER BY seq LIMIT ?", (since, limit))]

    # -------------------------------------------------------- checkpoints
    def seal(self):
        with self.lock:
            last_cp = self.db.execute("SELECT * FROM checkpoints ORDER BY n DESC LIMIT 1").fetchone()
            start = (last_cp["last_seq"] if last_cp else 0)
            rows = self.db.execute("SELECT seq,hash FROM records WHERE seq>? ORDER BY seq", (start,)).fetchall()
            if not rows:
                raise Rejected(409, "nothing new to seal")
            body = {"n": (last_cp["n"] + 1) if last_cp else 1, "first_seq": rows[0]["seq"], "last_seq": rows[-1]["seq"],
                    "count": len(rows), "merkle_root": core.merkle_root([r["hash"] for r in rows]),
                    "head_hash": rows[-1]["hash"], "prev_checkpoint_hash": last_cp["hash"] if last_cp else core.GENESIS,
                    "sealed_at": fmt(self.clock())}
            text = core.canon(body)
            sig = core.b64e(self.key.sign(text.encode()))
            h = core.sha256_hex(text)
            self.db.execute("INSERT INTO checkpoints VALUES(?,?,?,?,?,?,?,?,?,?)",
                            (body["n"], body["first_seq"], body["last_seq"], body["count"], body["merkle_root"], body["head_hash"],
                             body["prev_checkpoint_hash"], body["sealed_at"], sig, h))
            return {**body, "signature": sig, "hash": h}

    def checkpoints(self):
        return [dict(r) for r in self.db.execute("SELECT * FROM checkpoints ORDER BY n")]

    def proof(self, rid):
        r = self.record(rid)
        if not r:
            raise Rejected(404, "unknown record")
        dev = None
        if r["device_id"]:
            row = self.db.execute("SELECT id,role,jwk,revoked FROM devices WHERE id=?", (r["device_id"],)).fetchone()
            if row:
                dev = {"id": row["id"], "role": row["role"], "jwk": json.loads(row["jwk"]), "revoked": bool(row["revoked"])}
        cp = self.db.execute("SELECT * FROM checkpoints WHERE first_seq<=? AND last_seq>=?", (r["seq"], r["seq"])).fetchone()
        if not cp:
            return {"record": r, "device": dev, "sealed": False, "checkpoint": None, "proof": None}
        leaves = [x["hash"] for x in self.db.execute("SELECT hash FROM records WHERE seq BETWEEN ? AND ? ORDER BY seq", (cp["first_seq"], cp["last_seq"]))]
        idx = r["seq"] - cp["first_seq"]
        return {"record": r, "device": dev, "sealed": True, "checkpoint": dict(cp), "proof": core.merkle_proof(leaves, idx),
                "server_public_key": core.ed_pub_b64(self.key)}

    # ------------------------------------------------------ defects/stats
    def defects(self, only_open=True):
        now = fmt(self.clock())
        q = "SELECT * FROM defects" + (" WHERE closed_record IS NULL" if only_open else "") + " ORDER BY due_at"
        out = []
        for r in self.db.execute(q):
            d = dict(r)
            d["overdue"] = d["closed_record"] is None and d["due_at"] < now
            a = self.asset(d["asset_id"]); d["asset_name"] = a["name"] if a else None
            out.append(d)
        return out

    def stats(self):
        n = lambda q: self.db.execute(q).fetchone()[0]
        d = self.defects()
        sealed = n("SELECT COALESCE(MAX(last_seq),0) FROM checkpoints")
        return {"assets": n("SELECT COUNT(*) FROM assets"), "records": n("SELECT COUNT(*) FROM records"),
                "sealed_records": sealed, "unsealed_records": n("SELECT COUNT(*) FROM records") - sealed,
                "checkpoints": n("SELECT COUNT(*) FROM checkpoints"), "devices": n("SELECT COUNT(*) FROM devices WHERE revoked=0"),
                "open_defects": len(d), "overdue_defects": sum(x["overdue"] for x in d),
                "closed_defects": n("SELECT COUNT(*) FROM defects WHERE closed_record IS NOT NULL")}

    def risk_flags(self):
        from . import risk
        return risk.compute(self.records(0, 10**9), self.assets(), self.devices())

    def export(self):
        return {"version": 1, "server_public_key": core.ed_pub_b64(self.key), "devices": self.devices(),
                "records": self.records(0, 10**9), "checkpoints": self.checkpoints()}
