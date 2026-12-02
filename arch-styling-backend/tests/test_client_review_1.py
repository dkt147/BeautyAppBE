"""Client review 1 (Build 7, 29 November 2026): the backend items.
- the client's designed emails (06-emails) go out as HTML + text, with logo,
  button and footer; welcome (01), password changed (04), email changed (14)
  and account restored (19) are now sent;
- 08a wording, 07 email check on leaving the box, Terms URL in /v1/config,
  sentence-case mode on 21 / 50, the 30 line changes with the mode,
  picture crops keep their shape."""
import time
import uuid

import numpy as np
from fastapi.testclient import TestClient

from app import config
from app.catalogue import content as C
from app.main import app
from app.services import looks_service, notify, render_service
from conftest import REAL_TRANSPORT, sent

c = TestClient(app)
PW = "a-good-password"


def account(domain="gmail.com"):
    e = f"cr1-{uuid.uuid4().hex[:8]}@{domain}"
    j = c.post("/v1/auth/register", json={"name": "Mary", "email": e, "password": PW, "confirm_password": PW}).json()
    return e, {"Authorization": "Bearer " + j["access_token"]}


# ------------------------------------------------------------- designed emails

SAMPLES = {
    "welcome": {},
    "two_factor_code": {"code": "482915", "minutes": 10},
    "password_reset": {"link": "https://api.example.com/reset-password?token=a&b=<x>", "minutes": 60},
    "password_changed": {"change_date": "1 December 2026, 14:32 UTC", "reset_url": "https://x/r?token=1"},
    "email_changed_old": {"change_date": "1 December 2026", "new_email_masked": "c•••@gmail.com"},
    "email_changed_new": {"change_date": "1 December 2026"},
    "account_deletion": {"purge_date": "15 December 2026", "request_date": "1 December 2026"},
    "account_restored": {"removal_date": "15 December 2026"},
    "payment_failed": {"access_until": "16 December 2026", "platform": "apple"},
    "membership_cancelled": {"period_end": "16 December 2026", "platform": "apple"},
}


def test_every_wired_email_renders_from_the_client_templates():
    sheet = notify._sheet()
    for name, data in SAMPLES.items():
        out = notify.render_designed(name, data)
        assert out, name
        subject, html, text = out
        assert "{{" not in subject + html + text, name
        assert subject in [s for s, _ in sheet.values()] or "{{" not in subject
        assert f"{config.EMAIL_ASSET_BASE_URL}/arch-monogram-email.png" in html
        assert config.TERMS_URL in html and config.PRIVACY_POLICY_URL in text, name
    s, html, text = notify.render_designed("password_reset", SAMPLES["password_reset"])
    assert s == "Reset your ARCH password"
    assert "token=a&amp;b=&lt;x&gt;" in html and "token=a&b=<x>" in text     # escaped in HTML only
    assert "482 915" in notify.render_designed("two_factor_code", SAMPLES["two_factor_code"])[2]


def test_unwired_or_incomplete_falls_back_to_plain_text():
    # Google billing templates are not wired; web payment-failed needs update_payment_url
    assert notify.render_designed("payment_failed", {"access_until": "x", "platform": "google"}) is None
    assert notify.render_designed("payment_failed", {"access_until": "x", "platform": "web"}) is None
    assert notify.render_designed("password_reset", {}) is None                 # no link: never send {{reset_url}}
    assert notify.render_designed("support_message", {}) is None


def test_smtp_message_is_multipart_with_html(monkeypatch):
    got = {}
    monkeypatch.setattr(config, "SMTP_HOST", "smtp.test")
    monkeypatch.setattr(notify, "smtp_send", lambda to, subject, body, reply_to=None, html=None:
                        got.update(to=to, subject=subject, body=body, html=html))
    REAL_TRANSPORT({"channel": "email", "to": "mary@gmail.com", "template": "password_reset",
                    "data": SAMPLES["password_reset"]})
    assert got["subject"] == "Reset your ARCH password" and got["html"].lstrip().startswith("<!")
    assert "Choose a new password" in got["body"]


def test_welcome_password_changed_and_email_changed_are_sent():
    e, h = account()
    assert sent(e, "welcome")
    r = c.post("/v1/me/password", json={"current_password": PW, "new_password": "new-password-1",
                                        "confirm_password": "new-password-1"}, headers=h)
    assert r.status_code == 200, r.text
    m = sent(e, "password_changed")
    assert m and "reset-password?token=" in m[-1]["data"]["reset_url"] and m[-1]["data"]["change_date"]
    new = f"cr1-new-{uuid.uuid4().hex[:6]}@gmail.com"
    assert c.patch("/v1/me", json={"email": new, "current_password": "new-password-1"}, headers=h).status_code == 200
    assert sent(e, "email_changed_old")[-1]["data"]["new_email_masked"].startswith(new[0])
    assert sent(new, "email_changed_new")


def test_account_restored_email_when_she_signs_in_during_deletion():
    e, h = account()
    assert c.post("/v1/me/delete", json={"confirm": True}, headers=h).status_code == 200
    r = c.post("/v1/auth/login", json={"email": e, "password": PW})
    assert r.json()["deletion_cancelled"] is True
    assert sent(e, "account_restored")[-1]["data"]["removal_date"]
    assert sent(e, "account_deletion")[-1]["data"]["request_date"]


# ------------------------------------------------------------- 07, 08a, config

def test_wrong_password_wording_08a():
    e, _ = account()
    r = c.post("/v1/auth/login", json={"email": e, "password": "wrong-password"})
    assert r.status_code == 401 and r.json()["detail"] == "Email or password is incorrect."


def test_email_check_on_leaving_the_box_07():
    e, _ = account()
    taken = c.post("/v1/auth/email-check", json={"email": e.upper()}).json()
    assert taken["available"] is False and taken["route_to"] == "07"
    assert taken["issue"] == "This email is already linked to an existing account."
    free = c.post("/v1/auth/email-check", json={"email": f"nobody-{uuid.uuid4().hex[:6]}@gmail.com"}).json()
    assert free["available"] is True and free["issue"] is None
    assert c.post("/v1/auth/email-check", json={"email": "not-an-email"}).status_code == 422


def test_config_has_terms_url():
    j = c.get("/v1/config").json()
    assert j["terms_url"] == "https://cbygroyals.com/terms"
    assert j["privacy_policy_url"] == "https://cbygroyals.com/privacy"


def test_web_pages_and_email_logo():
    logo = c.get("/email-assets/arch-monogram-email.png")
    assert logo.status_code == 200 and logo.headers["content-type"] == "image/png"
    for path in ("/open", "/signin"):
        r = c.get(path)
        assert r.status_code == 200 and "arch-monogram-email.png" in r.text and "{{" not in r.text
    assert "arch-monogram-email.png" in c.get("/reset-password?token=x").text


# ------------------------------------------------------------- copy

def test_mode_in_sentence_case_on_21_and_50():
    lk = looks_service.decorate({"id": "look_x", "created_at": time.time(), "mode_label": "RESHAPE MINE"})
    assert lk["saved_line"].endswith("· Reshape mine")


def test_screen_30_line_changes_with_the_mode():
    for style, copy in C.STYLE_APPLIED_COPY.items():
        bm = copy["body_by_mode"]
        assert bm["refine"] != bm["reshape"], style
        assert bm["refine"].startswith("Your own shape"), style


# ------------------------------------------------------------- pictures

def test_crop_keeps_its_shape_at_the_photo_edge():
    img = np.zeros((600, 500, 3), np.uint8)
    for box in [(-50, -40, 350, 460), (300, 200, 700, 700), (-100, -100, 900, 1100)]:
        out = render_service._crop(img, box)
        bw, bh = box[2] - box[0], box[3] - box[1]
        assert abs(out.shape[1] / out.shape[0] - bw / bh) < 0.01, (box, out.shape)
        assert out.shape[0] <= 600 and out.shape[1] <= 500


# ------------------------------------------------- demo feedback (Dec 2026): renders

def _brow_luma(mode, intensity, finish):
    import glob, cv2
    from app.catalogue.measurements import load_measurements
    from app.rendering.brow_renderer import BrowRenderer
    from app.vision.brow_measure import read_natural_brow
    from app.vision.landmarks import detect
    M = load_measurements()
    img = cv2.imread(PHOTO)
    lm = detect(img)[0].astype(np.float64)
    nat = {s: read_natural_brow(img, lm, s) for s in ("right", "left")}
    out, geos = BrowRenderer().render(img, lm, M.style("arch"), M.peak_pct("arch", "oval"), M.plateau("arch", "oval"),
                                      C.COLOUR_BY_ID["dark_brown"]["hex"], intensity, mode, seed=7,
                                      naturals=nat, finish=finish)
    g = geos["right"]; k = len(g["s"]) // 4; fr = g["frame"]
    L = cv2.cvtColor(out, cv2.COLOR_BGR2GRAY)

    def mean(lo, hi):
        poly = np.concatenate([fr.to_image(g["s"][lo:hi], g["top"][lo:hi]),
                               fr.to_image(g["s"][lo:hi][::-1], g["bottom"][lo:hi][::-1])])
        m = np.zeros(L.shape, np.uint8); cv2.fillPoly(m, [np.round(poly).astype(np.int32)], 1)
        return float(L[m.astype(bool)].mean())
    return mean(0, len(g["s"])), mean(0, k)


import os  # noqa: E402
import pytest  # noqa: E402
PHOTO = os.getenv("ARCH_TEST_PHOTO")


@pytest.mark.skipif(not PHOTO, reason="set ARCH_TEST_PHOTO to a face photo")
@pytest.mark.parametrize("mode", ["refine", "reshape"])
def test_ombre_and_intensities_are_clearly_different(mode):
    full_body, full_head = _brow_luma(mode, "defined", "full")
    _, ombre_head = _brow_luma(mode, "defined", "ombre")
    assert ombre_head - full_head > 25, (mode, ombre_head, full_head)          # was 5 in Refine
    under, _ = _brow_luma(mode, "understated", "full")
    deli, _ = _brow_luma(mode, "deliberate", "full")
    assert under - deli > 25, (mode, under, deli)                              # was 20 in Refine
