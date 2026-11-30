import os, sys
from datetime import datetime, timedelta, timezone
import pytest
from fastapi.testclient import TestClient
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
from sakshi.app import create_app
from sakshi.devsim import DeviceSim

ADMIN = {"X-Admin-Token": "test-admin"}


class Clock:
    def __init__(self): self.t = datetime(2026, 11, 29, 10, 0, 0, tzinfo=timezone.utc)
    def __call__(self): return self.t
    def advance(self, **kw): self.t += timedelta(**kw)
    def iso(self, **kw): return (self.t + timedelta(**kw)).strftime("%Y-%m-%dT%H:%M:%SZ")


@pytest.fixture
def clock(): return Clock()


@pytest.fixture
def env(tmp_path, clock):
    app = create_app(str(tmp_path), "test-admin", clock, citizen_limit=3)
    c = TestClient(app)
    c.post("/api/assets", headers=ADMIN, json={"id": "RD-0001", "type": "road", "name": "MG Road km 4", "ward": "W12", "lat_e6": 22719600, "lon_e6": 75857700})
    c.post("/api/assets", headers=ADMIN, json={"id": "WP-0007", "type": "water_point", "name": "Hand pump, Ward 3", "lat_e6": 22724000, "lon_e6": 75860000})
    def enrol(role="inspector", name="dev"):
        code = c.post("/api/enrol-codes", headers=ADMIN, json={"role": role}).json()["code"]
        d = DeviceSim(name)
        r = c.post("/api/devices/enrol", json={"code": code, "name": name, "public_key": d.jwk})
        assert r.status_code == 201, r.text
        d.device_id = r.json()["device_id"]
        return d
    c.enrol = enrol
    c.store = app.state.store
    return c
