"""Brow library (M5): screens 89 to 94, 12a and the no-scan preview on 29.

Image URLs come only from the manifest CSV (never from files in the repo).
A revised image goes under the next version prefix in the manifest.
"""
import csv
from functools import lru_cache

from app import config
from app.catalogue import content as C
from app.catalogue.measurements import load_measurements
from app.core.errors import ApiError

PER_PAGE = 4                      # 89 to 94 each show four cards
FIRST_LIBRARY_SCREEN = 89


@lru_cache(maxsize=1)
def manifest():
    """{(finish, tone, style, intensity): {"512": path, "1254": path, "version", "source"}}"""
    out = {}
    if not config.LIBRARY_MANIFEST.exists():
        return out, "missing"
    sources = set()
    with open(config.LIBRARY_MANIFEST, newline="", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            key = (r["finish"], r["tone"], r["style"], r["intensity"])
            item = out.setdefault(key, {"version": r["version"], "source": r.get("source") or "client"})
            item[str(r["size"])] = r["path"]
            sources.add(item["source"])
    return out, ("convention" if sources == {"convention"} else "client")


def url_for(path):
    """CDN when configured; otherwise this server serves the client's files
    at /library/<path> (tools/import_library.py puts them in LIBRARY_DIR)."""
    if not path:
        return None
    if config.LIBRARY_CDN_BASE:
        return f"{config.LIBRARY_CDN_BASE}/{path}"
    if (config.LIBRARY_DIR / path).exists():
        return f"{config._WEB_BASE}/library/{path}"
    return None


def image(finish, tone, style, intensity):
    items, _ = manifest()
    it = items.get((finish, tone, style, intensity))
    if not it:
        return None
    return {"path_1254": it.get("1254"), "path_512": it.get("512"),
            "url_1254": url_for(it.get("1254")), "url_512": url_for(it.get("512")), "version": it["version"]}


def resolve_tone(tone, profile):
    if tone:
        if tone not in C.SKIN_TONE_BY_ID:
            raise ApiError("VALIDATION_ERROR", f"Unknown tone '{tone}'.", 422)
        return tone, "request"
    if profile and profile.get("skin_tone"):
        return profile["skin_tone"], "brow_profile"
    raise ApiError("TONE_REQUIRED", "Choose a skin tone to see the library in it.", 422)


def library(tone, finish, style=None, page=None):
    if finish not in C.FINISHES:
        raise ApiError("VALIDATION_ERROR", f"Unknown finish '{finish}'. Use full or ombre.", 422)
    if style and style not in C.STYLE_ORDER:
        raise ApiError("VALIDATION_ERROR", f"Unknown style '{style}'.", 422)
    M = load_measurements()
    items = []
    for sid in C.STYLE_ORDER:
        if style and sid != style:
            continue
        if finish == "ombre" and not C.SUPPORTS_OMBRE[sid]:
            continue
        for it in C.INTENSITY_ORDER:
            items.append({
                "style": sid, "style_name": M.style(sid).name,
                "intensity": it, "intensity_name": C.INTENSITIES[it]["name"],
                "label": C.INTENSITIES[it]["name"].upper(),
                "editorial_title": C.EDITORIAL_TITLES[sid][it],
                "image": image(finish, tone, sid, it),
                "open": {"to": "36", "style": sid, "intensity": it, "finish": finish, "route_to_confirm": True},
            })
    pages = max(1, -(-len(items) // PER_PAGE))
    out = {"title": "Eight shapes. Three intensities.", "label": "THE LIBRARY", "tone": tone, "finish": finish,
           "total": len(items), "pages": pages, "per_page": PER_PAGE}
    if page is not None:
        if not 1 <= page <= pages:
            raise ApiError("VALIDATION_ERROR", f"Page must be 1 to {pages}.", 422)
        out.update(page=page, screen=str(FIRST_LIBRARY_SCREEN + page - 1) if not style else None,
                   items=items[(page - 1) * PER_PAGE: page * PER_PAGE])
    else:
        out["items"] = items
    _, source = manifest()
    out["manifest_source"] = source
    out["cdn_configured"] = bool(config.LIBRARY_CDN_BASE)
    return out


def editorial():
    M = load_measurements()
    return {"display_status": "undecided",       # question 16: are the 24 titles shown anywhere?
            "titles": [{"style": s, "style_name": M.style(s).name, "intensity": i,
                        "intensity_name": C.INTENSITIES[i]["name"], "title": C.EDITORIAL_TITLES[s][i]}
                       for s in C.STYLE_ORDER for i in C.INTENSITY_ORDER]}


def catalogue():
    M = load_measurements()
    return {
        "measurement_version": M.version,
        "styles": [{"id": s, "name": M.style(s).name, "reading": C.STYLE_READINGS[s],
                    "supports_ombre": C.SUPPORTS_OMBRE[s]} for s in C.STYLE_ORDER],
        "intensities": [{"id": k, "name": C.INTENSITIES[k]["name"]} for k in C.INTENSITY_ORDER],
        "tones": C.SKIN_TONES, "undertones": C.UNDERTONES,
        "colours": C.COLOURS,
        "colour_by_tone": None,   # Dev Notes 7 per-tone hex (deeper for Deep / Rich): values not received
        "finishes": [C.FINISHES[f] for f in C.FINISH_ORDER], "base_finish": C.BASE_FINISH,
        "modes": C.MODES, "starting_mode": C.STARTING_MODE,
    }


# ------------------------------------------------- 29 tiles and preview by tone
# Client, 9 Dec 2026: "When someone selects their skin tone, the style tiles
# and the preview below should switch to the images for that skin tone. Each
# tile should show the whole brow plus a sliver of the lid and lash line."

LIBRARY_COLOUR = "dark_brown"      # the brow colour the library photographs are drawn in
TILE_INTENSITY = "defined"         # the grid shows Defined, as the bundled fallback (spec 4.6)


def _finish_for(style, finish):
    return finish if finish == "full" or C.SUPPORTS_OMBRE[style] else "full"


def tile(tone, style, finish="full"):
    """The screen-29 tile for one style in one skin tone: crop box (fractions
    of the square image) and a ready-cropped image URL."""
    from app.rendering import library_brow as LB
    f = _finish_for(style, finish)
    img = image(f, tone, style, TILE_INTENSITY)
    if not img:
        return None
    box = None
    if LB.library_path(f, tone, style, TILE_INTENSITY):
        box = LB.tile_box(f, tone, style, TILE_INTENSITY)
    v = img["version"]
    return {"crop": box, "crop_note": "x0, y0, x1, y1 as fractions of the square image",
            "url": f"{config._WEB_BASE}/library/tiles/{v}/{f}/{tone}/{style}.webp" if box else None,
            "source_url_512": img["url_512"], "aspect": 1.6}


def preview(tone, style, intensity, finish="full", colour=None):
    """The large preview on 29: the library image for her tone, style,
    intensity and finish, in the brow colour she picked."""
    f = _finish_for(style, finish)
    img = image(f, tone, style, intensity)
    if not img:
        return None
    colour = colour or LIBRARY_COLOUR
    if colour not in C.COLOUR_BY_ID:
        raise ApiError("VALIDATION_ERROR", f"Unknown colour '{colour}'.", 422)
    from app.rendering import library_brow as LB
    if not img["url_1254"] or (colour != LIBRARY_COLOUR and not LB.library_path(f, tone, style, intensity)):
        return None                       # file not on this server: the app keeps its own picture
    if colour == LIBRARY_COLOUR:
        url = img["url_1254"]
    else:
        url = (f"{config._WEB_BASE}/library/preview/{img['version']}/{f}/{tone}/{style}_{intensity}.webp"
               f"?colour={colour}")
    return {"finish": f, "tone": tone, "style": style, "intensity": intensity, "colour": colour,
            "url": url, "url_512": img["url_512"] if colour == LIBRARY_COLOUR else url,
            "recoloured": colour != LIBRARY_COLOUR}


def status():
    """Is every image in the manifest on this server? (GET /v1/config ->
    library, and a warning at start-up.) ok=false is why tiles and previews
    come back null and /library/... answers 404."""
    items, source = manifest()
    paths = sorted({p for it in items.values() for p in (it.get("1254"), it.get("512")) if p})
    present = sum(1 for p in paths if (config.LIBRARY_DIR / p).exists())
    return {"source": source, "expected": len(paths), "present": present,
            "ok": bool(paths) and present == len(paths), "cdn": bool(config.LIBRARY_CDN_BASE)}


def styles_for_tone(tone, finish="full", intensity="defined", colour=None):
    return {s: {"supports_ombre": C.SUPPORTS_OMBRE[s], "tile": tile(tone, s, finish),
                "preview": preview(tone, s, intensity, finish, colour)} for s in C.STYLE_ORDER}


def _cached(kind, key, build):
    path = config.LIBRARY_CACHE_DIR / kind / key
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        data = build()
        tmp = path.with_suffix(".tmp")
        tmp.write_bytes(data)
        tmp.replace(path)
    return path


def tile_file(version, finish, tone, style):
    """Cropped tile, WebP, cached under LIBRARY_CACHE_DIR/_tiles."""
    import cv2
    from app.rendering import library_brow as LB
    if (finish, tone, style) != (_finish_for(style, finish), tone, style) or tone not in C.SKIN_TONE_BY_ID:
        raise ApiError("NOT_FOUND", "No such tile.", 404)
    src = LB.library_path(finish, tone, style, TILE_INTENSITY, 512)
    big = LB.library_path(finish, tone, style, TILE_INTENSITY)
    it = manifest()[0].get((finish, tone, style, TILE_INTENSITY))
    if not src or not big or it["version"] != version:
        raise ApiError("NOT_FOUND", "No such tile.", 404)

    def build():
        im = cv2.imread(str(src))
        b = LB.tile_box(finish, tone, style, TILE_INTENSITY)
        H, W = im.shape[:2]
        crop = im[int(b[1] * H):int(round(b[3] * H)), int(b[0] * W):int(round(b[2] * W))]
        return cv2.imencode(".webp", crop, [cv2.IMWRITE_WEBP_QUALITY, 86])[1].tobytes()
    return _cached("_tiles", f"{version}/{finish}/{tone}/{style}_{LB.TEX_VERSION}.webp", build)


def preview_file(version, finish, tone, style, intensity, colour):
    """Library preview recoloured to a brow colour, WebP, cached under _previews."""
    import cv2
    from app.rendering import library_brow as LB
    from app.rendering.brow_renderer import hex_to_bgr
    if colour not in C.COLOUR_BY_ID or tone not in C.SKIN_TONE_BY_ID:
        raise ApiError("NOT_FOUND", "No such preview.", 404)
    it = manifest()[0].get((finish, tone, style, intensity))
    src = LB.library_path(finish, tone, style, intensity)
    if not it or not src or it["version"] != version:
        raise ApiError("NOT_FOUND", "No such preview.", 404)
    if colour == LIBRARY_COLOUR:
        return src

    def build():
        out = LB.recolour(src, hex_to_bgr(C.COLOUR_BY_ID[colour]["hex"]))
        return cv2.imencode(".webp", out, [cv2.IMWRITE_WEBP_QUALITY, 84])[1].tobytes()
    return _cached("_previews", f"{version}/{finish}/{tone}/{style}_{intensity}_{colour}_{LB.TEX_VERSION}.webp",
                   build)
