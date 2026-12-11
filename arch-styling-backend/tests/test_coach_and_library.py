"""Client feedback after the demo (9-10 Dec 2026).

Styling:
- 29 tiles and preview switch to the client's images for her skin tone;
  each tile shows the whole brow plus a sliver of lid and lash line;
- the preview is recoloured to the brow colour she picks;
- the try-on on her face uses the client's photographed brow hair, warped
  onto her placed brow (more realistic than drawn strokes).

Tracing ("AR-Guided Brow Tracing - Interactive Brow Shaping Coach"):
- her strokes are scored per point: on the line / in between / off the line;
- SHAPE and FILL per brow, accuracy score, Retry (reset), result with
  Before / After; stabilisation and photo mode in /strokes.

Library tests need the imported library (tools/import_library.py);
face tests need ARCH_TEST_PHOTO."""
import os
import uuid

import cv2
import numpy as np
import pytest
from fastapi.testclient import TestClient

from app import config
from app.main import app
from app.services import trace_score as TS

c = TestClient(app)
PW = "a-good-password"
PHOTO = os.getenv("ARCH_TEST_PHOTO")
HAS_LIBRARY = (config.LIBRARY_DIR / "v1" / "full" / "medium").exists()
needs_photo = pytest.mark.skipif(not PHOTO, reason="set ARCH_TEST_PHOTO to a face photo")
needs_library = pytest.mark.skipif(not HAS_LIBRARY, reason="run tools/import_library.py first")


def _account():
    e = f"cl-{uuid.uuid4().hex[:8]}@example.com"
    return {"Authorization": "Bearer " + c.post("/v1/auth/register", json={
        "name": "Mary", "email": e, "password": PW, "confirm_password": PW}).json()["access_token"]}


# ------------------------------------------------------------- 29 by skin tone

@needs_library
def test_styles_switch_to_her_skin_tone_images():
    h = _account()
    fair = c.get("/v1/styles", params={"tone": "fair"}, headers=h).json()
    med = c.get("/v1/styles", params={"tone": "medium"}, headers=h).json()
    assert fair["tone"] == "fair" and fair["tone_from"] == "request"
    for a, b in zip(fair["styles"], med["styles"]):
        assert a["tile"]["url"] and a["tile"]["url"] != b["tile"]["url"]
        assert "/fair/" in a["tile"]["url"] and "/medium/" in b["tile"]["url"]
        assert "/fair/" in a["preview"]["url"]
    # her profile tone is used when none is asked for
    c.put("/v1/onboarding/skin-tone-goal", json={"skin_tone": "rich", "brow_goal": "both"}, headers=h)
    mine = c.get("/v1/styles", headers=h).json()
    assert mine["tone"] == "rich" and mine["tone_from"] == "brow_profile"


@needs_library
def test_tile_is_the_whole_brow_with_a_sliver_of_lid():
    from app.rendering import library_brow as LB
    j = c.get("/v1/styles", params={"tone": "medium"}, headers=_account()).json()
    arch = next(s for s in j["styles"] if s["id"] == "arch")
    r = c.get(arch["tile"]["url"].split("8000", 1)[-1])
    assert r.status_code == 200 and r.headers["content-type"] == "image/webp"
    im = cv2.imdecode(np.frombuffer(r.content, np.uint8), cv2.IMREAD_COLOR)
    assert abs(im.shape[1] / im.shape[0] - 1.6) < 0.05
    t = LB.texture(LB.library_path("full", "medium", "arch", "defined"))
    x0, y0, x1, y1 = (np.array(arch["tile"]["crop"]) * t["size"])
    assert x0 <= t["x_head"] and x1 >= t["x_tail"]                          # the whole brow
    assert y0 <= float(np.min(t["top"])) and y1 > float(np.max(t["bottom"]))  # plus lid below it
    assert y1 < t["lash_y"] + 0.05 * t["size"]                               # not the whole eye


@needs_library
def test_preview_ombre_rules_and_recolour():
    h = _account()
    j = c.get("/v1/styles", params={"tone": "tan", "finish": "ombre", "colour": "chestnut"}, headers=h).json()
    by = {s["id"]: s for s in j["styles"]}
    assert by["arch"]["preview"]["finish"] == "ombre" and by["arch"]["supports_ombre"]
    assert by["straight"]["preview"]["finish"] == "full" and not by["straight"]["supports_ombre"]
    assert by["micro"]["preview"]["finish"] == "full"
    p = by["arch"]["preview"]
    assert p["recoloured"] and "colour=chestnut" in p["url"]
    r = c.get(p["url"].split("8000", 1)[-1])
    assert r.status_code == 200 and r.headers["content-type"] == "image/webp"
    dark = c.get("/v1/styles", params={"tone": "tan"}, headers=h).json()["styles"][0]["preview"]
    assert dark["colour"] == "dark_brown" and not dark["recoloured"]           # the library's own colour
    assert c.get("/library/../arch.db").status_code == 404
    assert c.get("/library/_tiles/x.webp").status_code == 404


@needs_library
def test_every_library_image_yields_a_brow():
    from app.rendering import library_brow as LB
    from app.services import library_service as L
    items, src = L.manifest()
    assert src == "client" and len(items) == 252
    for k in list(items)[::9]:
        t = LB.texture(LB.library_path(*k))
        assert 0.45 < (t["x_tail"] - t["x_head"]) / t["size"] < 0.95, k
        assert float(np.max(t["bottom"])) < 0.6 * t["size"], k                # above the eye
        assert t["alpha"].max() > 0.5                   # Understated is lighter by design


# ------------------------------------------------------------- realistic try-on

@needs_photo
@needs_library
def test_try_on_uses_the_photographed_hair():
    from app.catalogue import content as C
    from app.catalogue.measurements import load_measurements
    from app.rendering.brow_renderer import BrowRenderer
    from app.vision.landmarks import detect
    M = load_measurements()
    img = cv2.imread(PHOTO)
    lm = detect(img)[0].astype(np.float64)
    r = BrowRenderer()
    out, _ = r.render(img, lm, M.style("arch"), M.peak_pct("arch", "oval"), M.plateau("arch", "oval"),
                      C.COLOUR_BY_ID["dark_brown"]["hex"], "defined", "reshape", hair="photo")
    assert r.hair_source == "photo" and out.shape == img.shape
    assert np.abs(out.astype(int) - img.astype(int)).mean() > 0.5
    r2 = BrowRenderer()
    r2.render(img, lm, M.style("arch"), M.peak_pct("arch", "oval"), M.plateau("arch", "oval"),
              C.COLOUR_BY_ID["dark_brown"]["hex"], "defined", "reshape", hair="procedural")
    assert r2.hair_source == "procedural"


# ------------------------------------------------------------- scoring (pure)

def _ring():
    u = np.linspace(0, 1, 32)
    top = [{"s_ew": float(x), "n_ew": 0.3 + 0.1 * np.sin(np.pi * x), "segment": min(7, int(x * 8))} for x in u]
    bot = [{"s_ew": float(x), "n_ew": 0.1, "segment": 8 + min(7, int((1 - x) * 8))} for x in u[::-1]]
    return top + bot


TOL = {"green_mm": 1.5, "red_mm": 2.5, "hold_ms": 200}


def test_score_on_between_off():
    ring, mm = _ring(), 30.0                                   # 1 ew = 30 mm
    on = [[q["s_ew"], q["n_ew"]] for q in ring]
    r = TS.score("shape", [on], ring, mm, TOL)
    assert r["accuracy"] >= 98 and r["strokes"][0]["off_line"] == 0
    mid = [[q["s_ew"], q["n_ew"] + 2.0 / mm] for q in ring[:32]]   # 2 mm above the top edge
    st = TS.score("shape", [mid], ring, mm, TOL)["strokes"][0]
    assert st["in_between"] > 0.8 * st["points"]
    far = [[q["s_ew"], q["n_ew"] + 4.0 / mm] for q in ring[:32]]    # 4 mm above
    r = TS.score("shape", [far], ring, mm, TOL)
    assert r["strokes"][0]["off_line"] > 0.9 * r["strokes"][0]["points"] and r["accuracy"] < 20
    half = [[q["s_ew"], q["n_ew"]] for q in ring[:32]]             # only the top edge, perfectly
    r = TS.score("shape", [half], ring, mm, TOL)
    assert r["precision"] == 100.0 and 35 < r["coverage"] < 65 and r["accuracy"] < 80
    assert TS.segment_coverage([half], ring, mm, TOL) == list(range(8))


def test_fill_score_counts_inside_and_coverage():
    ring, mm = _ring(), 30.0
    rows = [[[x, n] for x in np.linspace(0.02, 0.98, 60)] for n in np.linspace(0.12, 0.30, 7)]
    r = TS.score("fill", rows, ring, mm, TOL)
    assert r["precision"] == 100.0 and r["coverage"] > 85
    outside = [[[x, 0.8] for x in np.linspace(0, 1, 40)]]
    assert TS.score("fill", outside, ring, mm, TOL)["accuracy"] == 0


def test_photo_points_map_to_eye_widths():
    ring = _ring()
    for q in ring:                                              # any affine photo placement
        q["x"], q["y"] = 0.4 + 0.2 * q["s_ew"] - 0.03 * q["n_ew"], 0.3 - 0.2 * q["n_ew"] + 0.01 * q["s_ew"]
    ew = TS.photo_to_ew([[q["x"], q["y"]] for q in ring], ring)
    assert np.allclose(ew, [[q["s_ew"], q["n_ew"]] for q in ring], atol=1e-6)


# ------------------------------------------------------------- tracing API

def _session(h):
    from tests.test_final import member
    member(h)
    c.post("/v1/consent", json={"type": "face_scan"}, headers=h)
    with open(PHOTO, "rb") as f:
        sid = c.post("/v1/scans", files={"photo": ("f.jpg", f, "image/jpeg")}, headers=h).json()["scan_id"]
    return c.post("/v1/tracing/sessions", headers=h, json={
        "scan_id": sid, "style": "arch", "mode": "reshape", "finish": "full", "intensity": "defined",
        "colour": "dark_brown"}).json()["session"]["id"]


@needs_photo
def test_copybook_flow_score_retry_result():
    h = _account()
    ts = _session(h)
    g = c.get(f"/v1/tracing/sessions/{ts}/strokes", headers=h).json()
    assert g["ui"]["start_brow"] == "left" and [p["label"] for p in g["ui"]["progress"]] == ["1 SHAPE", "2 FILL"]
    assert g["ui"]["toolbar"] == ["draw", "erase", "undo", "reset", "done"]
    assert g["feedback"]["on_line"]["max_mm"] == 1.5 and g["feedback"]["off_line"]["min_mm"] == 2.5
    assert g["stabilisation"]["filter"]["type"] == "one_euro" and g["photo"]["url"]
    o = g["brows"]["left"]["outline"]
    # 1 SHAPE: traced on the line, one stroke at a time (pen-up)
    for part in (o[:32], o[32:]):
        r = c.post(f"/v1/tracing/sessions/{ts}/attempts", headers=h, json={
            "brow": "left", "step": "shape", "strokes": [[{"s_ew": q["s_ew"], "n_ew": q["n_ew"]} for q in part]]})
        assert r.status_code == 200, r.text
    assert r.json()["score"]["accuracy"] >= 95 and len(r.json()["score"]["traced_segments"]) == 16
    # photo mode for the right brow, drawn off the line
    ph = [[{"x": q["x"], "y": q["y"] - 0.03} for q in g["brows"]["right"]["outline"]]]
    r = c.post(f"/v1/tracing/sessions/{ts}/attempts", headers=h,
               json={"brow": "right", "step": "shape", "space": "photo", "strokes": ph}).json()
    assert r["strokes"][0]["off_line"] > 0 and r["score"]["accuracy"] < 60
    res = c.get(f"/v1/tracing/sessions/{ts}/result", headers=h).json()
    assert res["label"].endswith("% Accurate") and res["before"]["face"] and res["after"]["face"]
    assert res["traced"] and set(res["accuracy"]["brows"]) == {"left", "right"}
    # RESET the right brow, redraw it on the line: the score goes up
    c.delete(f"/v1/tracing/sessions/{ts}/attempts", params={"brow": "right"}, headers=h)
    ok = [[{"x": q["x"], "y": q["y"]} for q in g["brows"]["right"]["outline"]]]
    c.post(f"/v1/tracing/sessions/{ts}/attempts", headers=h,
           json={"brow": "right", "step": "shape", "space": "photo", "strokes": ok})
    better = c.get(f"/v1/tracing/sessions/{ts}/result", headers=h).json()["accuracy"]["accuracy"]
    assert better > res["accuracy"]["accuracy"]
    # FINISH and SAVE keep the score on the look
    c.patch(f"/v1/tracing/sessions/{ts}", json={"stage": "75-10"}, headers=h)
    done = c.post(f"/v1/tracing/sessions/{ts}/complete", headers=h).json()
    assert done["accuracy"]["accuracy"] == better
    look = c.post(f"/v1/tracing/sessions/{ts}/save", json={}, headers=h).json()["look"]
    assert look["tracing"]["accuracy"] == better
    # RETRY on a closed session is refused; bad input is 422
    assert c.delete(f"/v1/tracing/sessions/{ts}/attempts", headers=h).status_code == 409


@needs_photo
def test_attempt_validation():
    h = _account()
    ts = _session(h)
    bad = c.post(f"/v1/tracing/sessions/{ts}/attempts", headers=h,
                 json={"brow": "left", "step": "shape", "strokes": [[{"a": 1}]]})
    assert bad.status_code == 422
    assert c.post(f"/v1/tracing/sessions/{ts}/attempts", headers=h,
                  json={"brow": "middle", "step": "shape", "strokes": []}).status_code == 422


def test_config_has_feedback_colours():
    f = c.get("/v1/config").json()["tracing_feedback"]
    assert f["on_line"]["colour"] and f["in_between"]["colour"] == "pencil" and f["off_line"]["min_mm"] == 2.5


# ------------------------------------------------- build 11 feedback (11 Dec)

def test_library_is_tracked_in_the_repo_so_git_pull_deploys_it():
    """On 8010 / 8011 the images sat in git-ignored data/ and never arrived."""
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    assert config.LIBRARY_DIR.resolve() == (config.ROOT / "library").resolve() or os.getenv("ARCH_LIBRARY_DIR")
    tracked = os.popen(f'git -C "{root}" ls-files library').read().split()
    assert len([p for p in tracked if p.endswith(".webp")]) == 504
    assert not str(config.LIBRARY_CACHE_DIR).startswith(str(config.LIBRARY_DIR))


@needs_library
def test_config_reports_library_status_and_preview_needs_no_colour():
    lib = c.get("/v1/config").json()["library"]
    assert lib == {"source": "client", "expected": 504, "present": 504, "ok": True, "cdn": False}
    r = c.get("/v1/styles", params={"tone": "deep", "finish": "full"}).json()   # guest, no colour
    for s in r["styles"]:
        assert s["tile"]["url"].endswith(f"/library/tiles/v1/full/deep/{s['id']}.webp")
        assert s["preview"]["url"] and s["preview"]["url"].endswith("_1254.webp")
    assert c.get("/library/tiles/v1/full/deep/arch.webp").headers["content-type"] == "image/webp"


def test_missing_library_gives_nulls_never_404_urls(monkeypatch, tmp_path):
    from app.services import library_service as LS
    monkeypatch.setattr(config, "LIBRARY_DIR", tmp_path)
    assert LS.status()["ok"] is False and LS.status()["present"] == 0
    for colour in (None, "chestnut"):
        assert LS.preview("deep", "arch", "defined", "full", colour) is None
    assert LS.tile("deep", "arch")["url"] is None


def test_stabilisation_v2_locks_while_drawing():
    from app.services import tracing_service as T
    st = T.STABILISATION
    assert st["version"] == 2 and st["lock_while_drawing"]["enabled"]
    assert st["anchor_landmarks"]["scale_and_angle_from"]["landmarks"] == [33, 263]
    assert st["dead_zone"]["move_ew"] >= 0.04 and st["dead_zone"]["ease_ms"] == 150
    assert st["reject_jumps"]["max_step_ew"] > st["dead_zone"]["move_ew"]
