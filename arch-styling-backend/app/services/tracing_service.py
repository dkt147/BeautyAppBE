"""Tracing sessions and hand-drawn guides (M9): screens 36a, 73 to 77,
45 to 49b.

Live tracing runs on the device. The backend records the session (type,
stage reached, events), applies the gate when it starts, and saves the
result:
  * Reshape mine -> SCULPT (75-01 .. 75-10), Refine mine -> REFINE (76-01 ..
    76-10). The type is fixed when the session starts.
  * 77: if she saved the look on 37 first, the trace attaches to that look;
    otherwise SAVE LOOK creates a new look, which is TRACED.
  * A saved hand-drawn guide (49a, 49b) is a look tagged TRACED.
"""
import json
import time
from datetime import datetime

from app import config
from app.catalogue import content as C
from app.catalogue.measurements import load_measurements
from app.core import db
from app.core.errors import ApiError
from app.services import looks_service as LS

TYPES = {"reshape": "sculpt", "refine": "refine"}
STAGE_PREFIX = {"sculpt": "75", "refine": "76"}
STAGE_NAMES = ["Session begins", "First strokes", "Partway", "Stroke drift", "Correction resolved",
               "Zone change", "One brow complete", "Second-brow transition", "Paused · zoomed section",
               "Both brows complete"]
EVENTS = {"interrupted", "resumed", "light_low", "tracking_lost", "hand_occlusion", "recovered",
          "landscape", "portrait", "tracking_failed", "paused"}
MAX_EVENTS = 200


def stages(ttype):
    p = STAGE_PREFIX[ttype]
    return [{"id": f"{p}-{i:02d}", "name": f"{ttype.upper()} · {n}"} for i, n in enumerate(STAGE_NAMES, 1)]


def _get(user, sid):
    s = db.get("tracing_sessions", sid)
    if not s or s["user_id"] != user.id:
        raise ApiError("NOT_FOUND", "Tracing session not found.", 404)
    return s


def _save(s):
    db.put("tracing_sessions", s["id"], s["user_id"], s)
    return s


def _public(s):
    out = {k: v for k, v in s.items() if k not in ("events", "attempts", "placement_guide_cache")}
    out["event_count"] = len(s.get("events", []))
    out["attempts"] = {b: {st: a.get("score") for st, a in steps.items()}
                       for b, steps in (s.get("attempts") or {}).items()}
    return out


def start(user, recipe: dict, look_id=None, scan=None) -> dict:
    """36a BEGIN. recipe = style, colour, intensity, mode, finish."""
    ttype = TYPES[recipe["mode"]]
    now = time.time()
    sid = db.new_id("trc")
    st = load_measurements().style(recipe["style"])
    s = {"id": sid, "user_id": user.id, "look_id": look_id, "scan_id": scan["id"] if scan else None,
         "type": ttype, "status": "active", "last_stage": None, "stages_reached": [],
         "recipe": recipe, "started_at": now, "ended_at": None, "events": []}
    _save(s)
    return {"session": _public(s), "stages": stages(ttype), "next_screen": "73",
            "you_will_need": [f"A brow pencil in {C.colour_label(recipe['colour'])}",
                              "Good light on your face", "Your phone held steady"],
            "style_measurements": {"length_ew": st.length_ew, "peak_type": st.peak_type,
                                   "peak_position_pct": load_measurements().peak_pct(
                                       recipe["style"], scan["face_shape"]["id"] if scan else None),
                                   "peak_height_ew": st.peak_height_ew,
                                   "thickness_head_ew": st.thickness_head_ew,
                                   "thickness_body_ew": st.thickness_body_ew,
                                   "thickness_tail_ew": st.thickness_tail_ew,
                                   "tail_vs_head_offset_ew": st.tail_offset_ew}}


# ------------------------------------------------ guide line (client review 19 Nov)

GUIDE_POINTS_PER_EDGE = 32
# A guide point counts as an add zone when it lies outside her natural brow
# (from her scan) by more than this, in eye widths (BACKEND_FIXES item 26).
ADD_ZONE_TOL_EW = 0.03
CENTRE_POINTS = 24
# Smart Mirror (client request, November 2026): green / red on the stretch of
# line nearest the pencil tip. Each edge is cut into this many segments.
SEGMENTS_PER_EDGE = 8
# 2 FILL: hair-stroke guides drawn one at a time inside the locked outline.
HAIR_GUIDES = 14
# Millimetre scale from the iris: the visible iris is about 11.7 mm across in
# adults, the steadiest size reference on a face. If the iris looks wrong on
# the scan, fall back to a typical adult eye width (inner to outer corner).
IRIS_MM = 11.7
TYPICAL_EYE_MM = 30.0
IRIS_RING = {"right": (469, 470, 471, 472), "left": (474, 475, 476, 477)}


def mm_per_ew(lm, side, ew):
    """Millimetres in one eye width for this side, and where it came from."""
    import numpy as np
    lm = np.asarray(lm, np.float64)
    if lm.shape[0] >= 478 and ew > 0:
        a, b, c, d = (lm[i, :2] for i in IRIS_RING[side])
        diam = 0.5 * (np.linalg.norm(a - c) + np.linalg.norm(b - d))
        ratio = diam / ew                      # adults: about 0.35 to 0.45
        if 0.25 <= ratio <= 0.60:
            return round(IRIS_MM / ratio, 2), "iris"
    return TYPICAL_EYE_MM, "typical_eye_width"


def segment_of(u: float, edge: str) -> int:
    """Segment id in drawing order: top head->tail 0..7, bottom tail->head 8..15."""
    k = min(int(u * SEGMENTS_PER_EDGE), SEGMENTS_PER_EDGE - 1)
    return k if edge == "top" else 2 * SEGMENTS_PER_EDGE - 1 - k


def _smooth(x):
    x = min(max(x, 0.0), 1.0)
    return x * x * (3.0 - 2.0 * x)


def _hair_guides(g, nat, tol):
    """Hair-stroke guide lines inside the placed outline, head to tail, with
    the growth pattern the try-on render uses: near upright at the head,
    angled up and out in the body, lying along the brow at the tail. Each
    stroke is walked from its root and stops at the outline."""
    import numpy as np
    u_s, s_s, top_s, bot_s = g["u"], g["s"], g["top"], g["bottom"]
    centre = 0.5 * (top_s + bot_s)
    tangent = np.arctan2(np.gradient(centre), np.gradient(s_s))
    out = []
    for u in np.linspace(0.04, 0.94, HAIR_GUIDES):
        u = float(u)
        sb = float(np.interp(u, u_s, s_s)); tb = float(np.interp(u, u_s, top_s))
        bb = float(np.interp(u, u_s, bot_s)); phi = float(np.interp(u, u_s, tangent))
        thick = tb - bb
        head = 1.0 - _smooth((u - 0.08) / 0.17)
        tail = _smooth((u - 0.72) / 0.15)
        ang = head * np.radians(82.0) + (1 - head) * (phi + np.radians(34.0))
        ang = (1 - tail) * ang + tail * (phi + np.radians(8.0))
        v0 = 0.15 + 0.15 * tail                                   # root height inside the brow
        max_len = max(1.5 * thick, 0.12 * g["L"]) if tail < 0.5 else 0.16 * g["L"]
        step = max_len / 40.0
        pts = [np.array([sb, bb + v0 * thick])]
        for i in range(40):
            a = ang + (phi - ang) * 0.25 * (i / 40.0)             # hairs curve gently toward the tail
            q = pts[-1] + step * np.array([np.cos(a), np.sin(a)])
            t_q, b_q = float(np.interp(q[0], s_s, top_s)), float(np.interp(q[0], s_s, bot_s))
            if not (s_s[0] <= q[0] <= s_s[-1]) or q[1] > t_q - 0.06 * thick or q[1] < b_q:
                break
            pts.append(q)
        if len(pts) < 4:
            continue
        idx = np.linspace(0, len(pts) - 1, 4).round().astype(int)
        local = [pts[i] for i in idx]
        rs, rn = float(local[0][0]), float(local[0][1])
        add = True if nat is None else bool(
            rs < nat.head_s - tol or rs > nat.tail_s + tol
            or rn > float(nat.top(rs)) + tol or rn < float(nat.bottom(rs)) - tol)
        d = local[-1] - local[0]
        out.append({"u": round(u, 3), "local": local,
                    "angle_deg": round(float(np.degrees(np.arctan2(d[1], d[0]))), 1),
                    "length": float(np.linalg.norm(d)), "add_zone": add,
                    "zone": "head" if u < 0.30 else ("body" if u < 0.70 else "tail")})
    return out


def _ombre_opacity(u: float) -> float:
    """The renderer's Ombre ramp (brow_renderer._ombre_ramp): soft at the
    head, full strength from 60% of the length to the tail."""
    from app.rendering.brow_renderer import OMBRE_HEAD
    x = min(max(u / 0.6, 0.0), 1.0)
    return round(OMBRE_HEAD + (1.0 - OMBRE_HEAD) * x * x * (3.0 - 2.0 * x), 3)


# 74 Make it yours: START POINT, LENGTH, THICKNESS per brow (demo feedback,
# Dec 2026: the controls did nothing). Stored on the session; /strokes applies them.
PLACEMENT_LIMITS = {"start_ew": (-0.15, 0.15, 0.03), "length": (0.85, 1.15, 0.03), "thickness": (0.70, 1.30, 0.05)}
PLACEMENT_DEFAULT = {"start_ew": 0.0, "length": 1.0, "thickness": 1.0}


def _clamp(name, v):
    lo, hi, _ = PLACEMENT_LIMITS[name]
    return round(min(max(float(v), lo), hi), 3)


def set_placement(user, sid, brow, start_ew=None, length=None, thickness=None, reset=False) -> dict:
    """PUT /v1/tracing/sessions/{id}/placement. brow: left, right or both."""
    s = _get(user, sid)
    if s["status"] != "active":
        raise ApiError("SESSION_CLOSED", "This tracing session has ended.", 409)
    sides = ("right", "left") if brow == "both" else (brow,)
    pl = s.setdefault("placement", {})
    for side in sides:
        cur = dict(PLACEMENT_DEFAULT) if reset else {**PLACEMENT_DEFAULT, **pl.get(side, {})}
        for name, v in (("start_ew", start_ew), ("length", length), ("thickness", thickness)):
            if v is not None:
                cur[name] = _clamp(name, v)
        pl[side] = cur
    _save(s)
    return guide_strokes(user, sid)


def _adjust(g, p, ew):
    """Apply her 74 adjustments to one placed brow (pixels, eye-line frame).
    Length never takes the tail past her face (max_tail_s)."""
    import numpy as np
    if not p or p == PLACEMENT_DEFAULT:
        return g
    g = dict(g)
    s = g["s"] + p["start_ew"] * ew
    s0 = float(s[0])
    s = s0 + (s - s0) * p["length"]
    lim = g.get("max_tail_s")
    if lim is not None and s[-1] > lim > s0 + 0.5 * ew:
        s = s0 + (s - s0) * (lim - s0) / (s[-1] - s0)
    mid = 0.5 * (g["top"] + g["bottom"])
    half = 0.5 * (g["top"] - g["bottom"]) * p["thickness"]
    g.update(s=s, top=mid + half, bottom=mid - half, L=float(s[-1] - s[0]))
    return g


def guide_strokes(user, sid) -> dict:
    """GET /v1/tracing/sessions/{id}/strokes: the line she traces, placed on
    her own face exactly as the try-on render places the look. The app draws
    it as a thin gold line, not a filled patch."""
    import numpy as np
    from app.rendering.brow_renderer import BrowRenderer
    from app.services.scan_service import load_scan_assets
    from app.vision.landmarks import eye_width

    s = _get(user, sid)
    scan = db.get("scans", s["scan_id"]) if s.get("scan_id") else None
    if not scan or scan.get("user_id") != user.id or not scan.get("natural"):
        raise ApiError("SCAN_REQUIRED", "Scan your face first, so the guide can sit on your brow.", 409)
    r = s["recipe"]
    M = load_measurements()
    face_shape = (scan.get("face_shape") or {}).get("id")
    image, lm, naturals = load_scan_assets(scan)
    h, w = image.shape[:2]
    geos = BrowRenderer().guide(image, lm, M.style(r["style"]), M.peak_pct(r["style"], face_shape),
                                M.plateau(r["style"], face_shape), r["mode"], naturals)
    ombre = r.get("finish") == "ombre"
    placement = {side: {**PLACEMENT_DEFAULT, **(s.get("placement") or {}).get(side, {})} for side in geos}

    def pick(n_pts, total):
        return np.unique(np.linspace(0, total - 1, n_pts).round().astype(int))

    strokes, brows = [], {}
    for side, g in geos.items():
        # One eye width for s_ew / n_ew, always: inner-to-outer corner distance
        # from the scan's own landmarks (EYE[side]: 133-33 right, 362-263 left),
        # the same corners as the frame origin (BACKEND_FIXES item 25c).
        ew = eye_width(lm, side)
        g = _adjust(g, placement[side], ew)
        idx = pick(GUIDE_POINTS_PER_EDGE, len(g["u"]))
        ring = list(idx) + list(idx[::-1])                        # top head->tail, then bottom tail->head
        edge = ["top"] * len(idx) + ["bottom"] * len(idx)
        nat = naturals.get(side)
        tol = ADD_ZONE_TOL_EW * ew
        outline = []
        for i, e in zip(ring, edge):
            n = g["top"][i] if e == "top" else g["bottom"][i]
            sv = float(g["s"][i])
            px = g["frame"].to_image(sv, n)
            # add zone: where the guide lies outside her natural brow, read from her scan
            if nat is None:
                kind = "extension"
            elif sv < nat.head_s - tol or sv > nat.tail_s + tol:
                kind = "extension"
            elif (e == "top" and n > float(nat.top(sv)) + tol) or (e == "bottom" and n < float(nat.bottom(sv)) - tol):
                kind = "fill"
            else:
                kind = None
            outline.append({"x": round(float(px[0]) / w, 4), "y": round(float(px[1]) / h, 4),
                            "u": round(float(g["u"][i]), 3), "edge": e,
                            "segment": segment_of(float(g["u"][i]), e),
                            "s_ew": round(sv / ew, 3), "n_ew": round(float(n) / ew, 3),
                            "add_zone": kind is not None, "_kind": kind})
        zones = []
        for k, p in enumerate(outline):                         # contiguous runs along each edge
            if not p["add_zone"]:
                continue
            z = zones[-1] if zones else None
            if z and z["edge"] == p["edge"] and z["_last"] == k - 1:
                z["u_from"], z["u_to"] = min(z["u_from"], p["u"]), max(z["u_to"], p["u"])
                z["kind"] = "extension" if "extension" in (z["kind"], p["_kind"]) else "fill"
                z["_last"] = k
            else:
                zones.append({"edge": p["edge"], "u_from": p["u"], "u_to": p["u"], "kind": p["_kind"], "_last": k})
        for z in zones:
            z.pop("_last")
        for p in outline:
            p.pop("_kind")
        centre = []
        for i in pick(CENTRE_POINTS, len(g["u"])):
            mid = 0.5 * (g["top"][i] + g["bottom"][i])
            px = g["frame"].to_image(g["s"][i], mid)
            u = float(g["u"][i])
            centre.append({"x": round(float(px[0]) / w, 4), "y": round(float(px[1]) / h, 4), "u": round(u, 3),
                           "thickness": round(float(g["top"][i] - g["bottom"][i]) / h, 4),
                           "opacity": _ombre_opacity(u) if ombre else 1.0})
        def pt(sv, nv, frame=g["frame"], ew=ew):
            q = frame.to_image(sv, nv)
            return {"x": round(float(q[0]) / w, 4), "y": round(float(q[1]) / h, 4),
                    "s_ew": round(float(sv) / ew, 3), "n_ew": round(float(nv) / ew, 3)}

        # 4 numbered points for the "whole outline" mini-map: head, arch start, peak, tail
        top_a, bot_a, u_a, s_a = g["top"], g["bottom"], g["u"], g["s"]
        ip = int(np.argmax(top_a))
        ia = int(np.argmin(np.abs(u_a - 0.5 * u_a[ip])))
        checkpoints = [
            {"order": 1, "name": "head", "u": 0.0, **pt(s_a[0], 0.5 * (top_a[0] + bot_a[0]))},
            {"order": 2, "name": "arch_start", "u": round(float(u_a[ia]), 3), **pt(s_a[ia], top_a[ia])},
            {"order": 3, "name": "peak", "u": round(float(u_a[ip]), 3), **pt(s_a[ip], top_a[ip])},
            {"order": 4, "name": "tail", "u": 1.0, **pt(s_a[-1], 0.5 * (top_a[-1] + bot_a[-1]))},
        ]
        hairs = []
        for n_h, hs in enumerate(_hair_guides(g, nat, tol), 1):
            hairs.append({"order": n_h, "u": hs["u"], "zone": hs["zone"], "angle_deg": hs["angle_deg"],
                          "length_ew": round(hs["length"] / ew, 3), "add_zone": hs["add_zone"],
                          "opacity": _ombre_opacity(hs["u"]) if ombre else 1.0,
                          "points": [pt(q[0], q[1]) for q in hs["local"]]})
        segments = sorted(({"id": segment_of((k + 0.5) / SEGMENTS_PER_EDGE, e), "edge": e,
                            "u_from": round(k / SEGMENTS_PER_EDGE, 3),
                            "u_to": round((k + 1) / SEGMENTS_PER_EDGE, 3)}
                           for e in ("top", "bottom") for k in range(SEGMENTS_PER_EDGE)),
                          key=lambda z: z["id"])
        mm, mm_src = mm_per_ew(lm, side, ew)
        limit = g.get("max_tail_s")
        brows[side] = {"outline": outline, "centre_line": centre, "zones": zones,
                       "segments": segments, "checkpoints": checkpoints, "hair_strokes": hairs,
                       "mm_per_ew": mm, "mm_source": mm_src,
                       "max_tail_s_ew": round(limit / ew, 3) if limit is not None else None,
                       "placement": placement[side]}
        strokes += [{"x": p["x"], "y": p["y"], "brow": side, "u": p["u"], "add_zone": p["add_zone"],
                     "segment": p["segment"]} for p in outline]
    return {
        "session_id": s["id"], "type": s["type"], "style": r["style"], "intensity": r.get("intensity"),
        "mode": r["mode"], "finish": r.get("finish") or "full", "scan_id": scan["id"],
        "image": {"width": w, "height": h},
        "coordinates": "x and y are fractions of her scan photo (0,0 top-left, 1,1 bottom-right). "
                       "s_ew and n_ew are the same points in that brow's eye-line frame, in eye widths "
                       "(origin the inner eye corner, s toward the outer corner, n up toward the brow), "
                       "for placing the guide on the live camera with the device's own landmarks.",
        "strokes": strokes,
        "brows": brows,
        "tracing_tolerance": config.TRACING_TOLERANCE,
        "feedback": feedback(),
        "stabilisation": STABILISATION,
        "photo": {"url": scan["image"]["url"], "width": w, "height": h,
                  "use": "Step 0 'photo': trace on this still photo of her (x, y are fractions of it). "
                         "Nothing moves, so it is the steady option and works without the camera."},
        "ui": UI,
        "placement_controls": {k: {"min": v[0], "max": v[1], "step": v[2], "default": PLACEMENT_DEFAULT[k]}
                               for k, v in PLACEMENT_LIMITS.items()},
        "steps": [{"id": "shape", "label": "1 SHAPE",
                   "draw": "brows.<side>.outline (REFINE: add_zone points only), green / red per segment"},
                  {"id": "fill", "label": "2 FILL",
                   "draw": "outline locked; brows.<side>.hair_strokes one at a time, in order"}],
        "render": {"guide": "thin gold line along each brow's outline; never a filled patch. "
                            "SCULPT (reshape): the whole outline. REFINE (refine): only outline points "
                            "with add_zone true (runs listed in brows.<side>.zones)",
                   "finish": "ombre: hair strokes along centre_line, opacity rising from head (u=0) to tail"
                             if ombre else "full: hair strokes at full opacity"},
    }


# ------------------------------------------- copybook tracing (client spec, Dec 2026)
# "AR-Guided Brow Tracing - Interactive Brow Shaping Coach": a thin gold
# dotted outline on each brow; she traces it (1 SHAPE), then fills it
# (2 FILL); green on the line, her pencil colour in between, red and heavier
# off the line; magnifier; Before / After with an accuracy score; Retry or Save.

def feedback():
    t = config.TRACING_TOLERANCE
    return {
        "on_line": {"max_mm": t["green_mm"], "colour": "#2FBF71", "label": "On the line",
                    "line": "same width as her stroke"},
        "in_between": {"min_mm": t["green_mm"], "max_mm": t["red_mm"], "colour": "pencil",
                       "label": "In between - colour holds",
                       "line": "her chosen brow colour; the colour already shown holds (no flicker)"},
        "off_line": {"min_mm": t["red_mm"], "colour": "#E5484D", "label": "Off the line",
                     "line": "heavier: 1.8x her stroke width"},
        "hold_ms": t["hold_ms"],
        "measure": "distance from the pencil point to the nearest point of the guide outline (SHAPE), "
                   "or to the inside of the outline (FILL), in mm via brows.<side>.mm_per_ew",
    }


# Client, demo 9 Dec and again on build 11 (11 Dec): "the line moves again and
# again while I draw". Build 11 is steady with a still face, but while the pencil
# hand is near the eye the eye-corner landmarks get pulled around, and one eye's
# width is a noisy scale. Version 2: lock the frame for as long as her hand is in
# front of her face, take scale and angle from both outer eye corners, ignore
# one-frame jumps, firmer filter and dead zone. See FRONTEND_TRACING_STYLING.md T1.
STABILISATION = {
    "version": 2,
    "anchor_landmarks": {"right": {"inner": 133, "outer": 33}, "left": {"inner": 362, "outer": 263},
                         "rotation_reference": [168, 6],
                         "scale_and_angle_from": {
                             "landmarks": [33, 263],
                             "rule": "at BEGIN TRACING, average 10 frames and fix k = (33-263 span) / (active eye "
                                     "width). After that, eye width = span / k and the angle = the span's angle",
                             "why": "the span is about 2.5x one eye's width, so its noise is about 2.5x smaller"},
                         "origin_from": "the active brow's own eye corners (midpoint)",
                         "why": "eye corners place the frame; the nose bridge steadies its angle. Never anchor on "
                                "brow landmarks (they move as she draws)."},
    "filter": {"type": "one_euro", "applied_to": "the frame (origin x, origin y, scale, angle), not to each point",
               "min_cutoff": 0.5, "beta": 0.003, "d_cutoff": 1.0},
    "dead_zone": {"move_ew": 0.04, "scale_pct": 3.0, "angle_deg": 2.0, "ease_ms": 150,
                  "rule": "keep the last frame until her face moves more than this; then ease to the new "
                          "frame over ease_ms"},
    "reject_jumps": {"max_step_ew": 0.20, "confirm_ms": 300,
                     "rule": "a new frame more than max_step_ew from the current one is a landmark glitch: "
                             "ignore it unless it lasts confirm_ms"},
    "lock_on_begin_tracing": True,
    "lock_while_drawing": {"enabled": True,
                           "when": ["a stroke is in progress (pencil / finger down)",
                                    "Hand Landmarker sees a hand inside her face box grown by 30%"],
                           "release_after_ms": 400,
                           "rule": "the frame does not change at all while locked. When released, update only "
                                   "if the dead zone is exceeded, in one ease"},
    "realign": {"move_ew": 0.15, "after_ms": 700, "hint": "Hold still - realigning",
                "rule": "if her face has moved more than move_ew from the locked frame for after_ms, show the "
                        "hint, then ease once to the new frame (even while locked)"},
    "freeze_when": ["hand over the brow (75e)", "PAUSE", "face lost (75c): hide, do not drift"],
    "strokes_live_in_face_space": "store every drawn point as (s_ew, n_ew) of the active brow, using the frame "
                                  "in force when it was drawn; redraw from the current frame each frame, so her "
                                  "lines stay on her brow when she moves",
    "photo_mode": "tracing on photo.url never moves at all",
    "server_tunable": "every number here comes from the server; read them from /strokes, never hard-code them",
}

UI = {
    "start_brow": "left",
    "brow_toggle": ["left", "right"],
    "move_to_next": "Move to Right",
    "progress": [{"id": "shape", "label": "1 SHAPE"}, {"id": "fill", "label": "2 FILL"}],
    "status_line": "{Left|Right} Brow Active",
    "toolbar": ["draw", "erase", "undo", "reset", "done"],
    "outline": {"style": "dotted", "colour": "#C9A84C", "width_pt": 1.5, "dash_pt": [2, 4]},
    "magnifier": {"shape": "circle", "position": "top", "diameter_pt": 120, "zoom": 2.5,
                  "follows": "the pencil point", "shows": "camera + guide + her strokes"},
    "final": {"compare": "before / after", "score": "accuracy label, e.g. '92% Accurate'",
              "actions": ["retry", "save"]},
}

ATTEMPT_STEPS = ("shape", "fill")


def _session_guide(user, s):
    """The guide for this session at its current placement (cached on the session)."""
    key = json.dumps(s.get("placement") or {}, sort_keys=True)
    cache = s.get("placement_guide_cache")
    if cache and cache.get("key") == key:
        return cache["guide"]
    g = guide_strokes(user, s["id"])
    small = {"brows": {side: {"outline": b["outline"], "mm_per_ew": b["mm_per_ew"]}
                       for side, b in g["brows"].items()}}
    s["placement_guide_cache"] = {"key": key, "guide": small}
    return small


def _points(raw, space, outline):
    from app.services import trace_score as TS
    strokes = []
    for st in raw:
        if not isinstance(st, list) or not st:
            continue
        if space == "photo":
            pts = [[float(q["x"]), float(q["y"])] if isinstance(q, dict) else [float(q[0]), float(q[1])] for q in st]
            strokes.append(TS.photo_to_ew(pts, outline).round(4).tolist())
        else:
            strokes.append([[float(q["s_ew"]), float(q["n_ew"])] if isinstance(q, dict) else
                            [float(q[0]), float(q[1])] for q in st])
    return strokes


def submit_attempt(user, sid, brow, step, strokes, space="ew", mode="append") -> dict:
    """POST /v1/tracing/sessions/{id}/attempts: her strokes for one brow and
    step. append = new strokes (send each stroke at pen-up); replace = the
    whole current drawing for that brow and step (after Undo / Erase)."""
    from app.services import trace_score as TS
    s = _get(user, sid)
    if s["status"] != "active":
        raise ApiError("SESSION_CLOSED", "This tracing session has ended.", 409)
    if brow not in ("left", "right") or step not in ATTEMPT_STEPS or space not in ("ew", "photo"):
        raise ApiError("VALIDATION_ERROR", "brow is left or right, step is shape or fill, space is ew or photo.", 422)
    g = _session_guide(user, s)["brows"][brow]
    try:
        new = _points(strokes, space, g["outline"])
    except (TypeError, ValueError, KeyError, IndexError):
        raise ApiError("VALIDATION_ERROR", "Each stroke is a list of points: {s_ew, n_ew} (space ew) or "
                                           "{x, y} (space photo).", 422)
    att = s.setdefault("attempts", {}).setdefault(brow, {}).setdefault(step, {"strokes": []})
    att["strokes"] = (att["strokes"] if mode == "append" else []) + new
    tol = config.TRACING_TOLERANCE
    mm = g["mm_per_ew"]
    this = TS.score(step, new, g["outline"], mm, tol)          # per point, for re-colouring these strokes
    total = TS.score(step, att["strokes"], g["outline"], mm, tol)
    summary = {k: total[k] for k in ("precision", "coverage", "accuracy", "label", "points")}
    if step == "shape":
        summary["traced_segments"] = TS.segment_coverage(att["strokes"], g["outline"], mm, tol)
    att["score"] = summary
    att["updated_at"] = time.time()
    s["attempts_rev"] = s.get("attempts_rev", 0) + 1
    _save(s)
    return {"brow": brow, "step": step, "strokes": this["strokes"], "score": summary,
            "brow_status": f"{brow.title()} Brow Active", "feedback": feedback()}


def reset_attempts(user, sid, brow=None, step=None) -> dict:
    """RESET (one brow / step) and RETRY (everything)."""
    s = _get(user, sid)
    if s["status"] != "active":
        raise ApiError("SESSION_CLOSED", "This tracing session has ended.", 409)
    att = s.get("attempts") or {}
    for b in ([brow] if brow else list(att)):
        if b in att:
            if step:
                att[b].pop(step, None)
            else:
                att.pop(b, None)
    s["attempts"] = att
    s["attempts_rev"] = s.get("attempts_rev", 0) + 1
    _save(s)
    return {"session": _public(s)}


def _accuracy(s):
    per = {}
    for b in ("left", "right"):
        a = (s.get("attempts") or {}).get(b) or {}
        sh = (a.get("shape") or {}).get("score")
        fi = (a.get("fill") or {}).get("score")
        if not sh and not fi:
            continue
        parts = [(0.6, sh["accuracy"]) if sh else None, (0.4, fi["accuracy"]) if fi else None]
        parts = [p for p in parts if p]
        acc = int(round(sum(w * v for w, v in parts) / sum(w for w, _ in parts)))
        per[b] = {"accuracy": acc, "label": f"{acc}% Accurate", "shape": sh, "fill": fi}
    if not per:
        return None
    acc = int(round(sum(v["accuracy"] for v in per.values()) / len(per)))
    return {"accuracy": acc, "label": f"{acc}% Accurate", "brows": per,
            "how": "per brow: 60% SHAPE + 40% FILL; each = 2PC/(P+C) of precision (on the line) and "
                   "coverage (how much of the guide / brow she traced); overall = mean of the brows"}


def _traced_image(user, s, scan):
    """Her strokes drawn on her scan photo, coloured on / in between / off."""
    import hashlib

    import cv2
    import numpy as np

    from app.services import trace_score as TS
    from app.services.scan_service import scan_dir
    g = _session_guide(user, s)
    key = hashlib.sha1(json.dumps({b: {st: len(a.get("strokes", [])) for st, a in v.items()}
                                   for b, v in (s.get("attempts") or {}).items()}, sort_keys=True).encode()
                       + json.dumps(s.get("placement") or {}, sort_keys=True).encode()
                       + str(s.get("attempts_rev", 0)).encode()).hexdigest()[:10]
    d = scan_dir(scan["id"]) / "renders"
    d.mkdir(exist_ok=True)
    out = d / f"traced_{s['id']}_{key}.jpg"
    if not out.exists():
        img = cv2.imread(str(scan_dir(scan["id"]) / "photo.jpg"))
        h, w = img.shape[:2]
        tol = config.TRACING_TOLERANCE
        col = {"on_line": (113, 191, 47), "in_between": (28, 42, 66), "off_line": (77, 72, 229)}
        for side, b in g["brows"].items():
            ring = b["outline"]
            src = np.array([[q["s_ew"], q["n_ew"]] for q in ring])
            dst = np.array([[q["x"] * w, q["y"] * h] for q in ring])
            M, *_ = np.linalg.lstsq(np.hstack([src, np.ones((len(src), 1))]), dst, rcond=None)
            guide = np.round(dst).astype(np.int32)
            for i in range(0, len(guide), 2):
                cv2.circle(img, tuple(int(v) for v in guide[i]), 1, (76, 168, 201), -1, cv2.LINE_AA)
            for step, a in ((s.get("attempts") or {}).get(side) or {}).items():
                res = TS.score(step, a.get("strokes", []), ring, b["mm_per_ew"], tol)
                for st, r in zip(a.get("strokes", []), res["strokes"]):
                    rs = TS._resample(st, 0.25 / b["mm_per_ew"])[:len(r["status"])]
                    if len(rs) < 2:
                        continue
                    px = np.hstack([rs, np.ones((len(rs), 1))]) @ M
                    for k in range(1, len(px)):
                        stt = r["status"][k]
                        wd = 2 if stt != "off_line" else 3
                        cv2.line(img, tuple(np.round(px[k - 1]).astype(int)), tuple(np.round(px[k]).astype(int)),
                                 col[stt], wd, cv2.LINE_AA)
        cv2.imwrite(str(out), img, [cv2.IMWRITE_JPEG_QUALITY, 92])
    return config.media_url(f"scans/{scan['id']}/renders/{out.name}")


def result(user, sid) -> dict:
    """GET /v1/tracing/sessions/{id}/result: the final screen. Before / After,
    her tracing, and the accuracy score. Retry = DELETE /attempts; Save = /save."""
    from app.services import render_service as RS
    s = _get(user, sid)
    scan = db.get("scans", s["scan_id"]) if s.get("scan_id") else None
    if not scan or scan.get("user_id") != user.id:
        raise ApiError("SCAN_REQUIRED", "Scan your face first.", 409)
    r = s["recipe"]
    before = RS.before_images(scan)
    after = RS.render(user, scan, r["style"], r["colour"], r["intensity"], r["mode"], ["face", "eyes"],
                      finish=r.get("finish") or "full")
    acc = _accuracy(s)
    return {"session_id": s["id"], "status": s["status"],
            "accuracy": acc, "label": acc["label"] if acc else None,
            "before": {"face": before.get("face"), "eyes": before.get("eyes")},
            "after": after["images"],
            "traced": _traced_image(user, s, scan) if acc else None,
            "actions": {"retry": f"DELETE /v1/tracing/sessions/{s['id']}/attempts (then back to 1 SHAPE)",
                        "save": f"POST /v1/tracing/sessions/{s['id']}/save"},
            "copy": {"title": "There it is.", "compare": ["BEFORE", "AFTER"], "retry": "RETRY", "save": "SAVE"}}


def update(user, sid, stage=None, event=None, mode=None) -> dict:
    s = _get(user, sid)
    if s["status"] != "active":
        raise ApiError("SESSION_CLOSED", "This tracing session has ended.", 409)
    if mode and TYPES.get(mode) != s["type"]:
        raise ApiError("VALIDATION_ERROR", "The tracing type cannot change once the session has started.", 409)
    if stage:
        ids = [x["id"] for x in stages(s["type"])]
        if stage not in ids:
            raise ApiError("VALIDATION_ERROR", f"Stage {stage} is not part of a {s['type'].upper()} session.", 422)
        if s["last_stage"] and ids.index(stage) < ids.index(s["last_stage"]):
            raise ApiError("VALIDATION_ERROR", "Stages only move forward.", 409)
        s["last_stage"] = stage
        if stage not in s["stages_reached"]:
            s["stages_reached"].append(stage)
    if event:
        if event not in EVENTS:
            raise ApiError("VALIDATION_ERROR", f"Unknown event '{event}'.", 422)
        s["events"] = (s.get("events", []) + [{"event": event, "stage": s["last_stage"], "at": time.time()}])[-MAX_EVENTS:]
    _save(s)
    nxt = {"tracking_failed": "49c", "interrupted": "75a", "light_low": "75b", "tracking_lost": "75c",
           "hand_occlusion": "75e", "recovered": "75f"}.get(event)
    return {"session": _public(s), "next_screen": nxt}


def complete(user, sid) -> dict:
    """75-10 / 76-10 FINISH -> 77. Attaches to the look saved on 37, if any."""
    s = _get(user, sid)
    if s["status"] not in ("active", "completed"):
        raise ApiError("SESSION_CLOSED", "This tracing session has ended.", 409)
    last = stages(s["type"])[-1]["id"]
    if s["last_stage"] != last:
        raise ApiError("VALIDATION_ERROR", f"Finish both brows first (stage {last}).", 409)
    s["status"], s["ended_at"] = "completed", s["ended_at"] or time.time()
    s["accuracy"] = _accuracy(s)
    _save(s)
    acc = s["accuracy"]
    if s["look_id"] and db.get("looks", s["look_id"]):
        _attach_accuracy(s)
        look = LS.decorate(db.get("looks", s["look_id"]))
        return {"session": _public(s), "screen": "77", "state": 2, "look": look, "accuracy": acc,
                "result": f"GET /v1/tracing/sessions/{s['id']}/result",
                "actions": {"view_in_my_looks": "50", "looks_good": "20"}}
    return {"session": _public(s), "screen": "77", "state": 1, "accuracy": acc,
            "result": f"GET /v1/tracing/sessions/{s['id']}/result",
            "actions": {"save_look": "77 state 2", "looks_good": "20", "retry": "DELETE .../attempts"}}


def _attach_accuracy(s):
    look = db.get("looks", s["look_id"]) if s.get("look_id") else None
    if look and s.get("accuracy"):
        look["tracing"] = {"session_id": s["id"], "accuracy": s["accuracy"]["accuracy"],
                           "label": s["accuracy"]["label"]}
        db.put("looks", look["id"], look["user_id"], look)


def save_traced_look(user, sid, name=None) -> dict:
    """77 SAVE LOOK (state 1 -> 2): a new look, which is TRACED."""
    s = _get(user, sid)
    if s["status"] != "completed":
        raise ApiError("VALIDATION_ERROR", "Finish the tracing session first.", 409)
    if s["look_id"] and db.get("looks", s["look_id"]):
        return {"session": _public(s), "screen": "77", "state": 2, "look": LS.decorate(db.get("looks", s["look_id"])),
                "actions": {"view_in_my_looks": "50", "looks_good": "20"}}
    scan = db.get("scans", s["scan_id"]) if s["scan_id"] else None
    r = s["recipe"]
    doc, _ = LS.create_look(user, scan, r["style"], r["colour"], r["intensity"], r["mode"], r["finish"], name)
    s["look_id"] = doc["id"]
    _save(s)
    _attach_accuracy(s)
    doc = db.get("looks", doc["id"])
    return {"session": _public(s), "screen": "77", "state": 2, "look": LS.decorate(doc),
            "actions": {"view_in_my_looks": "50", "looks_good": "20"}}


def leave(user, sid) -> dict:
    """75d LEAVE SESSION -> 36. Nothing already saved is removed (question 6 open)."""
    s = _get(user, sid)
    if s["status"] == "active":
        s["status"], s["ended_at"] = "left", time.time()
        _save(s)
    return {"session": _public(s), "next_screen": "36", "discarded": [], "question_6_open": True}


# ---------------------------------------------------------- guides (45-49b)

def _date(ts):
    dt = datetime.fromtimestamp(ts)
    return f"{dt.day} {dt:%B %Y}"


def _check_strokes(strokes):
    if not isinstance(strokes, dict) or not any(strokes.get(k) for k in ("left", "right")):
        raise ApiError("VALIDATION_ERROR", "Draw at least one brow before saving.", 422)
    clean = {}
    for side in ("left", "right"):
        lines = strokes.get(side) or []
        if not isinstance(lines, list):
            raise ApiError("VALIDATION_ERROR", f"strokes.{side} must be a list of strokes.", 422)
        out = []
        for line in lines:
            pts = line.get("points") if isinstance(line, dict) else line
            if not isinstance(pts, list) or not all(isinstance(p, (list, tuple)) and len(p) == 2 for p in pts):
                raise ApiError("VALIDATION_ERROR", "Each stroke is a list of [x, y] points (0 to 1).", 422)
            out.append([[round(float(x), 5), round(float(y), 5)] for x, y in pts])
        clean[side] = out
    if sum(len(p) for side in clean.values() for p in side) > 20000:
        raise ApiError("VALIDATION_ERROR", "The guide has too many points.", 422)
    return clean


def save_guide(user, name, strokes, image_bytes=None, image_type=None) -> dict:
    """49a SAVE THIS GUIDE -> 49b. The guide is also a TRACED look in My Looks."""
    clean = _check_strokes(strokes)
    now = time.time()
    gid = db.new_id("gde")
    image = None
    if image_bytes:
        ext = "png" if image_bytes[:8] == b"\x89PNG\r\n\x1a\n" else "jpg"
        if not (ext == "png" or image_bytes[:3] == b"\xff\xd8\xff"):
            raise ApiError("BAD_IMAGE", "Send the guide image as a PNG or JPEG.", 400, {"route_to": None})
        d = config.MEDIA_DIR / "guides" / gid
        d.mkdir(parents=True, exist_ok=True)
        (d / f"guide.{ext}").write_bytes(image_bytes)
        image = config.media_url(f"guides/{gid}/guide.{ext}")
    name = (name or f"Tracing Guide · {_date(now)}").strip()[:60]
    look_id = db.new_id("look")
    look = {"id": look_id, "user_id": user.id, "created_at": now, "scan_id": None, "guide_id": gid,
            "style": None, "colour": None, "intensity": None, "mode": None, "finish": None, "face_shape": None,
            "name": name, "caption": name, "editorial_title": None, "mode_label": None,
            "images": {"guide": image} if image else None}
    db.put("looks", look_id, user.id, look)
    g = {"id": gid, "user_id": user.id, "look_id": look_id, "name": name, "strokes": clean,
         "image": image, "created_at": now}
    db.put("guides", gid, user.id, g)
    return {"guide": g, "look": LS.decorate(look), "screen": "49b",
            "screen_49b": {"title": "Saved.", "line": "This look is in My Looks — ready when you need it.",
                           "cta": "VIEW IT IN MY LOOKS", "cta_to": "50", "tab": "traced",
                           "alt": "Return to home", "alt_to": "20"}}


def get_guide(user, gid):
    g = db.get("guides", gid)
    if not g or g["user_id"] != user.id:
        raise ApiError("NOT_FOUND", "Guide not found.", 404)
    return g


def delete_guide(user, gid):
    import shutil
    g = get_guide(user, gid)
    shutil.rmtree(config.MEDIA_DIR / "guides" / gid, ignore_errors=True)
    if g.get("look_id"):
        db.delete("looks", g["look_id"])
    db.delete("guides", gid)
    return {"deleted": gid}


def parse_strokes(raw: str):
    try:
        return json.loads(raw)
    except (TypeError, ValueError):
        raise ApiError("VALIDATION_ERROR", "strokes must be JSON: {\"left\": [[[x, y], ...]], \"right\": [...]}", 422)
