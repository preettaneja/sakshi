"""FastAPI application factory."""
import hmac, os, time
from collections import defaultdict, deque
from fastapi import Depends, FastAPI, Header, HTTPException, Request
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
import segno
from . import __version__, core, verifier
from .store import Rejected, Store

STATIC = os.path.join(os.path.dirname(__file__), "static")


def create_app(data_dir=None, admin_token=None, clock=None, citizen_limit=10):
    data_dir = data_dir or os.environ.get("SAKSHI_DATA", "./data")
    admin_token = admin_token or os.environ.get("SAKSHI_ADMIN_TOKEN", "")
    if not admin_token:
        admin_token = "demo-admin"
        print("WARNING: SAKSHI_ADMIN_TOKEN not set - using the public demo token. Set it for any real deployment.")
    store = Store(data_dir, clock)
    app = FastAPI(title="Sakshi", version=__version__, description="Tamper-evident public-asset maintenance ledger")
    app.add_middleware(GZipMiddleware, minimum_size=500)
    app.state.store = store
    hits = defaultdict(deque)

    @app.exception_handler(Rejected)
    async def _rej(_, e: Rejected):
        return JSONResponse({"detail": e.msg}, status_code=e.code)

    def admin(x_admin_token: str = Header(default="")):
        if not hmac.compare_digest(x_admin_token.encode(), admin_token.encode()):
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
    def enrol(b: dict):
        return store.enrol(b.get("code", ""), b.get("name", ""), b.get("public_key") or {})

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
        ip = request.client.host if request.client else "?"
        q, now = hits[ip], time.monotonic()
        while q and now - q[0] > 3600: q.popleft()
        if len(q) >= citizen_limit:
            raise HTTPException(429, "too many reports from this address; try again later")
        q.append(now)
        rec = {"id": b.get("id") or "rep_" + os.urandom(8).hex(), "asset_id": b.get("asset_id"), "kind": "citizen_report",
               "client_ts": store.clock().strftime("%Y-%m-%dT%H:%M:%SZ"),
               "payload": {k: b[k] for k in ("note", "contact") if k in b}}
        out = store.append(rec, citizen=True)
        return {"id": out["id"], "seq": out["seq"]}

    # ---- public, read-only
    @app.get("/api/health")
    def health(): return {"status": "ok", "version": __version__}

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

    @app.get("/api/export")
    def export(): return store.export()

    @app.get("/api/audit")
    def audit(): return verifier.audit(store.export())

    @app.get("/api/qr/{aid}.svg")
    def qr(aid: str, request: Request):
        if not store.asset(aid): raise HTTPException(404, "unknown asset")
        base = str(request.base_url).rstrip("/")
        svg = segno.make(f"{base}/inspector.html#/a/{aid}", error="m").svg_inline(scale=6, border=2)
        return Response(svg, media_type="image/svg+xml")

    @app.get("/", include_in_schema=False)
    def home(): return FileResponse(os.path.join(STATIC, "index.html"))

    app.mount("/", StaticFiles(directory=STATIC), name="static")
    return app


def get_app():  # uvicorn sakshi.app:get_app --factory
    return create_app()
