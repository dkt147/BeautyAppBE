"""The client's brow library photographs, read as brows.

Every library image (05-assets/brow-styles, 1254 x 1254) is one eye of one
woman per skin tone, the same crop across styles: the subject's left eye,
the brow head on the image's left, the tail on its right, the lash line below.

From each image this module finds:
- the brow: a soft hair mask (alpha) and the hair's own light and dark
  (tone), separated from the skin under it;
- the brow's shape: its head and tail, and its top and bottom edge along
  its length, so the hair can be warped onto any placed brow;
- the screen-29 tile crop: the whole brow plus a sliver of the lid and
  lash line (client, 9 Dec 2026).

Results are cached on disk next to the images (<LIBRARY_CACHE_DIR>/_textures).
"""
import hashlib
import json
import os
from functools import lru_cache

import cv2
import numpy as np

from app import config

WORK = 627             # analysis size (half of 1254)
TILE_ASPECT = 1.6      # tile width / height, as in the client's picture of 29
TEX_VERSION = "t6"


def _luma(img):
    return 0.114 * img[..., 0] + 0.587 * img[..., 1] + 0.299 * img[..., 2]


def _read(path):
    im = cv2.imread(str(path), cv2.IMREAD_COLOR)
    if im is None:
        raise FileNotFoundError(path)
    return im


def _skin_background(L, k):
    """Skin without hair: a closing removes dark structures thinner than k."""
    se = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (k, k))
    bg = cv2.morphologyEx(L, cv2.MORPH_CLOSE, se)
    return cv2.GaussianBlur(bg, (0, 0), k / 4)


def analyse(img, shape=None, ref=None):
    """img: BGR library image (any size, square). Returns a dict in WORK
    pixel units: alpha, tone, top/bottom per column, x_head, x_tail,
    lash_y, tile box. shape: the same keys from the Full twin of an Ombre
    image (same woman, same brow); an Ombre head is too soft to find.
    ref: the hair darkness that counts as alpha 1, from the Full Defined
    image of the same tone and style, so Understated / Deliberate and Ombre
    keep their real difference in density instead of each being stretched
    to full strength."""
    im = cv2.resize(img, (WORK, WORK), interpolation=cv2.INTER_AREA).astype(np.float32)
    H = W = WORK
    L = _luma(im)
    # Skin reference: a wide median ignores both the brow (a minority of any
    # 151 px window) and skin texture, so deeper skin with strong pores reads
    # as skin, not as hair (a closing-based background failed on Rich / Deep).
    med = cv2.medianBlur(np.clip(L, 0, 255).astype(np.uint8), 151).astype(np.float32)
    bg = cv2.GaussianBlur(med, (0, 0), 20)
    d = np.clip((bg - cv2.GaussianBlur(L, (0, 0), 0.8)) / (bg + 5.0), 0, 1)      # per hair
    d_area = np.clip((bg - cv2.GaussianBlur(L, (0, 0), 5)) / (bg + 5.0), 0, 1)  # the brow as an area

    if shape is None:
        shape = _find_shape(d, d_area, H, W)
    x_head, x_tail = shape["x_head"], shape["x_tail"]
    top_s, bot_s = np.asarray(shape["top"], np.float64), np.asarray(shape["bottom"], np.float64)
    xx = np.arange(x_head, x_tail + 1)
    comp = np.zeros((H, W), np.uint8)
    cv2.fillPoly(comp, [np.round(np.concatenate([np.stack([xx, top_s], 1),
                                                np.stack([xx[::-1], bot_s[::-1]], 1)])).astype(np.int32)], 1)

    # soft region around the brow: hair alpha lives only here (no lashes, no pores)
    region = np.zeros((H, W), np.float32)
    poly = np.concatenate([np.stack([xx, top_s - 0.10 * (bot_s - top_s) - 4], 1),
                           np.stack([xx[::-1], (bot_s + 0.12 * (bot_s - top_s) + 4)[::-1]], 1)])
    cv2.fillPoly(region, [np.round(poly).astype(np.int32)], 1.0)
    region = cv2.GaussianBlur(cv2.dilate(region, np.ones((9, 9), np.uint8)), (0, 0), 4)

    hair = d * region
    if ref is None:
        ref = float(np.percentile(hair[comp > 0], 90)) + 1e-3
    alpha = np.clip(hair / ref, 0, 1) ** 0.85
    # hair tone: the hair's own light (0 dark .. 1 light) relative to its darkest
    Lh = L
    lo = float(np.percentile(Lh[comp > 0], 5)); hi = float(np.percentile(bg[comp > 0], 50))
    tone = np.clip((Lh - lo) / max(hi - lo, 1.0), 0, 1)

    return {"size": WORK, "alpha": alpha.astype(np.float32), "tone": tone.astype(np.float32),
            "x_head": x_head, "x_tail": x_tail, "top": top_s.astype(np.float32),
            "bottom": bot_s.astype(np.float32), "lash_y": shape["lash_y"], "tile": shape["tile"],
            "ref": float(ref)}


def _find_shape(d, d_area, H, W):
    """Segment the brow in a Full image: head, tail, top and bottom edges,
    the lash line below, and the screen-29 tile box."""
    # brow search band: the upper part of the frame, above the eye
    band = np.zeros_like(d)
    band[int(0.04 * H):int(0.54 * H), int(0.02 * W):int(0.97 * W)] = 1
    ds = d_area * band
    vals = ds[band > 0]
    u8 = np.clip(vals / (vals.max() + 1e-6) * 255, 0, 255).astype(np.uint8)
    otsu, _ = cv2.threshold(u8, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    thr = max(0.04, float(otsu) / 255 * (vals.max() + 1e-6))
    bw = (ds > thr).astype(np.uint8)
    bw = cv2.morphologyEx(bw, cv2.MORPH_CLOSE, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (21, 9)))
    n, lab, stats, cent = cv2.connectedComponentsWithStats(bw)
    best, score = None, -1.0
    for i in range(1, n):
        x, y, w, h, area = stats[i]
        if w < 0.30 * W or area < 0.004 * W * H:
            continue
        if x + w > 0.995 * W and x > 0.6 * W:        # hair / shadow at the frame edge
            continue
        sc = area * min(1.0, w / (0.6 * W)) * (1.0 - cent[i][1] / H)
        if sc > score:
            best, score = i, sc
    if best is None:
        raise ValueError("no brow found in library image")
    comp = (lab == best).astype(np.uint8)
    # trim a frame-edge shadow joined to the tail (dark hair at the corner)
    cols = comp.sum(0)
    xs = np.where(cols > 0)[0]
    x_head, x_tail = int(xs[0]), int(xs[-1])

    top = np.full(W, np.nan, np.float32)
    bot = np.full(W, np.nan, np.float32)
    for x in range(x_head, x_tail + 1):
        ys = np.where(comp[:, x] > 0)[0]
        if len(ys):
            top[x], bot[x] = ys[0], ys[-1]
    xx = np.arange(x_head, x_tail + 1)
    ok = ~np.isnan(top[xx])
    top_s = np.interp(xx, xx[ok], top[xx][ok])
    bot_s = np.interp(xx, xx[ok], bot[xx][ok])
    k = np.hanning(31); k /= k.sum()
    top_s = np.convolve(np.pad(top_s, 15, mode="edge"), k, "valid")
    bot_s = np.convolve(np.pad(bot_s, 15, mode="edge"), k, "valid")

    xx = np.arange(x_head, x_tail + 1)
    # lash line: darkest row band below the brow, in the eye's middle third
    y0 = int(np.nanmax(bot_s)) + 6
    mid = slice(int(0.30 * W), int(0.70 * W))
    prof = cv2.GaussianBlur(d[:, mid].mean(1)[:, None], (0, 0), 3)[:, 0]
    seg = prof[y0:int(0.80 * H)]
    lash_y = int(y0 + int(np.argmax(seg))) if len(seg) else int(0.62 * H)

    # tile: whole brow + a sliver of the lid and lash line, fixed aspect
    pad_x = 0.035 * W
    bx0, bx1 = max(0.0, x_head - pad_x), min(W - 1.0, x_tail + pad_x)
    by0 = float(np.min(top_s)) - 0.06 * H
    # a sliver of the lid and the lash line: stop just past the lash tips,
    # before the iris (client, 9 Dec: "the whole brow plus a sliver of the lid")
    b_max = float(np.max(bot_s))
    by1 = b_max + 0.55 * max(lash_y - b_max, 0.06 * H)
    bw_, bh_ = bx1 - bx0, by1 - by0
    if bw_ / bh_ > TILE_ASPECT:                     # too wide: grow height, mostly above the brow
        grow = bw_ / TILE_ASPECT - bh_
        by0 -= 0.8 * grow; by1 += 0.2 * grow
    else:                                           # too tall: grow width
        grow = bh_ * TILE_ASPECT - bw_
        bx0 -= grow / 2; bx1 += grow / 2
    sh_x = max(0.0, -bx0) - max(0.0, bx1 - (W - 1)); bx0 += sh_x; bx1 += sh_x
    sh_y = max(0.0, -by0) - max(0.0, by1 - (H - 1)); by0 += sh_y; by1 += sh_y
    tile = [round(max(0.0, bx0) / W, 4), round(max(0.0, by0) / H, 4),
            round(min(W - 1.0, bx1) / W, 4), round(min(H - 1.0, by1) / H, 4)]
    return {"x_head": x_head, "x_tail": x_tail, "top": top_s, "bottom": bot_s, "lash_y": lash_y, "tile": tile}


# ------------------------------------------------------------- library files

def library_path(finish, tone, style, intensity, size=1254):
    from app.services import library_service as LS
    items, _ = LS.manifest()
    it = items.get((finish, tone, style, intensity))
    if not it or not it.get(str(size)):
        return None
    p = config.LIBRARY_DIR / it[str(size)]
    return p if p.exists() else None


def _cache_file(path, twin=None):
    parts = []
    for q in (path, twin):
        if q:
            st = os.stat(q)
            parts.append(f"{q}|{st.st_size}|{st.st_mtime_ns}")
    key = hashlib.sha1(("|".join(parts) + TEX_VERSION).encode()).hexdigest()[:16]
    return config.LIBRARY_CACHE_DIR / "_textures" / f"{key}.npz"


def _reference(path):
    """The Full Defined image of the same tone and style (the density reference)."""
    p = str(path).replace("\\", "/").replace("/ombre/", "/full/")
    for it in ("_Understated_", "_Deliberate_"):
        p = p.replace(it, "_Defined_")
    return p if os.path.exists(p) and p != str(path).replace("\\", "/") else None


def _twin(path):
    """The Full image of the same tone / style / intensity, for an Ombre path."""
    p = str(path).replace("\\", "/")
    if "/ombre/" not in p:
        return None
    q = p.replace("/ombre/", "/full/")
    return q if os.path.exists(q) else None


@lru_cache(maxsize=96)
def texture(path):
    """analyse() for a library file, cached on disk and in memory. An Ombre
    image takes its brow shape (and tile) from its Full twin."""
    path = str(path)
    twin = _twin(path)
    refp = _reference(path)
    cf = _cache_file(path, twin)
    if cf.exists():
        z = np.load(cf)
        meta = json.loads(str(z["meta"]))
        return {**meta, "alpha": z["alpha"].astype(np.float32) / 255.0,
                "tone": z["tone"].astype(np.float32) / 255.0, "top": z["top"], "bottom": z["bottom"]}
    shape = None
    if twin:
        f = texture(twin)
        shape = {k: f[k] for k in ("x_head", "x_tail", "top", "bottom", "lash_y", "tile")}
    ref = texture(refp)["ref"] if refp else None
    t = analyse(_read(path), shape, ref)
    if twin:
        # Ombre differs from Full only toward the head ("soft at the head,
        # defined at the tail"): match the tail's density to the Full twin.
        f = texture(twin)
        x0 = int(f["x_head"] + 0.70 * (f["x_tail"] - f["x_head"]))
        ft, ot = f["alpha"][:, x0:f["x_tail"]], t["alpha"][:, x0:f["x_tail"]]
        m = ft > 0.05
        if m.sum() > 50 and ot[m].mean() > 1e-3:
            t["alpha"] = np.clip(t["alpha"] * float(np.clip(ft[m].mean() / ot[m].mean(), 0.7, 1.3)), 0, 1)
    cf.parent.mkdir(parents=True, exist_ok=True)
    meta = {k: t[k] for k in ("size", "x_head", "x_tail", "lash_y", "tile", "ref")}
    np.savez_compressed(cf, alpha=np.round(t["alpha"] * 255).astype(np.uint8),
                        tone=np.round(t["tone"] * 255).astype(np.uint8), top=t["top"], bottom=t["bottom"],
                        meta=json.dumps(meta))
    return t


def tile_box(finish, tone, style, intensity="defined"):
    p = library_path(finish, tone, style, intensity)
    return texture(p)["tile"] if p else None


def recolour(path, colour_bgr, strength=1.0):
    """The library photo with its brow hair recoloured to a brow colour,
    keeping every hair's own light and dark. Returns BGR at full size.

    Same rules as the try-on render: the pigment is never lighter than the
    skin it sits on (a light shade on deep skin must not glow), it takes a
    little of the skin's warmth (pale shades otherwise turn olive), and
    light shades are slightly translucent, as real light hair is."""
    img = _read(path)
    t = texture(str(path))
    h, w = img.shape[:2]
    a = cv2.resize(t["alpha"], (w, h), interpolation=cv2.INTER_LINEAR) * strength
    f = img.astype(np.float32)
    L = _luma(f)
    hm = a > 0.5
    ring = (cv2.GaussianBlur(a, (0, 0), 25) > 0.05) & (a < 0.03)
    skin = np.median(f[ring], axis=0) if ring.sum() > 200 else np.median(f.reshape(-1, 3), axis=0)
    skin_l = float(_luma(skin[None])[0]) + 1e-3
    ref_l = float(np.median(L[hm])) if hm.sum() > 50 else float(L.mean())

    col = np.asarray(colour_bgr, np.float32)
    col_l = float(_luma(col[None])[0]) + 1e-3
    target_l = min(col_l, 0.86 * skin_l)
    col = col * (target_l / col_l)
    chroma = np.clip(skin / skin_l, 0.6, 1.6)
    col = col * chroma ** 0.30
    col = col * (target_l / (float(_luma(col[None])[0]) + 1e-3))
    # each hair's own light and dark, around the new colour
    rel = np.clip(L / (ref_l + 1e-3), 0.4, 2.0)[..., None]
    new = np.clip(col[None, None, :] * rel ** 0.85, 0, 255)
    light = float(np.clip((target_l - ref_l) / max(skin_l - ref_l, 1.0), 0, 1))
    aa = (a * (1.0 - 0.18 * light))[..., None]
    out = f * (1 - aa) + new * aa
    return np.clip(out, 0, 255).astype(np.uint8)
