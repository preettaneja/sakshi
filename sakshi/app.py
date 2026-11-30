"""FastAPI application factory."""
import asyncio, hmac, os, time
from collections import defaultdict, deque
from contextlib import asynccontextmanager
from fastapi import Depends, FastAPI, Header, HTTPException, Request
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException as StarletteHTTPException
import segno
from . import __version__, core, credential, demo, verifier
from .store import Rejected, Store

STATIC = os.path.join(os.path.dirname(__file__), "static")
CSP = ("default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; "
       "connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'")


def qr_target(base, aid):
    """What a printed asset label encodes: the public verify page (it links onward to the inspector form)."""
    return f"{base.rstrip('/')}/verify.html#/a/{aid}"


def _env_flag(name):
    return os.environ.get(name, "").strip().lower() in ("1", "true", "yes", "on")


def create_app(data_dir=None, admin_token=None, clock=None, citizen_limit=10, audit_cache_s=0,
               autoseal_minutes=None, seed_demo=None, demo_open_enrol=None):
    data_dir = data_dir or os.environ.get("SAKSHI_DATA", "./data")
    admin_token = admin_token or os.environ.get("SAKSHI_ADMIN_TOKEN", "")
    if not admin_token:
        admin_token = "demo-admin"
        print("WARNING: SAKSHI_ADMIN_TOKEN not set - using the public demo token. Set it for any real deployment.")
    if autoseal_minutes is None:
        autoseal_minutes = float(os.environ.get("SAKSHI_AUTOSEAL_MINUTES", "0") or 0)
    seed_demo = _env_flag("SAKSHI_SEED_DEMO") if seed_demo is None else seed_demo
    demo_open_enrol = _env_flag("SAKSHI_DEMO_OPEN_ENROL") if demo_open_enrol is None else demo_open_enrol
    store = Store(data_dir, clock)
    if seed_demo and demo.seed(store):
        print("Seeded the demo dataset (SAKSHI_SEED_DEMO is on).")

    @asynccontextmanager
    async def lifespan(_):
        task = None
        if autoseal_minutes > 0:
            async def loop():
                while True:
                    await asyncio.sleep(autoseal_minutes * 60)
                    try:
                        await asyncio.to_thread(store.seal)
                    except Rejected:
                        pass                                   # nothing new to seal
                    except Exception as e:                     # keep the loop alive; the next tick retries
                        print("auto-seal failed:", e)
            task = asyncio.create_task(loop())
        yield
        if task:
            task.cancel()

    app = FastAPI(title="Sakshi", version=__version__, lifespan=lifespan, docs_url=None, redoc_url=None,
                  description="Tamper-evident public-asset maintenance ledger. Open API: anyone can read and independently verify it.")
    app.add_middleware(GZipMiddleware, minimum_size=500)
    app.state.store = store
    buckets = defaultdict(deque)
    audit_cache = {"at": 0.0, "value": None}

    def hit(name, request, limit, window=3600, count=True):
        """Sliding-window counter per (bucket, client IP). Returns False once the limit is reached."""
        key = (name, request.client.host if request.client else "?")
        q, now = buckets[key], time.monotonic()
        while q and now - q[0] > window:
            q.popleft()
        if len(q) >= limit:
            return False
        if count:
            q.append(now)
        elif not q:
            buckets.pop(key, None)
        return True

    @app.middleware("http")
    async def security_headers(request: Request, call_next):
        resp = await call_next(request)
        resp.headers.setdefault("X-Content-Type-Options", "nosniff")
        resp.headers.setdefault("Referrer-Policy", "no-referrer")
        resp.headers.setdefault("X-Frame-Options", "DENY")
        resp.headers.setdefault("Content-Security-Policy", CSP)
        return resp

    @app.exception_handler(Rejected)
    async def _rej(_, e: Rejected):
        return JSONResponse({"detail": e.msg}, status_code=e.code)

    @app.exception_handler(StarletteHTTPException)
    async def _http(request: Request, e: StarletteHTTPException):
        # Browsers get a friendly page for unknown URLs; the API keeps returning JSON.
        if e.status_code == 404 and not request.url.path.startswith("/api/") and "text/html" in request.headers.get("accept", ""):
            return FileResponse(os.path.join(STATIC, "404.html"), status_code=404)
        return JSONResponse({"detail": e.detail}, status_code=e.status_code, headers=getattr(e, "headers", None))

    def admin(request: Request, x_admin_token: str = Header(default="")):
        if not hit("admin-fail", request, 20, 600, count=False):
            raise HTTPException(429, "too many failed attempts; try again later")
        if not hmac.compare_digest(x_admin_token.encode(), admin_token.encode()):
            hit("admin-fail", request, 20, 600)
            raise HTTPException(401, "admin token required")

    # ---- admin
    @app.post("/api/assets", dependencies=[Depends(admin)], status_code=201)
    def add_asset(a: dict):
        store.add_asset(a); return store.asset(a["id"])

    @app.post("/api/enrol-codes", dependencies=[Depends(admin)], status_code=201)
    def enrol_code(b: dict):
        return {"code": store.new_enrol_code(b.get("role", "inspector")), "role": b.get("role", "inspector")}

    @app.post("/api/devices/{did}/revoke", dependencies=[Depends(admin)])
    def revoke(did: str):
        store.revoke(did); return {"revoked": did}

    @app.post("/api/checkpoints/seal", dependencies=[Depends(admin)], status_code=201)
    def seal():
        return store.seal()

    # ---- devices & records
    @app.post("/api/devices/enrol", status_code=201)
    def enrol(b: dict, request: Request):
        if not hit("enrol", request, 30):
            raise HTTPException(429, "too many enrolment attempts; try again later")
        return store.enrol(b.get("code", ""), b.get("name", ""), b.get("public_key") or {})

    @app.post("/api/demo/enrol-code", status_code=201)
    def demo_enrol_code(b: dict, request: Request):
        """Only when SAKSHI_DEMO_OPEN_ENROL=1: lets visitors of a public demo try the field app."""
        if not demo_open_enrol:
            raise HTTPException(404, "not found")
        if not hit("demo-code", request, 20):
            raise HTTPException(429, "too many demo codes requested; try again later")
        role = b.get("role", "inspector")
        return {"code": store.new_enrol_code(role), "role": role}

    @app.post("/api/sync")
    def sync(b: dict):
        """Batch upload from a field device's offline queue. Idempotent per record id."""
        recs = b.get("records")
        if not isinstance(recs, list) or len(recs) > 200:
            raise HTTPException(422, "records must be a list of at most 200")
        results = []
        for r in recs:
            try:
                out = store.append(r)
                results.append({"id": r.get("id"), "status": "duplicate" if out["duplicate"] else "accepted", "seq": out["seq"]})
            except Rejected as e:
                results.append({"id": r.get("id") if isinstance(r, dict) else None, "status": "rejected", "code": e.code, "reason": e.msg})
        return {"results": results}

    @app.post("/api/report", status_code=201)
    def citizen_report(b: dict, request: Request):
        if not hit("report", request, citizen_limit):
            raise HTTPException(429, "too many reports from this address; try again later")
        rec = {"id": b.get("id") or "rep_" + os.urandom(8).hex(), "asset_id": b.get("asset_id"), "kind": "citizen_report",
               "client_ts": store.clock().strftime("%Y-%m-%dT%H:%M:%SZ"),
               "payload": {"note": b.get("note", "")}}          # contact details are never published on the public ledger
        out = store.append(rec, citizen=True)
        return {"id": out["id"], "seq": out["seq"]}

    # ---- public, read-only
    @app.get("/api/health")
    def health(): return {"status": "ok", "version": __version__, "demo": demo_open_enrol}

    @app.get("/api/stats")
    def stats(): return store.stats()

    @app.get("/api/assets")
    def assets(): return store.assets()

    @app.get("/api/assets/{aid}")
    def asset(aid: str):
        a = store.asset(aid)
        if not a: raise HTTPException(404, "unknown asset")
        return {"asset": a, "history": store.history(aid), "defects": [d for d in store.defects(False) if d["asset_id"] == aid]}

    @app.get("/api/defects")
    def defects(include_closed: bool = False): return store.defects(not include_closed)

    @app.get("/api/checkpoints")
    def cps(): return {"server_public_key": core.ed_pub_b64(store.key), "checkpoints": store.checkpoints()}

    @app.get("/api/proof/{rid}")
    def proof(rid: str): return store.proof(rid)

    @app.get("/api/records/{rid}/credential")
    def record_credential(rid: str, request: Request):
        p = store.proof(rid)
        if not p["device"]:
            raise HTTPException(404, "this record is unsigned (a citizen report) and has no credential")
        return credential.build(p, str(request.base_url).rstrip("/"))

    @app.get("/api/risk-flags")
    def risk_flags(): return store.risk_flags()

    @app.get("/api/export")
    def export(): return store.export()

    @app.get("/api/audit")
    def audit():
        now = time.monotonic()
        if audit_cache_s and audit_cache["value"] is not None and now - audit_cache["at"] < audit_cache_s:
            return audit_cache["value"]
        out = verifier.audit(store.export())
        audit_cache.update(at=now, value=out)
        return out

    @app.get("/api/qr/{aid}.svg")
    def qr(aid: str, request: Request):
        if not store.asset(aid): raise HTTPException(404, "unknown asset")
        base = str(request.base_url).rstrip("/")
        svg = segno.make(qr_target(base, aid), error="m").svg_inline(scale=6, border=2)
        # svg_inline omits the namespace, which makes the file unusable in <img> or as a standalone image.
        if "xmlns=" not in svg[:200]:
            svg = svg.replace("<svg ", '<svg xmlns="http://www.w3.org/2000/svg" ', 1)
        return Response(svg, media_type="image/svg+xml")

    @app.get("/", include_in_schema=False)
    def home(): return FileResponse(os.path.join(STATIC, "index.html"))

    @app.get("/docs", include_in_schema=False)
    @app.get("/redoc", include_in_schema=False)
    def api_reference():  # own page: Swagger UI loads from a CDN, which the strict CSP (rightly) blocks
        return FileResponse(os.path.join(STATIC, "api.html"))

    app.mount("/", StaticFiles(directory=STATIC), name="static")
    return app


def get_app():  # uvicorn sakshi.app:get_app --factory
    return create_app(audit_cache_s=float(os.environ.get("SAKSHI_AUDIT_CACHE_SECONDS", "20") or 0))
