"""Pages and files served to browsers and phones, not the app (QA report item 7).

* GET /reset-password?token=...  The password reset link. On a phone with
  the app installed, the .well-known files below make the OS open the app at
  "set new password" with the token. Anywhere else this small form sets the
  new password with POST /v1/auth/password/reset.
* GET /.well-known/apple-app-site-association  (iOS universal links)
* GET /.well-known/assetlinks.json              (Android app links)
  Both are the files in app/static/well-known with the ids filled in from
  config. Each answers 404 until ARCH_APPLE_TEAM_ID / ARCH_ANDROID_CERT_SHA256 is set.
"""
import json

from fastapi import APIRouter
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse

from app import config
from app.core.errors import ApiError

router = APIRouter()
LINK_PATH = "/reset-password"
WELL_KNOWN = config.ROOT / "app" / "static" / "well-known"


@router.get(LINK_PATH, include_in_schema=False)
def reset_password_page():
    return FileResponse(config.ROOT / "app" / "static" / "reset_password.html", media_type="text/html")


@router.get("/email-assets/arch-monogram-email.png", include_in_schema=False)
def email_logo():
    """The monogram the designed emails load ({{asset_base_url}}, client review 1)."""
    return FileResponse(config.EMAIL_DIR / "assets" / "arch-monogram-email.png", media_type="image/png",
                        headers={"Cache-Control": "public, max-age=86400"})


def _page(title: str, line: str) -> HTMLResponse:
    html = (config.ROOT / "app" / "static" / "open_app.html").read_text(encoding="utf-8")
    return HTMLResponse(html.replace("{{TITLE}}", title).replace("{{LINE}}", line))


@router.get("/open", include_in_schema=False)
def open_app_page():
    """Email buttons that open the app (app_url). With app links set up the phone
    opens ARCH; anywhere else this page explains."""
    return _page("ARCH is on your phone.", "Open the ARCH app on your iPhone or Android phone to continue.")


@router.get("/signin", include_in_schema=False)
def signin_page():
    """Email links to sign in (signin_url): opens the app at Sign In (08)."""
    return _page("Sign in to ARCH.", "Open the ARCH app on your phone and sign in with your email address.")


def _well_known(name: str):
    return json.loads((WELL_KNOWN / name).read_text(encoding="utf-8"))


@router.get("/.well-known/apple-app-site-association", include_in_schema=False)
def apple_app_site_association():
    """app/static/well-known/apple-app-site-association, with the app id taken
    from ARCH_APPLE_TEAM_ID, ARCH_APPLE_BUNDLE_ID and ARCH_APPLE_EXTRA_BUNDLE_IDS."""
    if not config.APPLE_TEAM_ID:
        raise ApiError("NOT_FOUND", "Not found.", 404)
    # Both iOS ids (QA item 17): com.cbyg.arch first, then the earlier one.
    # The legacy singular appID (older iOS) is the current bundle id.
    app_ids = [f"{config.APPLE_TEAM_ID}.{b}" for b in [config.APPLE_BUNDLE_ID, *config.APPLE_EXTRA_BUNDLE_IDS]]
    doc = _well_known("apple-app-site-association")
    for detail in doc["applinks"]["details"]:
        detail["appIDs"], detail["appID"] = app_ids, app_ids[0]
    return JSONResponse(doc)


@router.get("/.well-known/assetlinks.json", include_in_schema=False)
def android_asset_links():
    """app/static/well-known/assetlinks.json, with the package and signing
    fingerprints taken from ARCH_GOOGLE_PACKAGE_NAME and ARCH_ANDROID_CERT_SHA256."""
    if not config.ANDROID_CERT_SHA256:
        raise ApiError("NOT_FOUND", "Not found.", 404)
    doc = _well_known("assetlinks.json")
    for entry in doc:
        entry["target"]["package_name"] = config.GOOGLE_PACKAGE_NAME
        entry["target"]["sha256_cert_fingerprints"] = config.ANDROID_CERT_SHA256
    return JSONResponse(doc)
