"""Outgoing email, SMS and push (M11, QA report item 6).

Email is sent over SMTP with the SMTP_* settings (config.py / .env), and
optionally copied to the Sent folder over IMAP (SMTP_SAVE_TO_SENT). SMS goes
through Twilio with the TWILIO_* settings. Nothing is stored: codes and reset
links only exist in the message itself. Push has no provider yet, so it is
logged (without its content) and reported as not sent.

Every message goes through `transport(message)`, the one place that talks to
the outside world. The tests replace it to read the codes they need.
"""
import base64
import csv
import html as _html
import imaplib
import re
import json
import logging
import smtplib
import ssl
import time
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from email.message import EmailMessage
from email.utils import formataddr, make_msgid

from app import config
from app.core import db

log = logging.getLogger("arch.notify")


class DeliveryError(Exception):
    """A message that had to go out could not be sent."""


# ------------------------------------------------------------- templates
# subject, body. Bodies are plain text; {fields} come from the send_* call.
TEMPLATES = {
    "two_factor_code": ("Your ARCH sign-in code",
                        "Your ARCH sign-in code is {code}.\n\nIt expires in {minutes} minutes. "
                        "If you didn’t try to sign in, change your password."),
    "phone_code": ("Your ARCH code", "Your ARCH code is {code}. It expires in {minutes} minutes."),
    "password_reset": ("Reset your ARCH password",
                       "Tap the link below to set a new password. It expires in {minutes} minutes.\n\n"
                       "{link}\n\nIf you didn’t ask for this, you can ignore this email; "
                       "your password won’t change."),
    "account_deletion": ("Your ARCH account will be deleted",
                         "We’ve received your request to delete your ARCH account. Your account and "
                         "everything in it will be permanently deleted on {purge_date}.\n\n"
                         "Changed your mind? Sign in before then to keep your account."),
    "support_message": ("ARCH support message from {name}",
                        "From: {name} <{reply_to}>\nMessage id: {message_id}\n\n{body}"),
    "trial_started": ("Your ARCH free trial has started",
                      "Welcome to {plan}. Your free trial runs until {period_end}."),
    "trial_ending": ("Your ARCH free trial ends soon",
                     "Your free trial of {plan} ends on {date}. Your membership starts then "
                     "unless you cancel before."),
    "payment_failed": ("We couldn’t take your ARCH payment",
                       "We couldn’t renew {plan}. Please update your payment details so your "
                       "membership continues."),
    "payment_confirmed": ("Your ARCH membership is active",
                          "Thank you. {plan} is active until {period_end}."),
    "membership_cancelled": ("Your ARCH membership is cancelled",
                             "{plan} is cancelled. You keep access until {period_end}."),
    "annual_renewal": ("Your ARCH membership renews soon", "{plan} renews on {date}."),
    "monthly_anniversary": ("Your ARCH membership renews soon", "{plan} renews on {date}."),
}


# SMS bodies, kept short (one segment).
SMS_TEMPLATES = {
    "two_factor_code": "Your ARCH sign-in code is {code}. It expires in {minutes} minutes.",
    "phone_code": "Your ARCH code is {code}. It expires in {minutes} minutes.",
}


class _Blank(dict):
    def __missing__(self, key):
        return ""


def render_sms(template: str, data: dict) -> str:
    fields = _Blank({k: ("" if v is None else v) for k, v in data.items()}, template=template)
    return SMS_TEMPLATES.get(template, render(template, data)[0]).format_map(fields)


def render(template: str, data: dict) -> tuple:
    subject, body = TEMPLATES.get(template, ("ARCH", "{template}"))
    fields = _Blank({k: ("" if v is None else v) for k, v in data.items()}, template=template)
    return subject.format_map(fields), body.format_map(fields) + "\n\nARCH\n"


# ------------------------------------------------------------- transport

def smtp_configured() -> bool:
    return bool(config.SMTP_HOST)


# ------------------------------------------------------------- designed emails
# Client review 1 (29 Nov 2026): send the client's own templates from
# 06-emails/ as multipart (HTML + the matching text). Subject and preheader
# come from ARCH_Email_Sheet.csv. If a template or a token value is missing,
# the plain TEMPLATES text above is sent instead, so no {{token}} ever leaks.

_TOKEN = re.compile(r"\{\{([a-z_]+)\}\}")
_SHEET = None


def _sheet() -> dict:
    global _SHEET
    if _SHEET is None:
        _SHEET = {}
        p = config.EMAIL_DIR / "ARCH_Email_Sheet.csv"
        if p.exists():
            with open(p, encoding="utf-8") as f:
                for r in csv.DictReader(f):
                    _SHEET[r["Email ID"]] = (r["Subject line"], r["Preheader"])
    return _SHEET


def _by_store(apple, web=None, google=None):
    return lambda d: {"apple": apple, "web": web, "google": google}.get(d.get("platform") or "apple")


# ARCH template name -> 06-emails id (or a function of the data). The _google
# billing templates are not wired until Android billing is decided (06-emails README).
DESIGNED = {
    "welcome": "01_welcome",
    "two_factor_code": "02_verification_code",
    "password_reset": "03_password_reset",
    "password_changed": "04_password_changed",
    "email_changed_old": "14_email_changed_old",
    "email_changed_new": "14_email_changed_new",
    "account_deletion": lambda d: ("06_deletion_requested_google" if d.get("platform") == "google"
                                   else "06_deletion_requested_apple"),
    "account_restored": "19_account_restored",
    "payment_failed": _by_store("11_payment_failed_apple", "11_payment_failed_web"),
    "membership_cancelled": _by_store("12_membership_cancelled_apple", "12_membership_cancelled_web"),
}


def _tokens(data: dict) -> dict:
    code = str(data.get("code") or "")
    t = {"asset_base_url": config.EMAIL_ASSET_BASE_URL, "privacy_url": config.PRIVACY_POLICY_URL,
         "terms_url": config.TERMS_URL, "legal_address": config.LEGAL_ADDRESS,
         "app_url": config.APP_OPEN_URL, "signin_url": config.SIGNIN_URL,
         "verification_code": f"{code[:3]} {code[3:]}" if len(code) == 6 else code or None,
         "code_minutes": data.get("minutes"), "link_minutes": data.get("minutes"),
         "reset_url": data.get("reset_url") or data.get("link"),
         "access_until_date": data.get("access_until") or data.get("period_end"),
         "removal_date": data.get("removal_date") or data.get("purge_date")}
    t.update({k: v for k, v in data.items() if isinstance(v, (str, int, float))})
    return {k: v for k, v in t.items() if v is not None}


def render_designed(template: str, data: dict):
    """(subject, html, text) from the client's templates, or None."""
    eid = DESIGNED.get(template)
    eid = eid(data) if callable(eid) else eid
    if not eid:
        return None
    hp, tp = config.EMAIL_DIR / "emails" / "html" / f"{eid}.html", config.EMAIL_DIR / "emails" / "text" / f"{eid}.txt"
    if not (hp.exists() and tp.exists() and eid in _sheet()):
        return None
    subject, preheader = _sheet()[eid]
    tok = _tokens(data)
    parts = [subject, preheader, hp.read_text(encoding="utf-8"), tp.read_text(encoding="utf-8")]
    missing = {m for p in parts for m in _TOKEN.findall(p)} - set(tok)
    if missing:
        log.warning("email %s: no value for %s, sending the plain version", eid, sorted(missing))
        return None

    def fill(text, escape):
        return _TOKEN.sub(lambda m: _html.escape(str(tok[m.group(1)])) if escape else str(tok[m.group(1)]), text)

    subject = re.sub(r"[\r\n]+", " ", fill(subject, False))
    return subject, fill(parts[2], True), fill(parts[3], False)


def smtp_send(to: str, subject: str, body: str, reply_to: str = None, html: str = None) -> str:
    """Send one email: plain text, plus an HTML alternative when given.
    Returns the Message-ID; raises on failure."""
    msg = EmailMessage()
    msg["From"] = formataddr((config.SMTP_FROM_NAME, config.SMTP_FROM))
    msg["To"] = to
    msg["Subject"] = subject
    msg["Message-ID"] = make_msgid(domain=config.SMTP_FROM.partition("@")[2] or None)
    if reply_to:
        msg["Reply-To"] = reply_to
    msg.set_content(body)
    if html:
        msg.add_alternative(html, subtype="html")
    ctx = ssl.create_default_context()
    if config.SMTP_TLS == "ssl":
        server = smtplib.SMTP_SSL(config.SMTP_HOST, config.SMTP_PORT, timeout=config.SMTP_TIMEOUT, context=ctx)
    else:
        server = smtplib.SMTP(config.SMTP_HOST, config.SMTP_PORT, timeout=config.SMTP_TIMEOUT)
    with server:
        if config.SMTP_TLS == "starttls":
            server.starttls(context=ctx)
        if config.SMTP_USER:
            server.login(config.SMTP_USER, config.SMTP_PASS)
        server.send_message(msg)
    if config.SMTP_SAVE_TO_SENT:
        save_to_sent(msg)
    return msg["Message-ID"]


def save_to_sent(msg: EmailMessage) -> None:
    """Append a copy to the Sent folder. A failure here is logged, never
    reported as a failed send: the email already went out."""
    try:
        with imaplib.IMAP4_SSL(config.IMAP_HOST, config.IMAP_PORT, timeout=config.SMTP_TIMEOUT) as box:
            box.login(config.SMTP_USER, config.SMTP_PASS)
            box.append(f'"{config.IMAP_SENT_FOLDER}"', r"\Seen",imaplib.Time2Internaldate(time.time()),
                       msg.as_bytes())
    except Exception as exc:
        log.warning("email to %s sent, but not copied to %s: %s", msg["To"], config.IMAP_SENT_FOLDER, exc)


def sms_configured() -> bool:
    return bool(config.TWILIO_ACCOUNT_SID and config.TWILIO_AUTH_TOKEN and config.TWILIO_PHONE_NUMBER)


def twilio_send(to: str, body: str) -> str:
    """Send one SMS with Twilio's Messages API. Returns the message SID;
    raises on failure."""
    sid = config.TWILIO_ACCOUNT_SID
    url = f"{config.TWILIO_API_BASE}/2010-04-01/Accounts/{urllib.parse.quote(sid)}/Messages.json"
    form = urllib.parse.urlencode({"To": to, "From": config.TWILIO_PHONE_NUMBER, "Body": body}).encode()
    auth = base64.b64encode(f"{sid}:{config.TWILIO_AUTH_TOKEN}".encode()).decode()
    req = urllib.request.Request(url, data=form, method="POST", headers={
        "Authorization": "Basic " + auth, "Content-Type": "application/x-www-form-urlencoded"})
    try:
        with urllib.request.urlopen(req, timeout=config.SMTP_TIMEOUT) as resp:
            return json.loads(resp.read().decode())["sid"]
    except urllib.error.HTTPError as exc:
        try:
            detail = json.loads(exc.read().decode())
            reason = f"Twilio {detail.get('code')}: {detail.get('message')}"
        except Exception:
            reason = f"Twilio HTTP {exc.code}"
        raise DeliveryError(reason) from exc


SKIPPED_FAKE = "skipped_fake_address"
OK_STATUSES = ("sent", SKIPPED_FAKE)


def is_fake_address(email: str) -> bool:
    """True for a test address such as qa.123@example.com (ARCH_FAKE_EMAIL_DOMAINS)."""
    domain = email.rpartition("@")[2].strip().lower()
    return domain in config.FAKE_EMAIL_DOMAINS


def transport(message: dict) -> str:
    """Deliver one message. Returns "sent", "skipped_fake_address",
    "not_configured" or "no_provider"; raises on a failed send."""
    if message["channel"] == "sms":
        if not sms_configured():
            log.error("sms %s -> %s not sent: TWILIO_* is not set", message["template"], message["to"])
            return "not_configured"
        twilio_send(message["to"], render_sms(message["template"], message["data"]))
        log.info("sms %s -> %s sent", message["template"], message["to"])
        return "sent"
    if message["channel"] != "email":
        log.warning("%s %s -> %s not sent: no %s provider yet", message["channel"], message["template"],
                    message["to"], message["channel"])
        return "no_provider"
    if is_fake_address(message["to"]):
        log.warning("WARNING: Attempting to send to a fake test email. Use a real email. "
                    "(%s -> %s not sent)", message["template"], message["to"])
        return SKIPPED_FAKE
    if not smtp_configured():
        log.error("email %s -> %s not sent: SMTP_HOST is not set", message["template"], message["to"])
        return "not_configured"
    designed = render_designed(message["template"], message["data"])
    if designed:
        subject, html, body = designed
    else:
        (subject, body), html = render(message["template"], message["data"]), None
    smtp_send(message["to"], subject, body, reply_to=message["data"].get("reply_to"), html=html)
    log.info("email %s -> %s sent", message["template"], message["to"])
    return "sent"


# Emails that don't have to go out before the reply (QA round 2 item 10).
_QUEUE = ThreadPoolExecutor(max_workers=2, thread_name_prefix="arch-email")


def deliverable(to: str) -> bool:
    """Whether an email to this address will really be attempted: SMTP is set
    up and the address isn't a fake test domain. Lets a caller say "sent"
    without waiting for the send (screen 80's email line)."""
    return smtp_configured() and not is_fake_address(to)


def _deliver(channel: str, to: str, template: str, data: dict, required: bool) -> dict:
    message = {"channel": channel, "to": to, "template": template, "data": data, "at": time.time()}
    try:
        status = transport(message)
    except Exception as exc:                     # SMTP refused, timed out, bad login...
        log.error("%s %s -> %s failed: %s", channel, template, to, exc)
        if required:
            raise DeliveryError(str(exc)) from exc
        status = "failed"
    # A fake test address is skipped on purpose, not a failure: two-factor
    # sign-in still answers two_factor_required (the code just isn't mailed).
    if required and status not in OK_STATUSES:
        raise DeliveryError(status)
    return {"channel": channel, "to": to, "template": template, "status": status}


def send_email(to: str, template: str, required: bool = False, **data) -> dict:
    """required=True (two-factor codes) sends before the reply and raises
    DeliveryError unless the email really went out. Every other email is
    queued and sent after the reply (ARCH_EMAIL_BACKGROUND), status "queued"."""
    if not required and config.EMAIL_BACKGROUND:
        _QUEUE.submit(_deliver, "email", to, template, data, False)
        return {"channel": "email", "to": to, "template": template, "status": "queued"}
    return _deliver("email", to, template, data, required)


def send_sms(to: str, template: str, required: bool = False, **data) -> dict:
    return _deliver("sms", to, template, data, required)


def send_push(user_id: str, template: str, **data) -> list:
    """Push to every registered device, only when the Notifications switch
    on 56 is on. No FCM / APNs credentials yet: logged, not sent."""
    from app.services.profile_service import get_preferences
    if not get_preferences(user_id)["notifications_on"]:
        return []
    out = []
    for dev in db.list_for_user("devices", user_id, limit=50):
        if dev.get("permission") != "denied":
            out.append(_deliver("push", dev["id"], template,
                                {"user_id": user_id, "platform": dev["platform"], **data}, False))
    return out


def mask_email(email: str) -> str:
    name, _, domain = email.partition("@")
    return f"{name[:1]}•••@{domain}" if name else email


def mask_phone(phone: str) -> str:
    digits = "".join(ch for ch in phone if ch.isdigit())
    return f"···· {digits[-4:]}" if len(digits) >= 4 else phone
