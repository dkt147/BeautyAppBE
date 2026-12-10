"""Copybook tracing: how close her drawn strokes are to the guide.

Client spec "AR-Guided Brow Tracing - Interactive Brow Shaping Coach"
(Dec 2026): the app shows a thin gold dotted outline on each brow. She
traces it with the pencil (SHAPE), then fills inside it (FILL). Every
stroke is coloured as she draws:

  on the line   (distance <= green_mm)        -> green
  in between    (green_mm < distance < red_mm) -> her pencil colour, "colour holds"
  off the line  (distance >= red_mm)          -> red, a heavier line

At the end she sees an accuracy score ("92% Accurate"), Retry or Save.

All geometry here is in the brow's eye-line frame, in eye widths (s_ew,
n_ew), the same units as GET /strokes. Millimetres come from mm_per_ew.

Scores (0-100):
  SHAPE  precision = share of her points on the line (in between counts half)
         coverage  = share of the guide outline she has traced (within red_mm)
  FILL   precision = share of her fill points inside the outline (+ red_mm)
         coverage  = share of the brow area her strokes cover
  accuracy = 2PC / (P + C): high only when she was both precise and complete.
"""
import numpy as np

FILL_GRID = 0.01              # ew, raster step for fill coverage
PENCIL_RADIUS_EW = 0.035      # a pencil stroke's half-width, about 1 mm on an average eye
MAX_POINTS = 6000             # per brow and step, after resampling


def _ring(outline):
    p = np.array([[q["s_ew"], q["n_ew"]] for q in outline], np.float64)
    return p


def _seg_dist(pts, ring, closed=True):
    """Distance (ew) from each point to the polyline."""
    a = ring
    b = np.roll(ring, -1, axis=0) if closed else ring[1:]
    if not closed:
        a = ring[:-1]
    ab = b - a
    ab2 = np.maximum((ab ** 2).sum(1), 1e-12)
    ap = pts[:, None, :] - a[None, :, :]
    t = np.clip((ap * ab[None]).sum(2) / ab2[None], 0, 1)
    proj = a[None] + t[..., None] * ab[None]
    return np.sqrt(((pts[:, None, :] - proj) ** 2).sum(2)).min(1)


def _inside(pts, ring):
    """Even-odd point in polygon."""
    x, y = pts[:, 0][:, None], pts[:, 1][:, None]
    x1, y1 = ring[:, 0][None], ring[:, 1][None]
    x2, y2 = np.roll(ring[:, 0], -1)[None], np.roll(ring[:, 1], -1)[None]
    cond = ((y1 > y) != (y2 > y)) & (x < (x2 - x1) * (y - y1) / np.where(y2 - y1 == 0, 1e-12, y2 - y1) + x1)
    return cond.sum(1) % 2 == 1


def _resample(stroke, step):
    """Even spacing along a stroke, so a slow hand does not count double."""
    p = np.asarray(stroke, np.float64)
    if len(p) < 2:
        return p
    d = np.r_[0, np.cumsum(np.hypot(*np.diff(p, axis=0).T))]
    if d[-1] < step:
        return p
    t = np.arange(0, d[-1] + 1e-9, step)
    return np.stack([np.interp(t, d, p[:, 0]), np.interp(t, d, p[:, 1])], 1)


def classify(dist_mm, tol):
    return np.where(dist_mm <= tol["green_mm"], "on_line",
                    np.where(dist_mm >= tol["red_mm"], "off_line", "in_between"))


def _f(p, c):
    return 0.0 if p + c <= 0 else 2 * p * c / (p + c)


def score(step, strokes, outline, mm_per_ew, tol):
    """strokes: list of [[s_ew, n_ew], ...] for one brow. outline: /strokes
    brows.<side>.outline. Returns per-stroke point status and the scores."""
    ring = _ring(outline)
    mm_tol_green = tol["green_mm"] / mm_per_ew
    mm_tol_red = tol["red_mm"] / mm_per_ew
    step_ew = 0.25 / mm_per_ew                     # one point every 0.25 mm
    per_stroke, all_pts = [], []
    budget = MAX_POINTS
    for st in strokes:
        rs = _resample(st, step_ew)[:max(budget, 0)]
        budget -= len(rs)
        if not len(rs):
            per_stroke.append({"points": 0, "status": [], "distance_mm": []})
            continue
        dist_ew = _seg_dist(rs, ring)
        if step == "fill":                         # inside the outline is on target
            inside = _inside(rs, ring)
            dist_ew = np.where(inside, 0.0, dist_ew)
        dmm = dist_ew * mm_per_ew
        status = classify(dmm, tol)
        per_stroke.append({"points": int(len(rs)), "status": status.tolist(),
                           "distance_mm": np.round(dmm, 2).tolist(),
                           "on_line": int((status == "on_line").sum()),
                           "in_between": int((status == "in_between").sum()),
                           "off_line": int((status == "off_line").sum())})
        all_pts.append(rs)
    if not all_pts:
        return {"step": step, "strokes": per_stroke, "points": 0, "precision": 0.0, "coverage": 0.0,
                "accuracy": 0, "label": "0% Accurate"}
    pts = np.concatenate(all_pts)
    n = len(pts)
    on = sum(s.get("on_line", 0) for s in per_stroke)
    mid = sum(s.get("in_between", 0) for s in per_stroke)
    precision = (on + 0.5 * mid) / n

    if step == "shape":
        # guide coverage: dense samples along the outline within red_mm of her line
        g = _resample(np.vstack([ring, ring[:1]]), 0.5 * step_ew)
        dg = _seg_dist(g, pts, closed=False) if len(pts) > 1 else np.hypot(*(g - pts[0]).T)
        coverage = float((dg <= mm_tol_red).mean())
        traced_segments = None
    else:
        x0, y0 = ring.min(0); x1, y1 = ring.max(0)
        gx, gy = np.meshgrid(np.arange(x0, x1, FILL_GRID), np.arange(y0, y1, FILL_GRID))
        cells = np.stack([gx.ravel(), gy.ravel()], 1)
        cells = cells[_inside(cells, ring)]
        if len(cells):
            near = _seg_dist(cells, pts, closed=False) if len(pts) > 1 else np.hypot(*(cells - pts[0]).T)
            coverage = float((near <= PENCIL_RADIUS_EW).mean())
        else:
            coverage = 0.0
        traced_segments = None
    acc = int(round(100 * _f(precision, coverage)))
    out = {"step": step, "strokes": per_stroke, "points": int(n),
           "precision": round(100 * precision, 1), "coverage": round(100 * coverage, 1),
           "accuracy": acc, "label": f"{acc}% Accurate"}
    if traced_segments is not None:
        out["traced_segments"] = traced_segments
    return out


def segment_coverage(strokes, outline, mm_per_ew, tol):
    """Which of the 16 outline segments she has traced (>= 70% within red_mm)."""
    pts = [np.asarray(s, np.float64) for s in strokes if len(s)]
    if not pts:
        return []
    pts = np.concatenate(pts)
    red = tol["red_mm"] / mm_per_ew
    by_seg = {}
    for q in outline:
        by_seg.setdefault(q["segment"], []).append([q["s_ew"], q["n_ew"]])
    done = []
    for seg, ring in sorted(by_seg.items()):
        g = _resample(np.array(ring), 0.1 / mm_per_ew)
        d = _seg_dist(g, pts, closed=False) if len(pts) > 1 else np.hypot(*(g - pts[0]).T)
        if (d <= red).mean() >= 0.7:
            done.append(seg)
    return done


def photo_to_ew(points_xy, outline):
    """Map photo fractions (x, y) to (s_ew, n_ew) with the similarity
    transform the outline itself defines (64 matched points per brow)."""
    src = np.array([[q["x"], q["y"]] for q in outline], np.float64)
    dst = np.array([[q["s_ew"], q["n_ew"]] for q in outline], np.float64)
    A = np.hstack([src, np.ones((len(src), 1))])
    M, *_ = np.linalg.lstsq(A, dst, rcond=None)
    p = np.asarray(points_xy, np.float64)
    return np.hstack([p, np.ones((len(p), 1))]) @ M
