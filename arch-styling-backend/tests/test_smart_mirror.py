"""Smart Mirror tracing (client request, November 2026): /strokes carries
what the app needs for the two-step SHAPE / FILL flow with live green / red
feedback: segments, checkpoints, hair_strokes, mm_per_ew, max_tail_s_ew, and
the tolerance band in /v1/config.
Scan-based tests need a face photo: set ARCH_TEST_PHOTO=path/to/face.jpg."""
import uuid

import numpy as np
import pytest
from fastapi.testclient import TestClient

from app.core import db
from app.main import app
from app.services import tracing_service as T
from app.services.scan_service import load_scan_assets
from app.vision.landmarks import eye_width
from tests.test_final import PHOTO, member

c = TestClient(app)
PW = "a-good-password"
needs_photo = pytest.mark.skipif(not PHOTO, reason="set ARCH_TEST_PHOTO to a face photo")


def test_config_has_tracing_tolerance():
    t = c.get("/v1/config").json()["tracing_tolerance"]
    assert t == {"green_mm": 1.5, "red_mm": 2.5, "hold_ms": 200}


def test_segment_ids_follow_drawing_order():
    assert [T.segment_of(u, "top") for u in (0.0, 0.13, 0.5, 0.99, 1.0)] == [0, 1, 4, 7, 7]
    assert [T.segment_of(u, "bottom") for u in (1.0, 0.99, 0.5, 0.13, 0.0)] == [8, 8, 11, 14, 15]


def test_mm_per_ew_from_iris_and_fallback():
    lm = np.zeros((478, 3))
    lm[133, :2], lm[33, :2] = (100, 0), (0, 0)                  # eye width 100 px
    for i, (x, y) in zip((469, 470, 471, 472), ((70, 0), (50, 20), (30, 0), (50, -20))):
        lm[i, :2] = (x, y)                                      # iris 40 px across
    mm, src = T.mm_per_ew(lm, "right", 100.0)
    assert src == "iris" and abs(mm - 11.7 / 0.4) < 0.01         # 29.25 mm per eye width
    assert T.mm_per_ew(lm[:468], "right", 100.0) == (T.TYPICAL_EYE_MM, "typical_eye_width")


def _strokes(mode, style, finish):
    e = f"sm-{uuid.uuid4().hex[:8]}@example.com"
    h = {"Authorization": "Bearer " + c.post("/v1/auth/register", json={
        "name": "Mary", "email": e, "password": PW, "confirm_password": PW}).json()["access_token"]}
    member(h)
    c.post("/v1/consent", json={"type": "face_scan"}, headers=h)
    with open(PHOTO, "rb") as f:
        sid = c.post("/v1/scans", files={"photo": ("f.jpg", f, "image/jpeg")}, headers=h).json()["scan_id"]
    s = c.post("/v1/tracing/sessions", headers=h, json={"scan_id": sid, "style": style, "mode": mode,
                                                         "finish": finish, "intensity": "defined"}).json()
    r = c.get(f"/v1/tracing/sessions/{s['session']['id']}/strokes", headers=h)
    assert r.status_code == 200, r.text
    return r.json(), sid


@needs_photo
@pytest.mark.parametrize("mode,style,finish", [("reshape", "bold", "full"), ("refine", "arch", "ombre")])
def test_strokes_smart_mirror_fields(mode, style, finish):
    j, sid = _strokes(mode, style, finish)
    _, lm, _ = load_scan_assets(db.get("scans", sid))
    assert j["tracing_tolerance"]["green_mm"] < j["tracing_tolerance"]["red_mm"]
    assert [s["id"] for s in j["steps"]] == ["shape", "fill"]
    for side in ("right", "left"):
        b = j["brows"][side]
        ew = eye_width(lm, side)
        # segments: 16 per brow, every outline point names one, in drawing order
        assert [s["id"] for s in b["segments"]] == list(range(16))
        segs = [p["segment"] for p in b["outline"]]
        assert set(segs) == set(range(16)) and segs == sorted(segs)
        assert all("segment" in p for p in j["strokes"])
        # checkpoints: head, arch start, peak, tail, in order along the brow
        cp = b["checkpoints"]
        assert [q["order"] for q in cp] == [1, 2, 3, 4]
        assert [q["name"] for q in cp] == ["head", "arch_start", "peak", "tail"]
        assert cp[0]["s_ew"] < cp[1]["s_ew"] < cp[2]["s_ew"] < cp[3]["s_ew"]
        assert cp[2]["n_ew"] >= max(q["n_ew"] for q in b["outline"] if q["edge"] == "top") - 0.01
        # hair strokes: head to tail, every point inside the outline
        hs = b["hair_strokes"]
        assert len(hs) >= 10 and [x["order"] for x in hs] == list(range(1, len(hs) + 1))
        assert [x["u"] for x in hs] == sorted(x["u"] for x in hs)
        top = [(q["s_ew"], q["n_ew"]) for q in b["outline"] if q["edge"] == "top"]
        bot = sorted((q["s_ew"], q["n_ew"]) for q in b["outline"] if q["edge"] == "bottom")
        for x in hs:
            assert len(x["points"]) == 4 and x["length_ew"] > 0 and x["zone"] in ("head", "body", "tail")
            assert x["opacity"] == 1.0 if finish == "full" else 0.17 < x["opacity"] <= 1.0
            for q in x["points"]:
                t = np.interp(q["s_ew"], [a for a, _ in top], [n for _, n in top])
                bb = np.interp(q["s_ew"], [a for a, _ in bot], [n for _, n in bot])
                assert bb - 0.02 <= q["n_ew"] <= t + 0.02, (side, x["order"], q)
        # millimetre scale from the iris: an adult eye is roughly 22-36 mm wide
        assert b["mm_source"] in ("iris", "typical_eye_width") and 22 <= b["mm_per_ew"] <= 36
        # the tail never runs past the face limit
        assert b["max_tail_s_ew"] is not None
        assert max(q["s_ew"] for q in b["outline"]) <= b["max_tail_s_ew"] + 0.002
        assert abs(cp[3]["s_ew"] * ew - max(q["s_ew"] for q in b["outline"]) * ew) < 0.01 * ew


# ------------------------------------------------- 74 Make it yours (demo, Dec 2026)

def _session(mode="reshape", style="bold", finish="full"):
    e = f"pl-{uuid.uuid4().hex[:8]}@example.com"
    h = {"Authorization": "Bearer " + c.post("/v1/auth/register", json={
        "name": "Mary", "email": e, "password": PW, "confirm_password": PW}).json()["access_token"]}
    member(h)
    c.post("/v1/consent", json={"type": "face_scan"}, headers=h)
    with open(PHOTO, "rb") as f:
        sid = c.post("/v1/scans", files={"photo": ("f.jpg", f, "image/jpeg")}, headers=h).json()["scan_id"]
    ts = c.post("/v1/tracing/sessions", headers=h, json={"scan_id": sid, "style": style, "mode": mode,
                                                          "finish": finish, "intensity": "defined"}).json()
    return h, ts["session"]["id"]


def _extent(b):
    ss = [p["s_ew"] for p in b["outline"]]
    th = sum(q["thickness"] for q in b["centre_line"])
    return min(ss), max(ss), th


@needs_photo
def test_placement_controls_change_one_brow_and_respect_the_face():
    h, ts = _session()
    base = c.get(f"/v1/tracing/sessions/{ts}/strokes", headers=h).json()
    assert set(base["placement_controls"]) == {"start_ew", "length", "thickness"}
    assert base["brows"]["left"]["placement"] == {"start_ew": 0.0, "length": 1.0, "thickness": 1.0}
    r = c.put(f"/v1/tracing/sessions/{ts}/placement", headers=h,
              json={"brow": "left", "thickness": 1.3, "start_ew": 0.06, "length": 9})   # length clamped
    assert r.status_code == 200, r.text
    j = r.json()
    assert j["brows"]["left"]["placement"] == {"start_ew": 0.06, "length": 1.15, "thickness": 1.3}
    assert j["brows"]["right"] == base["brows"]["right"]                       # other brow untouched
    h0, t0, th0 = _extent(base["brows"]["left"])
    h1, t1, th1 = _extent(j["brows"]["left"])
    assert h1 > h0 + 0.04 and th1 > th0 * 1.2
    assert t1 <= j["brows"]["left"]["max_tail_s_ew"] + 0.002                   # never past her face
    # the same guide comes back on a later GET; RESET PLACEMENT restores it
    assert c.get(f"/v1/tracing/sessions/{ts}/strokes", headers=h).json()["brows"]["left"] == j["brows"]["left"]
    back = c.put(f"/v1/tracing/sessions/{ts}/placement", headers=h, json={"brow": "both", "reset": True}).json()
    assert back["brows"]["left"]["outline"] == base["brows"]["left"]["outline"]
    # the second brow can be edited too
    rr = c.put(f"/v1/tracing/sessions/{ts}/placement", headers=h, json={"brow": "right", "thickness": 0.7}).json()
    assert _extent(rr["brows"]["right"])[2] < _extent(base["brows"]["right"])[2] * 0.8
    assert c.put(f"/v1/tracing/sessions/{ts}/placement", headers=h, json={"brow": "middle"}).status_code == 422


@needs_photo
def test_placement_refused_after_the_session_ends():
    h, ts = _session()
    c.post(f"/v1/tracing/sessions/{ts}/leave", headers=h)
    r = c.put(f"/v1/tracing/sessions/{ts}/placement", headers=h, json={"brow": "left", "length": 1.1})
    assert r.status_code == 409 and r.json()["code"] == "SESSION_CLOSED"
