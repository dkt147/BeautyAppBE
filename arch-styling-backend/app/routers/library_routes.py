"""Screens 12a, 29 (no-scan preview) and 89 to 94: catalogue and brow library (M5)."""
from typing import Literal, Optional

from fastapi import APIRouter, Depends, Query
from fastapi.responses import FileResponse

from app import config
from app.core.errors import ApiError

from app.core.auth import User, current_user
from app.services import library_service as L
from app.services.profile_service import get_profile

router = APIRouter()
TAG = "Catalogue & library 12a, 29, 89-94"


@router.get("/v1/catalogue", tags=[TAG], summary="Styles, intensities, tones, colours, finishes and modes in one call")
def catalogue():
    return L.catalogue()


@router.get("/v1/library", tags=[TAG],
            summary="89-94 The Library (page=1..6 -> screen 89..94); with style=, the no-scan preview on 29")
def library(tone: Optional[str] = Query(None, description="Skin tone. Empty = her brow profile tone"),
            finish: Literal["full", "ombre"] = Query("full", description="Full is the base finish"),
            style: Optional[str] = Query(None, description="Only this style (29 no-scan preview)"),
            page: Optional[int] = Query(None, description="1 to 6, four cards per page"),
            user: User = Depends(current_user)):
    t, src = L.resolve_tone(tone, None if user.is_guest else get_profile(user.id))
    return {**L.library(t, finish, style, page), "tone_from": src}


@router.get("/v1/library/editorial", tags=[TAG], summary="The 24 editorial titles (display undecided, question 16)")
def editorial():
    return L.editorial()


# ------------------------------------------------------------- image files
# The client's library files, served by this server when no CDN is set
# (ARCH_LIBRARY_CDN_BASE empty). Paths are versioned (v1/...), so they cache forever.
_IMMUTABLE = {"Cache-Control": "public, max-age=31536000, immutable"}


@router.get("/library/tiles/{version}/{finish}/{tone}/{style}.webp", tags=[TAG],
            summary="29 style tile for her skin tone: the whole brow plus a sliver of lid and lash line")
def tile_image(version: str, finish: Literal["full", "ombre"], tone: str, style: str):
    return FileResponse(L.tile_file(version, finish, tone, style), media_type="image/webp", headers=_IMMUTABLE)


@router.get("/library/preview/{version}/{finish}/{tone}/{style}_{intensity}.webp", tags=[TAG],
            summary="29 large preview for her tone, recoloured to the brow colour she picked")
def preview_image(version: str, finish: Literal["full", "ombre"], tone: str, style: str, intensity: str,
                  colour: str = Query(L.LIBRARY_COLOUR)):
    return FileResponse(L.preview_file(version, finish, tone, style, intensity, colour),
                        media_type="image/webp", headers=_IMMUTABLE)


@router.get("/library/{path:path}", include_in_schema=False)
def library_file(path: str):
    parts = path.split("/")
    if (not parts or not parts[0].startswith("v") or any(p in ("", ".", "..") or p.startswith("_") for p in parts)
            or not path.endswith(".webp")):
        raise ApiError("NOT_FOUND", "No such file.", 404)
    f = (config.LIBRARY_DIR / path).resolve()
    if config.LIBRARY_DIR.resolve() not in f.parents or not f.exists():
        raise ApiError("NOT_FOUND", "No such file.", 404)
    return FileResponse(f, media_type="image/webp", headers=_IMMUTABLE)
