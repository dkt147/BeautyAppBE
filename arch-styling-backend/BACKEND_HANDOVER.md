# ARCH Backend · Frontend Handover

**For:** the frontend (mobile) team.
**Handover version:** v13, 11 December 2026 (build 11 follow-up: brow library now tracked in git so it deploys, library status in `/v1/config`, steadier tracing line (stabilisation v2), staging env fix; section 15). v12, 10 December 2026 (tracing coach with accuracy score, line stabilisation, client brow library with tone tiles, photographed-hair try-on; section 14, app guide in **`FRONTEND_TRACING_STYLING.md`**). v11, 2 December 2026 (demo fixes: rendering, Compare, tracing placement; section 13). v10.1, 30 November 2026: client review 1 fixes (section 12). **Smart Mirror tracing:** `/strokes` now returns everything the full-screen live tracing needs (section 7.1, "Smart Mirror fields"). The UI build guide for 36a and 73 to 77 is in **`FRONTEND.md`**. v9 (24 November): every backend call for screens 12 to 94 was verified end to end on a real face photo (section 11). It includes the Live Brow Experience Specification, Draft 3.2.
**Deployed?** Partly. Production (8010) runs the Round 6 code: `/strokes`, the item 16 and 24 fixes, and both iOS app ids. Staging (8011) still runs code from before 19 November, so `/strokes` answers 404 there. The 23 November changes in section 10 are on neither port yet. Section 10.3 lists the deploy steps; **read 11.3 before the client's TestFlight test.**
**Sources:** ARCH Visual Screen Map (30 October 2026), `docs/SCREEN_API_MAP.md`, `API-STATUS.md` and the client's Draft 3.2 change list.

---

## 1. Where the API lives

| Item | Value |
|---|---|
| Base URL, production | http://2.25.159.7:8010 |
| Base URL, staging (QA) | http://2.25.159.7:8011 |
| Swagger (interactive docs) | http://2.25.159.7:8010/docs (production), http://2.25.159.7:8011/docs (staging) |
| API prefix | Every app endpoint starts with `/v1/` |
| Request and response format | JSON, except two calls that use multipart form data: the scan upload (`POST /v1/scans`) and saving a guide (`POST /v1/guides`) |
| Health check | `GET /health` |

**Environments.** The same server runs two copies of the API:

| Port | Environment | Dev tools | Rate limits | Use it for |
|---|---|---|---|---|
| **8010** | Production (`ARCH_ENV=production`) | **Off.** `/v1/dev/*` and `/live` answer 404. | On | The real app and release builds |
| **8011** | Staging (`ARCH_ENV=staging`) | **On** | Off | QA, including membership flows without store billing |

On staging (8011):
- `POST /v1/dev/grant-membership` makes the signed-in account a member without a store, so screens 65 to 72 can be tested. It needs a JSON body, for example `{"plan": "annual", "status": "trial"}`:
  - `plan`: `monthly` or `annual`. Defaults to `annual` if left out of the body.
  - `status`: `trial`, `active`, `grace`, `billing_retry`, `cancelled` or `expired`. Defaults to `trial`.
  - `days` (optional): length of the trial or period.

  With no body at all it answers 422 `VALIDATION_ERROR` with `details: [{"field": "body", "issue": "Field required"}]`. Send at least `{}`.
- `POST /v1/dev/reset-test-user` keeps the account, its password and its tokens. It resets onboarding, scans, looks, guides and flags, so screens 14 to 18 can run again.

The two have separate data. An account, its tokens and its images on one port do not work on the other, so sign up again on staging. Media URLs and reset links from staging start with `http://2.25.159.7:8011`.

**Test accounts.** Use a real mailbox for any account that needs an email, such as two-factor codes or reset links. The server doesn't send email to `@example.com` addresses (`ARCH_FAKE_EMAIL_DOMAINS`), so it can't bounce. Two-factor sign-in on such an account still answers `two_factor_required: true`, but no code arrives.

Production will move to HTTPS on a domain later (planned: `https://api.cbygroyals.com`). Until then, both stay on the IP address.

Swagger lists every endpoint with its request fields, response fields and error codes. If this document and Swagger disagree, Swagger is correct, because it is generated from the running code.

---

## 2. Auth flow

### 2.1 Getting a token

Any of the following calls returns a token pair:

| How she signs in | Call | Screen |
|---|---|---|
| Create an account | `POST /v1/auth/register` with name, email, password and confirm_password | 05 |
| Email and password | `POST /v1/auth/login` | 08 |
| Apple | `POST /v1/auth/apple` with the Apple `id_token` | 05, 08 |
| Google | `POST /v1/auth/google` with the Google `id_token` | 05, 08 |
| Two-factor code | `POST /v1/auth/2fa/verify` with the `pending_token` and the code | 11 |

A successful response contains these fields:

| Field | Meaning |
|---|---|
| `access_token` | A JWT that you send on every request. It lasts **15 minutes**. |
| `refresh_token` | Used to get a new access token. It lasts **30 days**. |
| `token_type` | Always `bearer` |
| `expires_in` | How long the access token lasts, in seconds (900) |
| `user` | Her public profile |
| `next_screen` | The screen to open next: `14` for a new account, `20` for a returning account with no saved look, `21` for one with a saved look |
| `is_new_account`, `deletion_cancelled` | Information flags. `deletion_cancelled` is true when signing in stopped a pending account deletion. |

**Two-factor accounts:** if her account has two-factor turned on, login does not return tokens. It returns `two_factor_required: true`, `next_screen: "11"` and a `pending_token`, which lasts 10 minutes. Open screen 11 and send the code with that pending token to `POST /v1/auth/2fa/verify`. That call returns the normal token pair. To resend the code, use `POST /v1/auth/2fa/resend`. A resend sent too soon returns 429 `RESEND_TOO_SOON` with `retry_after` in seconds.

### 2.2 Sending the token

Send this header on every request:

**`Authorization: Bearer <access_token>`**

- **No header means a guest.** Guests can browse home (12), styles (12a, 22) and the library. Calls that need an account return `ACCOUNT_REQUIRED`, which routes to 13 or 13a.
- **Guest home:** to get the guest home (12), also send `X-Guest: true` on `GET /v1/home`.
- **Install ID:** send `X-Install-Id: <a stable id per install>` on the screen 02 consent call (`POST /v1/consent`), and send the same header on register and login. This links the consent she gave on screen 02, before she had an account, to her new account.

### 2.3 Keeping her signed in

1. When the access token expires, calls return 401 `AUTH_REQUIRED`.
2. Call `POST /v1/auth/refresh` with the `refresh_token`. It returns a **new** access token and a **new** refresh token.
3. Store both new tokens. Refresh tokens rotate, so an old refresh token stops working once you use it.
4. If the refresh call also fails, open screen 08 (Sign In). The error's `route_to` is `"08"`.

Sign out (81) is `POST /v1/auth/logout`. It revokes the session on the server, so both tokens stop working. Then open screen 08.

### 2.4 Membership tiers

| Tier | What happens |
|---|---|
| Guest (no token) | Gated calls return `ACCOUNT_REQUIRED` → 13 (scan or try-on) or 13a (looks or profile) |
| Free account | Saving a look (37), tracing (36a) and saving a guide (49a) return `MEMBERSHIP_REQUIRED` → 64 |
| Member (trial or paid) | Full access |

`GET /v1/me/entitlements` tells you which tier she is in.

---

## 3. Image URLs: read this before building any image view

> ⚠️ **Treat image URLs as possibly RELATIVE. If a URL starts with `/`, prepend the Base URL before you load it.**
>
> The API may return: `/media/scans/scan_ab12/face.jpg?exp=1793920000&sig=3f2a...`
> The app must then load: `http://2.25.159.7:8010/media/scans/scan_ab12/face.jpg?exp=1793920000&sig=3f2a...`
>
> The form depends on the server's `ARCH_PUBLIC_BASE_URL` setting. When it is set, as it is on the current test server, media URLs and `styles[].diagram_url` come back absolute (`http://2.25.159.7:8010/media/...`) and must be used as they are. When it is empty, they are relative. The app should handle both.

The following rules also apply:

1. **Keep the query string.** The `exp` and `sig` parameters are the signature, and without them the server answers 403.
2. **Links expire after 15 minutes.** If you keep a URL longer than that, it returns 403. Don't cache image URLs across sessions. To get fresh links, call the screen's endpoint again, for example `GET /v1/looks` or `GET /v1/scans/{id}`. You can cache the downloaded image bytes for as long as she is signed in.
3. **Face photos are private.** A link works only with its signature. A link that has been edited, has expired or points outside its folder returns 403 or 404.
4. **Render views.** A try-on response carries `images` with up to four views:

| View | Used on | What it is |
|---|---|---|
| `face` | 30, 32 to 34, 35b, 36, 37 | 4:5 portrait crop, forehead to chin |
| `brow` | 29 preview | Close-up of one brow |
| `eyes` | 31, 35a | A strip showing both brows and eyes |
| `full` | Save and share | The whole photo |

5. **Library images (89 to 94 and the no-scan preview on 29) are not hosted yet.** Their `url_*` fields are `null`, and only `path_*` is returned. Show a placeholder until the client's image set is uploaded to the CDN. When that happens, `url_*` will hold full CDN URLs that need nothing prepended.

---

## 4. Error handling

### 4.1 The error shape

Every error from every endpoint has the same JSON body:

| Field | Type | Meaning |
|---|---|---|
| `code` | string | A machine-readable code, for example `NO_FACE` or `MEMBERSHIP_REQUIRED`. Branch on this field, not on the HTTP status. |
| `detail` | string | A readable message for her. **The message field is named `detail`, not `message`.** |
| `route_to` | string or null | The screen number the app **must** open. |

Some errors add extra fields:

| Field | Found on | Meaning |
|---|---|---|
| `details` | 422 `VALIDATION_ERROR` | A list of `{field, issue}`, one per bad field. Show each issue next to its field. |
| `retry_after` | 429 `RATE_LIMITED`, `RESEND_TOO_SOON` | Seconds to wait before trying again |

### 4.2 The routing rule

**The frontend MUST open the screen named in `route_to`.**

- **`route_to` is a screen number** (for example `"26"`): navigate to that screen.
- **`route_to` is `null`:** stay on the current screen and show `detail`. If `details` is present, show each issue next to its field.
- **Any 5xx error** always has `route_to: "88"` (Generic Error).
- **Network failure with no response at all:** this is the app's offline state (87). The server can't send that one.

### 4.3 Error codes and their screens

| Code | HTTP | route_to | When |
|---|---|---|---|
| `ACCOUNT_REQUIRED` | 403 | 13 or 13a | A guest tapped scan or try-on (13), or opened looks or profile (13a) |
| `AUTH_REQUIRED` | 401 | 08 | The token is missing, expired or revoked. Refresh first (see 2.3). |
| `EMAIL_REGISTERED` | 409 | 07 | Create Account with an email that is already registered |
| `INVALID_CODE`, `CODE_EXPIRED` | 400 | 11 | Wrong or expired two-factor code |
| `MEMBERSHIP_REQUIRED` | 403 | 64 | A free account tried to save a look, trace or save a guide |
| `CONSENT_REQUIRED` | 403 | 23 | Scan without face-scan consent |
| `SCAN_REQUIRED`, `SCAN_NOT_FOUND` | 404 / 409 | 22 | The call needs a scan and she has none |
| `NO_FACE`, `MULTIPLE_FACES`, `FACE_NOT_CENTRED`, `FACE_TOO_SMALL`, `FACE_TURNED`, `BROWS_NOT_VISIBLE`, `BAD_IMAGE` | 422 | 26 | The scan photo can't be used |
| `LOW_LIGHT` | 422 | 84 | The scan photo is too dark |
| `VALIDATION_ERROR` | 422 | null | Missing or invalid fields, including **Ombre on Straight or Micro** (see section 5). Each `details[].field` names the field; a missing JSON body is `"body"`. |
| `INTENSITY_REQUIRED` | 422 | null | Try-on or save with no `intensity`, when she has never chosen one, has no style direction (17), and her scan has none. Ask her to pick one (31). |
| `EMAIL_NOT_SENT`, `SMS_NOT_SENT` | 503 | 88 | The two-factor or phone code couldn’t be sent. She can ask for a new one straight away. |
| `UNSUPPORTED_IMAGE_TYPE` / `IMAGE_TOO_LARGE` | 415 / 413 | null | The upload is not a JPEG or PNG, or is over 8 MB |
| `RATE_LIMITED`, `RESEND_TOO_SOON` | 429 | null | Too many tries. Wait `retry_after` seconds. Sign-in counts only failed attempts (per email and per address), and a correct password resets the email's count. Sign-up allows 30 new accounts an hour per address and limits failed attempts per email. |
| `NOT_FOUND` | 404 | null | Unknown ID or path |
| `RECEIPT_INVALID` | 400 | 88 | The store purchase couldn’t be confirmed, is for another app, or is an unknown product |
| `ACCOUNT_MISMATCH` | 409 | 88 | The purchase belongs to another ARCH account (see 6.2) |
| `BILLING_NOT_CONFIGURED` | 503 | 88 | Store billing isn’t set up on this server yet |
| `SERVER_ERROR` (any 5xx) | 500+ | 88 | Something went wrong on the server |

---

## 5. Changes in the final release (Spec Draft 3.2)

If you built against an earlier version, check these points.

1. **`finish` is now REQUIRED** on `POST /v1/tryon/render`, `/v1/tryon/intensities`, `/v1/tryon/compare`, `/v1/tryon/before-after` and `POST /v1/looks`. The values are `full` and `ombre`. If you leave it out, the response is 422 `VALIDATION_ERROR`.
2. **Ombre is not offered for Straight or Micro.** Sending `finish: ombre` with either style returns 422 `VALIDATION_ERROR` with `route_to: null`. Its `details` points at the `finish` field, and its message reads, for example, "Straight has no Ombre. Use the Full finish." Hide or disable the Ombre option for these two styles on screen 29.
3. **Her finish is remembered.** `GET /v1/styles` returns `remembered_finish`. Use it to preselect the Full or Ombre toggle on 29. Tapping Straight or Micro doesn't erase a remembered Ombre choice.
4. **Look names add " · Ombre"** when the finish is Ombre, for example "Arch · Defined · Dark Brown · Ombre". The caption on 29 is in `copy.caption_29`, for example "ARCH · DARK BROWN · OMBRE".
5. **Saved looks have no tag.** The EVERYDAY / OCCASION tag is gone from 37 and from rename.
6. **Rename and delete looks (50):** `PATCH /v1/looks/{id}` takes `name` only, from 1 to 60 characters. `DELETE /v1/looks/{id}` removes the look and its photos.
7. **Renewal date:** `GET /v1/me/entitlements` returns `renewal_date`. It is `null` when the membership is not set to renew, for example after cancellation.
8. **Skin tone or face shape change (55a):** `PATCH /v1/me/brow-profile` with `skin_tone`, `undertone` or `face_shape` re-runs her recommendation and library on the scan she already has. The response contains `refreshed`, which holds `rescan_needed: false`, the new `recommendation` and library page 1. **Don't send her to a new scan.**
9. **Scan Held (22a):** `GET /v1/me/brow-profile` returns `has_scan`, `last_scan_date` and `screen_22a` (the wording). `GET /v1/home` returns `scan_held`, which holds `has_scan`, `last_scan_date` and `try_on_starts_at`. When `has_scan` is true, try-on starts at **22a**, not 22. On 22a, CHOOSE A STYLE goes to 29 and "Scan again" goes to 25.
10. **Screens 40 and 41 are retired** by the spec. The flow is now 39 → 22 / 22a → 25 → 27. The endpoint for 41 stays live, marked `retired: true`, until the client confirms in writing. Don't build new UI on it.
11. **Copy now comes from the API.** The wording for 22a, 30 (Structured), 32 (Refine), 42 and 43 now comes from the API and matches the client's change list. Show the strings exactly as they come back, and don't hardcode them from the drawings.

---

## 6. Values the app sends

| Field | Allowed values |
|---|---|
| `style` | arch, structured, feathered, bold, straight, micro, sharp, rounded |
| `intensity` | understated, defined, deliberate |
| `mode` | refine (REFINE MINE), reshape (RESHAPE MINE) |
| `finish` | full, ombre (ombre is not allowed with straight or micro) |
| `colour` | blonde, light_taupe, taupe, light_brown, medium_brown, chestnut, dark_brown, soft_black |
| `face_shape` | oval, round, square, heart, diamond, oblong, triangle |

`GET /v1/catalogue` returns all of these lists with their display names. `colour`, `intensity` and `mode` are optional on try-on calls and on `POST /v1/looks`. If you leave them out, the server fills them from her brow profile or her scan, and `resolved_from` in the response says where each value came from. For `intensity` the order is:
1. the request;
2. the intensity she last chose (`remembered`);
3. her style direction from 17 (`style_direction`);
4. her scan.

If none of these exists, the answer is 422 `INTENSITY_REQUIRED`.

### 6.1 App ids and in-app purchase products

| | iOS | Android |
|---|---|---|
| Bundle / application id | `com.cbyg.arch` (App Store Connect, team `FTQ9GSY7QA`) | `com.cbygroyals.arch` |
| App-link file | `/.well-known/apple-app-site-association` lists `FTQ9GSY7QA.com.cbyg.arch` and `FTQ9GSY7QA.com.cbygroyals.arch` | `/.well-known/assetlinks.json`, served once the signing fingerprints are set |
| Monthly product id | `com.cbygroyals.arch.monthly` | `arch_monthly` |
| Annual product id | `com.cbygroyals.arch.annual` | `arch_annual` |

The iOS product ids keep the `com.cbygroyals` prefix. Apple doesn't require product ids to start with the bundle id. Create them in App Store Connect under the `com.cbyg.arch` app, exactly as written. The server checks that signed App Store transactions carry `bundleId: com.cbyg.arch`. Every id can be changed on the server (`ARCH_APPLE_BUNDLE_ID`, `ARCH_APPLE_PRODUCT_MONTHLY` / `_ANNUAL`, `ARCH_GOOGLE_PACKAGE_NAME`, `ARCH_GOOGLE_PRODUCT_MONTHLY` / `_ANNUAL`).

### 6.2 Purchases: account token, Sandbox, repeats

- **The app must send the account token with every purchase.** Read `app_account_token` from `GET /v1/me/entitlements`. On iOS, pass it as StoreKit's `appAccountToken`. On Android, pass it as `obfuscatedAccountId` in the Play billing flow. The server uses it to link the purchase to the right ARCH account.
- **Apple Sandbox purchases are accepted**, on both production (8010) and staging (8011). This covers TestFlight and Sandbox testers, and Google Play licence-tester purchases too. The server logs each one as a Sandbox purchase and answers 200 as normal.
- **Sending the same purchase again is safe.** If you send the same `signed_transaction` (same `transactionId`) or the same `purchase_token` again, you get the same subscription back with 200. The server never makes a duplicate, and never sends the trial email twice. Retry freely after a timeout.
- **A purchase belongs to one account.** If the purchase's account token is another ARCH account's, or that account already holds the subscription, the answer is 409 `{"code": "ACCOUNT_MISMATCH", "detail": "This purchase belongs to another account.", "route_to": "88"}`.
- **Google Play acknowledgement is done by the server.** Don't acknowledge the purchase in the app. A purchase that is already acknowledged counts as success.
- **Billing errors route to 88.** `RECEIPT_INVALID`, `ACCOUNT_MISMATCH` and `BILLING_NOT_CONFIGURED` always come back with `route_to: "88"`. A request with missing fields is still 422 `VALIDATION_ERROR` with `route_to: null`.

---

## 7. Frontend Rendering Requirements

These rules come from the client's review of the app on 19 November 2026 and from the specification (Draft 3.2, sections 2, 3 and 8). In the build the client reviewed, the tracing guide was a solid brown patch, Ombre was missing, and Bold ran past the ear. Each rule below must hold before the next client test.

### 7.1 Tracing

**Rule.** The frontend must render a thin golden line (not a solid brown patch) for the tracing guide. Use the new `/strokes` endpoint to get the line points.

- **Endpoint:** `GET /v1/tracing/sessions/{session_id}/strokes`. Call it after `POST /v1/tracing/sessions` (36a), before 73.
  - Members only: a free account gets 403 `MEMBERSHIP_REQUIRED` (route 64).
  - 409 `SCAN_REQUIRED` (route 22) when the session has no scan, for example after she deleted it.
  - 404 `NOT_FOUND` for an unknown session, or someone else's.
- **What it returns:** the guide for that session's look (style, intensity, mode, finish), placed on her own scan exactly as the try-on render places it.
  - `strokes`: every outline point of both brows, in drawing order, for example `{"x": 0.31, "y": 0.27, "brow": "right", "u": 0.42}`. Split the list by `brow`. Each brow is a closed outline: the top edge from head to tail, then the bottom edge from tail back to head.
  - `brows.right` / `brows.left`:
    - `outline`: the same points, each with `x`, `y`, `u`, `edge` (`"top"` or `"bottom"`), `s_ew`, `n_ew` and `add_zone`. Every point always has every field.
    - `centre_line`: points along the middle of the brow, with `x`, `y`, `u`, `thickness` and `opacity`. In Full, `opacity` is 1.0 all along.
    - `zones`: runs of add-zone points, each `{edge, u_from, u_to, kind}`. `kind` is `fill`, or `extension` past her own head or tail.
  - `right` is her anatomical right brow. That's landmarks 133/33, the eye on the image left of a non-mirrored photo. If the app uploads a mirrored selfie, it is on the image right.
  - `x`, `y` are fractions of her scan photo (0,0 top left).
  - `s_ew`, `n_ew` are the same points in that brow's eye-line frame, in eye widths. The eye width is the inner-to-outer corner distance, from the same scan landmarks as the corners. The origin is the inner eye corner, `s` runs toward the outer corner, and `n` runs up toward the brow.
  - Use `s_ew` / `n_ew` with the device's live face landmarks to keep the line on her brow as she moves (specification section 8: "The guide anchors to her brow and stays with it as she moves"). Measure the live eye width the same way: inner corner to outer corner.
- **How to draw it:** a thin gold line (`#C9A84C`) along each outline, with no fill.
  - SCULPT (Reshape mine) shows the full shape. The active brow carries the stronger line.
  - REFINE (Refine mine) shows only the add zones, and her natural brow gets no overlay. **The server marks the add zones from her scan.** Draw exactly the outline points with `add_zone: true` (the runs in `brows.<side>.zones`), and stop working them out on the device.
- **What the guide does while she draws** (stages 75-01 to 75-10 and 76-01 to 76-10):
  - aligned stretches take a heavier solid line, and a stroke that leaves the guide shows a thin dashed line that clears as soon as the stroke is back;
  - the client's November request colours these green (on the line) and red (off the line), on the segment nearest the pencil tip only. Confirm in writing that this replaces the spec's gold and rose;
  - no score and no percentages, ever.

  The on-screen lines for each stage are in specification section 8. Drift feedback depends on whether the app can see what she has drawn (specification question 5). If it can't, tell the client; don't invent a substitute.
- **Never:** a filled brown patch, a guide left floating when the face is lost (75c), or a guide drawn over her hand (75e).

**Backend confirmation (verified 24 November 2026).** The backend returns everything the app needs to draw a realistic thin gold guide line, for both modes and both finishes. This was checked on a real face photo for SCULPT and REFINE, Full and Ombre, with Arch, Bold and Feathered:
- `strokes` and `brows.right` / `brows.left` are always present.
- Each brow has 64 `outline` points (32 along the top edge, 32 along the bottom). Every point has `x`, `y`, `u`, `edge`, `s_ew`, `n_ew` and `add_zone`.
- Each brow has 24 `centre_line` points. Every point has `thickness` and `opacity`.
- `zones[]` lists the REFINE runs: draw only those as the thin gold line, never a patch.
- **Full:** `opacity` is 1.0 along the whole `centre_line`.
- **Ombre:** `opacity` rises from 0.28 at the head to 1.0 at the tail and never drops.
- **Bold:** no point runs past 1.80 eye widths, and every tail stays inside her face outline.
- Automated tests pin all of this: `tests/test_testflight.py` and `tests/test_client_review.py`.

The line looks real only if the app draws it as specified: thin, gold, unfilled, and anchored to the live landmarks with `s_ew` / `n_ew`. That drawing happens on the device.

**Smart Mirror fields (v10, 30 November 2026).** These support the client's full-screen live tracing: two steps per brow (1 SHAPE, then 2 FILL) with green / red feedback near the pencil tip. Every field is on every `/strokes` response, for both modes and both finishes. **How to build the UI is in `FRONTEND.md`.**

| Field | What it is | Used for |
|---|---|---|
| `brows.<side>.outline[].segment` | Segment id 0–15 in drawing order: top edge head→tail is 0–7, bottom edge tail→head is 8–15. Also on each `strokes[]` point. | Colouring only the stretch nearest the pencil tip |
| `brows.<side>.segments[]` | The 16 segments: `{id, edge, u_from, u_to}` | Tracking which stretches are traced |
| `brows.<side>.checkpoints[]` | 4 points: `head`, `arch_start`, `peak`, `tail`, with `order` 1–4, `u`, `x`, `y`, `s_ew`, `n_ew` | The numbered mini-map; the calibration dot on 74 |
| `brows.<side>.hair_strokes[]` | About 14 hair-stroke guides from head to tail, inside the outline, following natural growth. Each has `order`, `u`, `zone` (head / body / tail), `angle_deg` (in the eye-line frame), `length_ew`, `add_zone`, `opacity` (the Ombre ramp; 1.0 in Full) and 4 `points` from root to tip (`x`, `y`, `s_ew`, `n_ew`). | 2 FILL: one stroke shown at a time. REFINE shows only `add_zone: true`. |
| `brows.<side>.mm_per_ew` / `mm_source` | Millimetres in one of her eye widths, from the iris on her scan (a visible iris is about 11.7 mm). If the iris reading is implausible, it falls back to a typical 30 mm eye width (`typical_eye_width`). On the test photo: 26.7 and 27.2 mm. | Turning 1.5 mm / 2.5 mm into eye widths |
| `brows.<side>.max_tail_s_ew` | The furthest the tail may run (eye widths), where her face edge stops it. `null` if the face outline isn't visible at brow height. | Clamping the live overlay and the LENGTH + control on 74 |
| `tracing_tolerance` | `{"green_mm": 1.5, "red_mm": 2.5, "hold_ms": 200}`. Also in `GET /v1/config`. Can be changed on the server (`ARCH_TRACE_GREEN_MM`, `ARCH_TRACE_RED_MM`, `ARCH_TRACE_HOLD_MS`) without an app release. | The dead band and the debounce |
| `steps` | `shape`, then `fill` | The step label |

The pencil tip itself is tracked on the phone: MediaPipe Hand Landmarker, plus one calibration touch on 74 (`FRONTEND.md` section 5). Tests: `tests/test_smart_mirror.py`.

### 7.2 Ombre

**Rule.** The frontend must render the brow with visible hair strokes and a gradient fade (lighter at the head, darker at the tail). Do not use solid fill.

- The Full / Ombre toggle must be on **screen 29** (Style Selector), and only there. After 29, her finish carries through 30 to 36 and into the look she saves on 37. The client did not see this toggle in the build they reviewed. It is not a later "proposal": specification section 7 lists it as a requirement for 29.
- **Toggle, as specified:**
  - centred at the bottom of the preview, its bottom edge 10 pt above the preview's bottom edge;
  - visible size 176 × 36 pt, two segments of 88 × 36 pt, each with an 88 × 44 pt touch area;
  - fill `#080808` at 84%, a 1 pt gold border `#C9A84C`, labels 11 pt Montserrat SemiBold, gold on dark and dark on gold when selected;
  - shadow: black at 45%, 2 pt down, 6 pt blur.
- **Straight and Micro have no Ombre.** When she taps either, the toggle disappears and the preview and caption show Full. When she returns to a style with Ombre, the toggle comes back with her last finish. That finish is remembered for her account (`remembered_finish` in `GET /v1/styles`).
- **Caption on 29:** `ARCH · DARK BROWN · OMBRE` in Ombre, with no suffix in Full. The saved look's name adds ` · Ombre` (`Arch · Defined · Dark Brown · Ombre`).
- **Ombre must render as a gradient, not a flat block.** It is soft at the head and defined at the tail, in both modes, with visible hair strokes. The server's renders (`POST /v1/tryon/render` with `finish: ombre`) already draw it this way. For the live overlay and the tracing guide, take `centre_line[].opacity` from `/strokes`: it rises from about 0.28 at the head (`u` = 0) to 1.0 from 60% of the length to the tail. Use it as the stroke alpha.
- **Full** is drawn solid in shape, but still as hair strokes on her skin, not a sticker (specification section 3, rule 3).

### 7.3 Bold Style

**Rule.** The backend has shortened the length to fix the "past the ear" issue. Verify it fits on the face.

- Bold's length went from 2.06 to 1.80 eye widths (measurement file `arch_brow_measurements_v1.3.1.json`).
- The server also now keeps every style's tail inside her face outline at brow height, at least 0.15 eye widths in from the edge. On a turned face the length cut alone was not enough: on the test photo the right Bold tail still ended past the face edge until this check was added.
- Renders made before this change are not reused: the render cache was reset, so new try-on images use the new geometry. Looks saved earlier keep their saved images until she renders them again.
- **Verify** Bold, and every other style, on 29, 30, 32 to 34, 36 and 44, on at least three face types and with the head turned slightly. The tail must end inside the face, never toward the ear.
- If the library tiles on 29 (no scan) or the library on 89 to 94 are pre-made image files, this server change does not reach them. Check those images by eye too.

### 7.4 Realism (all live overlays: 29 to 37, 44, 73 to 77)

Specification section 3, in short:
- the overlay stays on her brow without lag, and doesn't shake when she holds still;
- it looks like hair on her skin, not a sticker, with soft edges, matching the light on her face;
- each brow follows its own side of the face;
- changes apply straight away without freezing the camera;
- if the face is lost, the overlay is removed cleanly.

The client compares the app with lipstick try-on apps: it must look real.

---

## 8. The screen map (01 to 147)

**Key:**
- **No backend:** the screen is static, native, or runs on the device (AR or drawing).
- **Retired:** removed by the client's spec. Don't build it.
- **Waiting:** blocked on an open client decision.

**About the 01 to 147 range:** the client's screen map (30 October 2026) and spec Draft 3.2 number screens only up to **94**. **Screens 95 to 147 do not exist in any document we have received**, so no endpoints exist for them. If the design files have screens in that range, send them to the backend team before building them. Screen 86 is also not in the map.

Unless a screen says otherwise, every call needs `Authorization: Bearer`.

### 01 to 13a · Start, accounts, guests

| Screen | Name | Endpoint(s) | Notes |
|---|---|---|---|
| 01 | Splash | No backend | |
| 02 | Before We Begin · Biometric Notice | `POST /v1/consent` (type `biometric_notice`, four boxes), `GET /v1/consent/status` | Send `X-Install-Id`. Comes before sign-up, so no token is needed. |
| 03 | Brand Manifesto | No backend | |
| 04 | New or Returning | No backend | |
| 05 | Create Account | `POST /v1/auth/register`, `POST /v1/auth/apple`, `POST /v1/auth/google` | Success → `next_screen` (14) |
| 06 | Create Account · Error State | Error from `POST /v1/auth/register`: 422 `VALIDATION_ERROR` with `details` | Stay on the screen and show the field errors |
| 07 | Account Already Exists | Error from `POST /v1/auth/register`: 409 `EMAIL_REGISTERED` → 07 | |
| 08 | Sign In | `POST /v1/auth/login`, `POST /v1/auth/apple`, `POST /v1/auth/google` | → `next_screen` 14, 20 or 21; or 11 for two-factor |
| 09 | Forgot Password | `POST /v1/auth/password/forgot` | |
| 10 | Reset Link Sent | `POST /v1/auth/password/forgot` (Send again), `POST /v1/auth/password/reset` (from the link) → 08 | The email link is `https://api.cbygroyals.com/reset-password?token=<token>`. With app links set up, it opens the app: read `token` and show "set new password". In a desktop browser it opens a small web form. |
| 11 | Two-Factor Auth | `POST /v1/auth/2fa/verify`, `POST /v1/auth/2fa/resend` | Resend has a 30-second wait. The code locks after 5 wrong tries. |
| 12 | Guest Home | `GET /v1/home` with `X-Guest: true` | No token |
| 12a | Guest Try-On Preview | `GET /v1/styles` | No token |
| 13 | Scan Gate | Shown when an error has `route_to: "13"` (`ACCOUNT_REQUIRED`); after sign-up, `POST /v1/onboarding/complete` with `carry_style` → 29 | |
| 13a | Account Gate (Looks and Profile) | Shown when an error has `route_to: "13a"` | |

### 14 to 21 · Onboarding and home

| Screen | Name | Endpoint(s) | Notes |
|---|---|---|---|
| 14 | Skin Tone + Goal | `GET /v1/onboarding/options`, `PUT /v1/onboarding/skin-tone-goal` | |
| 15 | Skin Tone Confirmation | `screen_15` in the response to the PUT above; CONFIRM → `POST /v1/onboarding/confirm-tone` | |
| 16 | Style Direction | `PUT /v1/onboarding/direction` | `direction: null` means skip → 18 |
| 17 | Direction Confirmation | `screen_17` in the response to the PUT above | |
| 18 | Onboarding Complete | `POST /v1/onboarding/complete` | |
| 19 | Home (New User) | `GET /v1/home` → `screen: "19"` | |
| 20 | Home (Returning User) | `GET /v1/home` → `screen: "20"` | |
| 21 | Personalised Returning Welcome | `GET /v1/home` → `screen: "21"` with her last look; RE-APPLY → `GET /v1/looks/{id}` | Home also returns `scan_held`, which decides whether try-on goes to 22 or 22a |

### 22 to 38 · Try-on

| Screen | Name | Endpoint(s) | Notes |
|---|---|---|---|
| 22 | Face Scan Intro | `GET /v1/styles` ("Browse styles directly" → 29) | Shown only when she has **no** scan |
| **22a** | **Scan Held** (new in Draft 3.2) | `GET /v1/me/brow-profile` → `has_scan`, `last_scan_date`, `screen_22a`; or `GET /v1/home` → `scan_held` | Shown instead of 22 whenever `has_scan` is true. CHOOSE A STYLE → 29; Scan again → 25. |
| 23 | Camera + Face Scan Consent | `GET /v1/consent/status` (shown only when `show_screen_23` is true); ALLOW CAMERA → `POST /v1/consent` (type `face_scan`) | |
| 24 | Camera Settings | No backend (iOS Settings) | |
| 25 | Scanning Active | `POST /v1/scans` (multipart `photo`, JPEG or PNG, at most 8 MB) | Errors go to 26 or 84 |
| 26 | Face Not In Frame | Shown when an error has `route_to: "26"` | |
| 27 | Scan Complete | Scan response `screen_27`, `before_images.face`, `recommendation`; also `GET /v1/scans/{id}` | `GET /v1/scans/{id}` and `GET /v1/scans/latest` now return `before_images` too, so 27 and 43 can be rebuilt after a restart |
| 28 | Post-Scan Discovery | Scan response `screen_28`; also `GET /v1/scans/{id}` | Brow-shape wording is waiting (client question 6) |
| 29 | Style Selector | `GET /v1/styles?scan_id=` (includes `remembered_finish`), `GET /v1/colours?scan_id=`, preview = `POST /v1/tryon/render` → `images.brow`, caption = `copy.caption_29`. With no scan: `GET /v1/library?style=&tone=` | **The Full / Ombre toggle is on this screen only** (section 7.2: size, position, and the gradient Ombre render). Ombre is disabled for Straight and Micro. |
| 30 | Style Applied | `POST /v1/tryon/render` → `images.face`, `copy.style_applied`. The REFINE / RESHAPE toggle sends the same call with a different `mode`. | `finish` is required |
| 30a | Mode Introduction | `show_mode_intro_30a` in the render response; copy from `GET /v1/modes`; GOT IT → `POST /v1/me/flags` with `mode_intro_seen: true` | Shown once per account |
| 31 | Intensity Selector | `POST /v1/tryon/intensities` → `items[].images.eyes`; copy from `GET /v1/intensities` | `finish` is required |
| 32 | Intensity · Understated | `POST /v1/tryon/render` with `intensity: understated` → `copy.intensity_screen` | |
| 33 | Intensity · Defined | Same call, with `intensity: defined` | |
| 34 | Intensity · Deliberate | Same call, with `intensity: deliberate` | |
| 35a | Two Looks · Selection | Thumbnails from `POST /v1/tryon/intensities` | |
| 35b | Two Looks · Comparison | `POST /v1/tryon/compare` with `intensities: [a, b]` | `finish` is required |
| 36 | This Is Your Look | `POST /v1/tryon/render` → `copy.caption`, `copy.editorial_title`; when opened from a saved look: `GET /v1/looks/{id}`; TRACE THIS LOOK → 36a | |
| 36a | Before You Trace | `POST /v1/tracing/sessions` with `look_id`, or with `scan_id` and `style` → 73 | Members only (free accounts → 64) |
| 37 | Save Look | `POST /v1/looks` (name defaults to the caption) | `finish` is required. **No tag.** Members only (free accounts → 64). |
| 38 | Saved Confirmation | `screen_38` in the `POST /v1/looks` response | |

### 39 to 49c · Recommendation and the tracing guide

| Screen | Name | Endpoint(s) | Notes |
|---|---|---|---|
| 39 | Recommendation Intro | `GET /v1/me/brow-profile` → `has_scan` | Then → 22 or 22a → 25 → 27 |
| 40 | Reading Face | **Retired** (Draft 3.2) | Don't build |
| 41 | Your Result | **Retired** (Draft 3.2). `GET /v1/recommendations` stays live with `retired: true`. | Kept until the client confirms. Don't build new UI. |
| 42 | Why This Shape (View 1) | `GET /v1/recommendations/{style}` → `screen_42` | Client copy for all seven face shapes. `points` is `null` for styles that have no client copy. |
| 43 | Why This Shape (View 2) | `GET /v1/recommendations/{style}` → `screen_43` (headline, body, tagline, outline image on her photo) | |
| 44 | The Difference | `POST /v1/tryon/before-after` | `finish` is required |
| 45 | Tracing Guide Intro | No backend | |
| 46 | Draw | No backend (drawing on the device) | |
| 47 | Erase | No backend | |
| 48 | Reset | No backend | |
| 49 | Guide Complete | SHARE → `POST /v1/looks/{id}/share-image` once saved | |
| 49a | Save Guide | `POST /v1/guides` (multipart: `strokes` JSON, `name`, `image`) | Members only |
| 49b | Guide Saved | `screen_49b` in the `POST /v1/guides` response; `GET /v1/looks?tab=traced` | |
| 49c | Tracing Unavailable | No backend (shown when the device reports `tracking_failed`) | |

### 50 to 60 · My Looks and profile

| Screen | Name | Endpoint(s) | Notes |
|---|---|---|---|
| 50 | My Looks (Populated) | `GET /v1/looks?tab=all\|traced\|previewed`; rename → `PATCH /v1/looks/{id}` with `name`; delete → `DELETE /v1/looks/{id}` | Rename sends only `name` (1 to 60 characters) |
| 51 | My Looks (Empty) | `GET /v1/looks` → `screen: "51"`, `is_member`, `membership_line` → 64, `create_new_to` (29 or 22) | |
| 52 | Share This Look | `POST /v1/looks/{id}/share-image` | Save and share sheets are native |
| 53 | Profile Home | `GET /v1/me` (name, "With us since", `membership.badge`) | |
| 54 | My Account (Edit) | `GET /v1/me`, `PATCH /v1/me` (changing email needs `current_password`); `membership` holds plan, renewal and payment method | Change Password: `POST /v1/me/password` |
| 55 | Brow Profile | `GET /v1/me/brow-profile` → `screen: "55"` | |
| 55a | Brow Profile · Editable | `PATCH /v1/me/brow-profile` with any of `preferred_style`, `preferred_colour`, `face_shape`, `skin_tone`, `undertone` | A skin tone or face shape change returns `refreshed`. **No new scan.** |
| 55b | Delete my face scan · Step 1 | No backend | |
| 55c | Delete my face scan · Step 2 | `DELETE /v1/me/face-scan` with `remove_photographs` true or false | |
| 55d | Done · photographs removed | Response to the call above, `screen: "55d"` | |
| 55e | Done · photographs kept | Response to the call above, `screen: "55e"` | |
| 55f | Brow Profile · no scan | `GET /v1/me/brow-profile` → `screen: "55f"`, `has_scan: false` | |
| 56 | Preferences | `GET /v1/me/preferences`, `PATCH /v1/me/preferences` | |
| 57 | Language & Region | `PATCH /v1/me/preferences` with `language` (six languages) | **Waiting.** We were asked to make sure no endpoint maps to 57, but the spec retires 40 and 41, not 57. The endpoint stays until the client confirms. Don't remove this screen yet. |
| 58 | Help & Support | No backend (static menu) | |
| 59 | Contact Us | `POST /v1/support/messages` | |
| 60 | About ARCH | No backend | |

### 61 to 72 · Information pages and membership

| Screen | Name | Endpoint(s) | Notes |
|---|---|---|---|
| 61 | How ARCH Works | No backend | |
| 62 | Terms of Use | No backend | |
| 63 | Membership Standing | `GET /v1/me/entitlements` → `screen_63`, `renewal_date` | |
| 64 | Membership Gate (Unlock) | `GET /v1/me/entitlements` → `offer`; `GET /v1/config` (prices) | Every `MEMBERSHIP_REQUIRED` error routes here |
| 65 | Phone Number (Trial Start) | `POST /v1/me/phone`, `POST /v1/me/phone/verify` → 67 | |
| 66 | Payment Details (web) | `POST /v1/billing/web/checkout` returns **503** (no web provider chosen yet); Restore purchase → `POST /v1/billing/restore` | Waiting on the web payment provider |
| 67 | Free Trial Begun | After the native store sheet: `POST /v1/billing/apple/verify` with `signed_transaction`, or `POST /v1/billing/google/verify` with `purchase_token` → `screen_67` | Pass `app_account_token` to the store |
| 68 | Payment Failed | `GET /v1/me/entitlements` → `screen_68` (days of grace left) | |
| 69 | Update Payment | Not built (store users update in the store) | Waiting on the web payment provider |
| 70 | Cancellation Retention | No backend (native manage-subscriptions sheet; CONTACT US → 59) | |
| 71 | Cancel Membership | `GET /v1/me/entitlements` → `screen_71` | The store cancel itself is native |
| 72 | Membership Cancelled | `GET /v1/me/entitlements` → `screen_72` | |

### 73 to 77 · Live tracing (runs on the device)

| Screen | Name | Endpoint(s) | Notes |
|---|---|---|---|
| 73 | Setup Check | No backend (AR). Fetch the guide line now: `GET /v1/tracing/sessions/{id}/strokes` | Session created on 36a. **BEGIN on 36a opens the live camera here.** Full-screen Smart Mirror: `FRONTEND.md` |
| 73a | Setup light too low | No backend (AR) | |
| 74 / 74a | Position & Adjust (portrait / landscape) | No backend (AR) | Pencil calibration on checkpoint 1. The LENGTH + control is clamped to `max_tail_s_ew` (`FRONTEND.md` 4.4, 5.2). |
| 75-01 to 75-10 | SCULPT stages | `PATCH /v1/tracing/sessions/{id}` with `stage`; guide line from `/strokes` | 1 SHAPE then 2 FILL per brow, with green / red on the nearest segment (7.1, `FRONTEND.md` 6 to 8). Stages only move forward. |
| 75a | Interrupted | No backend | |
| 75b / 75c / 75e / 75f | Light low, tracking lost, hand occlusion, recovery | No backend (AR). Report failures with `PATCH /v1/tracing/sessions/{id}` and `event: tracking_failed` → 49c | |
| 75d | Exit Confirmation | LEAVE SESSION → `POST /v1/tracing/sessions/{id}/leave` → 36 | |
| 75g | Landscape tracing | No backend | |
| 76-01 to 76-10 | REFINE stages | `PATCH /v1/tracing/sessions/{id}` with `stage`; guide line from `/strokes` | Add zones only: `add_zone` outline points in SHAPE, `add_zone` hair strokes in FILL (7.1, `FRONTEND.md`) |
| 77 | Tracing · Completion | FINISH → `POST /v1/tracing/sessions/{id}/complete`; SAVE LOOK → `POST /v1/tracing/sessions/{id}/save` | |

### 78 to 94 · Deletion, notifications, errors, library

| Screen | Name | Endpoint(s) | Notes |
|---|---|---|---|
| 78 | Delete My Account | No backend (static); DELETE MY ACCOUNT → 79 | |
| 79 | Deletion Confirmation Modal | `POST /v1/me/delete` with `confirm: true` → 80 | |
| 80 | Deletion Underway | Response to the call above: purge date and `email_sent` | Hide the email line when `email_sent` is false. It is false when email isn't set up on the server or the address is a test address. Signing in within 14 days cancels the deletion. |
| 81 | Sign Out Modal | `POST /v1/auth/logout` → 08 | |
| 82 | Notification Priming | YES, KEEP ME INFORMED → native dialog (83), then `POST /v1/devices` with `platform`, `push_token` and `permission` | |
| 83 | Native OS Permission Dialog | No backend (native) | |
| 84 | Scan Lighting Error | Shown when an error has `route_to: "84"` (`LOW_LIGHT`) | |
| 85 | Scan Slow | No backend (app timeout) | |
| 86 | Not in the screen map | None | |
| 87 | Between Connections | No backend (app offline state) | |
| 88 | Generic Error | Shown when an error has `route_to: "88"` (any 5xx) | |
| 89 | The Library · page 1 of 6 | `GET /v1/library?tone=&finish=&page=1`, `GET /v1/library/editorial` | Images are not hosted yet (see section 3). Library page 1 is also refreshed after a skin tone change on 55a. |
| 90 | The Library · page 2 of 6 | `GET /v1/library?page=2` | |
| 91 | The Library · page 3 of 6 | `GET /v1/library?page=3` | |
| 92 | The Library · page 4 of 6 | `GET /v1/library?page=4` | |
| 93 | The Library · page 5 of 6 | `GET /v1/library?page=5` | |
| 94 | The Library · page 6 of 6 | `GET /v1/library?page=6` | |

### 95 to 147

No screens in this range appear in the client's screen map or in spec Draft 3.2, so **no endpoints exist for them**. If the design files contain screens numbered 95 to 147, share them with the backend team before building them.

### Calls used on any screen

| Purpose | Endpoint |
|---|---|
| Refresh an expired access token | `POST /v1/auth/refresh` |
| Prices, refund wording, feature flags, `tracing_tolerance` | `GET /v1/config` |
| All styles, colours, intensities, modes and face shapes with display names | `GET /v1/catalogue` |
| Her membership tier and renewal date | `GET /v1/me/entitlements` |

---

## 9. Open items that affect the frontend

| Item | Effect on the app |
|---|---|
| Screen 57 removal | Waiting for the client to confirm. Keep the screen. |
| Screen 41 | Retired, but the endpoint stays until the client's written confirmation |
| Screen 30 copy for the seven styles other than Structured | The current wording is provisional and will change on the server. No app change is needed. |
| Screen 28 brow-shape and symmetry wording | Waiting on the client (question 6). Comes from the API. |
| Screen 43 outlines | One face-outline image is drawn for every face shape. The client may ask for seven shape-specific outlines. |
| Library images (89 to 94, 29 with no scan) | Not hosted yet. Show placeholders. |
| Web payments (66, 69) | No provider chosen. Checkout returns 503. |
| Email and SMS | Two-factor codes and reset links are emailed, and phone codes go through Twilio once its keys are set. If a two-factor or phone code can’t be sent, the answer is 503 `EMAIL_NOT_SENT` or `SMS_NOT_SENT` (route 88). Every other email (reset link, deletion, contact, membership) goes out just after the reply, so those calls never wait on the mail server. `@example.com` addresses are never emailed. |
| HTTPS | The API is still plain HTTP on an IP address. iOS needs HTTPS on a domain. This is an infrastructure action (nginx, certificate, Cloudflare DNS), written out in `BACKEND_FIXES.md` Round 6. It is not done yet. |
| `/strokes` | Live on production (8010) without the v10 Smart Mirror fields. Both ports need this commit deployed (10.3) before the app can use `segments`, `checkpoints`, `hair_strokes`, `mm_per_ew`, `max_tail_s_ew` and `tracing_tolerance`. On staging (8011), `/strokes` answers 404 until it is updated. |
| Smart Mirror pencil tip | The tip is estimated from the hand (MediaPipe) on the phone. Its real error must be measured on devices before the client sees green / red. The band can then be tuned on the server. See `FRONTEND.md` 5. |
| Stroke detection (75-02 to 75-06) | Telling her when her real pencil stroke leaves the guide needs the app to see what she has drawn. Nothing in the current stack does that (specification question 5). Waiting on a client decision. Don't fake the indicator. |
| Finger-drawn guide (45 to 49c) | Kept only as the 49c fallback: open it only after `tracking_failed`. Waiting on the client's written answer. |
| Wording | User-facing strings use the typographic apostrophe (’). Show them as they come back. |
| Apple and Google sign-in, store purchases, push notifications | The code is built, but it has not been tested against the live stores. It needs the client's store credentials. |

---

## 10. Status of every `BACKEND_FIXES.md` item (23 November 2026)

**Summary.**
- Every item in `BACKEND_FIXES.md` that the backend can do in code is done and tested: 135 automated tests pass.
- Three gaps were found and fixed on 23 November (10.1).
- What's left is outside the code (10.4): deploying to the server, HTTPS, the client's store keys and Android fingerprint, the library images, the Twilio keys, and two product decisions for the client.

### 10.1 Fixed on 23 November 2026 (commit `f9d408c`)

| Item | Problem found in the code | Fix |
|---|---|---|
| Round 2, item 10: email must not hold up the reply | The frontend saw fast replies only because the mail server was failing fast. With working email, forgot-password, deletion, contact and membership calls waited for the mail server, and the reply time showed which emails have an account. | Every email except the two-factor code is now queued and sent just after the reply. The two-factor code is still sent first, and still answers 503 `EMAIL_NOT_SENT` if the send fails outright. Mail server timeout: 10 seconds (was 15). |
| Round 5, item 22, and the Round 6 note: the server must acknowledge every Play purchase within 3 days | Purchases were acknowledged only when the app called verify. A purchase first seen through a Google notification was never acknowledged, and a failed acknowledgement was never retried. Google refunds either one after 3 days. | Purchases arriving through Google notifications are acknowledged. Failed acknowledgements are retried every hour within the 3-day window. "Already acknowledged" counts as success. |
| Scheduled jobs (they affect items 79/80, 68, 72 and the Play retry) | The 14-day account purge, the retention sweep, trial-ending and renewal reminders only ran from a dev-only call that production refuses. On production they never ran. | They now run inside the server every 60 minutes on production and staging (`ARCH_JOBS_INTERVAL_MINUTES`). One failing job never stops the others. |
| Screen 80 `email_sent` | Reported whether the send succeeded, which meant waiting for it. | Now says whether the email will really be sent: email is set up on the server, and the address isn't a test address. |

### 10.2 Every item, one by one

| Round · item | Status | Detail |
|---|---|---|
| 6 · 25 `/strokes` | **Done in code. Live on 8010; 8011 needs the deploy.** | Fields as in 7.1. The four field questions are answered there: `right` is anatomical; `u`, `edge`, `s_ew`, `n_ew` and `add_zone` are on every point; the eye width is inner to outer corner; Full opacity is 1.0. |
| 6 · 26 REFINE add zones | **Done** | The server marks them: `add_zone` on each point, and `zones[]` per brow. |
| 6 · 27 / 3 · 16 missing body → `"field": "body"` | **Done in code.** 8011 needs the deploy. | Handover section 1 documents the grant-membership body. |
| 6 · 27 / 5 · 24 billing errors → `route_to: "88"` | **Done. Live on 8010**; 8011 needs the deploy. | Field errors (422) keep `route_to: null`. |
| 6 · app note: the server acknowledges Play | **Done** (10.1) | |
| 6 · app note: screen 29 retries with `defined` | Nothing for the server | `INTENSITY_REQUIRED` is documented in 4.3. |
| 6 · app note: tracing stages 01, 07, 08, 10 | **Works as is** | Stages may be skipped, but only forward. FINISH needs stage 10. |
| 6 · recheck: deploy 8011 | **Not done: needs the server login** | 10.3 |
| 5 · 19 billing keys | **Waiting on the client** | Apple: the In-App Purchase key (`.p8`, Key ID, Issuer ID) and Apple's root certificate (`ARCH_APPLE_ROOT_CA_PATH`). Google: the service-account JSON (`ARCH_GOOGLE_SERVICE_ACCOUNT_JSON`). Until then, verify answers 503 `BILLING_NOT_CONFIGURED` (route 88). |
| 5 · 20 Sandbox / TestFlight accepted | **Done** | Production and Sandbox are both accepted. Sandbox purchases are logged. 6.2 |
| 5 · 21 verify and restore idempotent | **Done** | The same purchase twice gives the same subscription: no duplicate, no second email. Another account's purchase: 409 `ACCOUNT_MISMATCH`, "This purchase belongs to another account.", `route_to: "88"` (the code we chose). |
| 5 · 22 Play "already acknowledged" = success | **Done** (and 10.1) | |
| 5 · 23 store notification URLs | **Waiting on HTTPS** | Apple: `https://api.cbygroyals.com/v1/webhooks/apple`. Google RTDN: `…/v1/webhooks/google`. |
| 5 · 19 Nov recheck: both iOS ids in the app-link file | **Intended and live on 8010** | It lists `FTQ9GSY7QA.com.cbyg.arch` and `FTQ9GSY7QA.com.cbygroyals.arch`. 8011 still has the old file until it's deployed. |
| 4 · 17 app-link file | **Done. Live on 8010** | iOS reads it only over HTTPS, so it waits on 10.4 too. |
| 4 · 18 iOS bundle id `com.cbyg.arch` | **Done** | Android stays `com.cbygroyals.arch`. 6.1 |
| 4 · product ids | **Done** | iOS `com.cbygroyals.arch.monthly` / `.annual`; Android `arch_monthly` / `arch_annual`. 6.1 |
| 3 · 14 two-factor 503 | **Fixed. Live on 8010** (the QA account now gets `two_factor_required: true`); 8011 needs the deploy | Two causes: the Gmail app password had been revoked (a new one now works, checked 23 November), and `@example.com` addresses are now skipped instead of failing. QA needs a real mailbox to receive the code. |
| 3 · 15 `intensity` optional on save | **Done** | Taken from her last choice, then her style direction, then her scan. `INTENSITY_REQUIRED` only if none exists. 6 and 4.3 |
| 2 · 10 email in the background | **Done** (10.1) | |
| 2 · 11 bundle id | Superseded by 4 · 18 | |
| 2 · 12 Android `assetlinks.json` | **Waiting on the mobile team** | Set `ARCH_ANDROID_CERT_SHA256` to the Play App Signing SHA-256. Until then the file answers 404. |
| 2 · 13 staging server | **Done** | `http://2.25.159.7:8011`, dev tools on, rate limits off. Section 1 |
| 1 · 1 500s under concurrent reads | **Done** | WAL, a 5-second lock wait, one connection per thread, no writes in GETs. Tested with concurrent bursts. |
| 1 · 2 dev endpoints on production | **Done** | 404 on production, available on staging. |
| 1 · 3 `reset-test-user` | **Done** | Keeps the account and password, and resets onboarding, scans, looks and flags. |
| 1 · 4 rate limits | **Done** | Only failed sign-ins count. Sign-up allows 30 an hour per address. Every limit is configurable, and limits are off on staging. |
| 1 · 5 HTTPS and a domain | **Infra action, not done** | 10.4 |
| 1 · 6 email and SMS | **Email done. SMS waits on the Twilio keys** | `TWILIO_ACCOUNT_SID`, `TWILIO_AUTH_TOKEN`, `TWILIO_PHONE_NUMBER` |
| 1 · 7 reset link and app links | **Done** | `<ARCH_PUBLIC_BASE_URL>/reset-password?token=…`, a web form for desktop browsers, and the app-link files. |
| 1 · 8 response consistency | **Done** | `before_images` on `GET /v1/scans/{id}`, the same URL form for `diagram_url`, typographic apostrophes. |
| 1 · 9 library images | **Waiting on the client's image set** (F20) | `url_512` / `url_1254` stay `null` until the images are hosted and `ARCH_LIBRARY_CDN_BASE` is set. |
| 1 · 9 sign-out on password change | **Confirmed** | Other devices' refresh tokens stop working. A test covers it. |

### 10.3 Deploying (needs the server login)

The backend machine has no login to `2.25.159.7`, and nothing has been pushed yet. After the commits reach the server:

```bash
cd <repo>/arch-styling-backend && git pull
.venv/bin/pip install -r requirements.txt
# restart production (port 8010, ARCH_ENV=production) and staging (./run_staging.sh, port 8011)
curl -s http://2.25.159.7:8011/openapi.json | grep -c '/strokes'     # 1 when staging is updated
```

- **Email password:** put the working Gmail app password (`SMTP_PASS`) in both servers' `.env`.
- **Workers:** run one uvicorn worker per port, so the scheduled jobs run once.

### 10.4 Outside the code

| What | Who | Notes |
|---|---|---|
| Deploy to 8010 and 8011 | Whoever has the server login | 10.3 |
| HTTPS on `api.cbygroyals.com` (and `staging-api`) | Server admin and Cloudflare | Cloudflare: A records `api` and `staging-api` → `2.25.159.7`, set to "DNS only". nginx on 443 proxies to `127.0.0.1:8010` and `:8011`, with a Let's Encrypt certificate, `client_max_body_size 10m`, and `X-Forwarded-For` set to `$remote_addr`. Then set `ARCH_PUBLIC_BASE_URL` to the HTTPS address. Needed for iOS, app links and the store notifications. |
| Apple and Google billing keys | Client | 10.2, round 5 · 19 |
| Android signing fingerprint | Mobile team | 10.2, round 2 · 12 |
| Twilio keys | Client | 10.2, round 1 · 6 |
| Library images | Client | 10.2, round 1 · 9 |
| Stroke detection (75-02 to 75-06, Ombre shading hints) | **Client decision** | Seeing her real pencil strokes needs a partner AR / vision engine. The current stack can't do it, and nothing fakes it. |
| Finger-drawn guide (45 to 49c) | **Client decision** | Backend position: keep it only as the 49c fallback after `tracking_failed`. Confirm in writing. |

---

## 11. TestFlight verification (24 November 2026)

The client's TestFlight test covers every screen, and tracing (73 to 77) most of all. Before it, every backend call that screens 12 to 94 make was run end to end in one member's journey on a real face photo. The run used the staging settings and the code in this commit. No backend bug was found, and no endpoint is missing.

### 11.1 Verified and ready for TestFlight

| Screens | Calls checked | Result |
|---|---|---|
| 02, 12, 12a, 13, 13a | consent (four boxes), guest home, guest styles, guest gate | **Verified and ready for TestFlight** |
| 05 to 11 | register, field errors (422), email exists (409 → 07), login, forgot password | **Verified and ready for TestFlight** |
| 14 to 21 | onboarding options, skin tone and goal, confirm tone, direction, complete, home 19 / 20 / 21 | **Verified and ready for TestFlight** |
| 22 to 28, 22a | scan consent, scan upload, `GET /v1/scans/{id}` with `before_images`, `GET /v1/scans/latest`, brow profile `has_scan` | **Verified and ready for TestFlight** |
| 29 to 36 | styles with `remembered_finish`, colours, render in Full and Ombre, Ombre on Straight or Micro → 422, Refine and Reshape, 30a flag, intensities (3), 32 to 34, compare, before image | **Verified and ready for TestFlight** |
| 37, 38, 50 to 52 | free account → 403 route 64; member: save look, list (all, traced), open, rename, share image, delete | **Verified and ready for TestFlight** |
| 39, 42 to 44 | recommendations (41 still answers, `retired: true`), why this shape, before and after | **Verified and ready for TestFlight** |
| **36a, 73 to 77** | session from a look or from a scan, `/strokes` (7.1), stages forward only, events (light low, tracking lost), complete, save look, leave (75d → 36) | **Verified and ready for TestFlight**: every mode, finish and style above |
| 45 to 49c | save guide, list guides, TRACED tab | **Verified and ready for TestFlight** |
| 53 to 60 | me, edit me, edit brow profile (no new scan), preferences, language, contact, delete face scan (55c → 55e, then 55f) | **Verified and ready for TestFlight** |
| 63, 64, 71, 72 | entitlements with `offer.products.apple` and `app_account_token`, config prices | **Verified and ready for TestFlight** |
| 78 to 82 | delete account (79 → 80), sign out, device registration (82) | **Verified and ready for TestFlight** |
| 89 to 94 | library pages 1 to 6, editorial | **Verified and ready for TestFlight**. Images are still placeholders (11.2). |
| Ombre render | `POST /v1/tryon/render`, measured in the pixels | **Verified**: the Ombre head is about 27 to 30 grey levels lighter than Full, and the tail is the same. It is a gradient, not a flat block. |
| Full render | Same | **Verified**: solid along the whole brow. |
| Bold | 1.80 eye widths, tail kept inside the face outline | **Verified**: on the test photo, the tails end at 1.48 and 1.73 eye widths. |
| `POST /v1/dev/grant-membership` | Staging and production settings | **Verified**: 200 on staging. On production it answers 404 and is not listed in Swagger. |

Test suite: 146 passed with a face photo (`ARCH_TEST_PHOTO`), and 125 passed (21 skipped) without one.

### 11.2 Not ready, and outside the backend code

These won't work on TestFlight, and no backend change can fix them. Tell the client before the test.

| What she will see | Why | Who |
|---|---|---|
| Buying a membership on 64 fails, or the products don't load | The products aren't served by App Store Connect yet, and the Apple keys aren't on the server: verify answers 503 `BILLING_NOT_CONFIGURED` (route 88) | Client (App Store Connect, keys) |
| Library and no-scan 29 images are placeholders | The image set isn't hosted | Client |
| Phone code on 65 doesn't arrive | No Twilio keys (503 `SMS_NOT_SENT`, route 88) | Client |
| No live stroke detection on 75-02 to 75-06 | Needs a vision engine that can see her pencil strokes | Client decision |
| Web payment 66 / 69 | No web provider | Client decision |

### 11.3 Before the client's test: which server the build uses

Tracing (36a to 77), saving looks (37) and saving guides (49a) are for members only. Store purchases can't succeed yet (11.2), so the client can only become a member through `POST /v1/dev/grant-membership`, and that call only exists on staging. As a result:

- **TestFlight build pointing at 8010 (production):** `/strokes` is live there, but she can't get past the 64 gate, so she can't reach 36a or 73 to 77.
- **TestFlight build pointing at 8011 (staging):** the app (or QA) can call `grant-membership`, but 8011 still runs code from before 19 November. On that code `/strokes` answers 404, and so do the other changes listed in section 10.

**To show tracing tomorrow:**
1. Deploy this commit to 8011 (10.3).
2. Point the TestFlight build at `http://2.25.159.7:8011`.
3. Call `POST /v1/dev/grant-membership` with `{}` once for her account.

Check that 8011 is updated with `curl -s http://2.25.159.7:8011/openapi.json | grep -c '/strokes'`: it prints 1. Production stays as it is, with no membership bypass.

---

## 12. Client review 1 (Build 7, 29 November 2026): backend changes

The frontend items are at the top of `FRONTEND.md`.

| Change | Detail |
|---|---|
| Designed emails | The client's templates in `06-emails/` are sent as HTML + text, with subject and preheader taken from the sheet: 01 welcome (new, on sign-up), 02 code (two-factor), 03 password reset, 04 password changed (new; reset and Change Password), 06 deletion requested, 14 email changed (new; old and new address), 19 account restored (new; sign-in during the 14 days), 11 payment failed and 12 cancelled (App Store and web). If a template or a value is missing, the plain-text version is sent instead, so a `{{token}}` never reaches her. |
| Not wired yet | Trial started / ending (05, 08), renewal reminders (16, 17) and the web-only 09, 10, 18 need `plan_price` as the store actually charged it. They stay plain text until the store keys are set. 07 (deletion confirmed), 13, 15 and 20 have no trigger yet. |
| Server settings for email | `SMTP_FROM`: a `@cbygroyals.com` mailbox (today it is a Gmail address). `ARCH_LEGAL_ADDRESS`: the postal address for every email footer, **from the client** (blank until then). `ARCH_EMAIL_ASSET_BASE_URL`: defaults to `<ARCH_PUBLIC_BASE_URL>/email-assets`, which serves the monogram; it must be HTTPS once the domain is live. `ARCH_APP_OPEN_URL`, `ARCH_SIGNIN_URL`: default to `/open` and `/signin` on the API, both listed in the app-link file. |
| `POST /v1/auth/email-check` | 07: `{"email"}` → `{"available", "issue", "route_to"}`. Limited to 20 checks per 15 minutes per address. |
| `GET /v1/config` | Adds `terms_url` (`https://cbygroyals.com/terms`, `ARCH_TERMS_URL`). 02 and 53 open it in the browser. |
| 08a | Wrong sign-in: "Email or password is incorrect." |
| 21, 50 | `saved_line` ends "· Refine mine" / "· Reshape mine" (sentence case). |
| 30 | `copy.style_applied.body` differs by mode for every style (provisional copy for the seven non-Structured styles, following the client's Structured pattern). |
| Pictures | `face`, `eyes` and `brow` crops keep their exact shape when the face is near the photo edge (slid inside, never clipped). Softness comes from the uploaded photo's size: the app must upload the full camera frame. |
| Web pages | `/reset-password` and "Password saved" are restyled to ARCH (logo, fonts, gold button). "Not secure" goes away only with HTTPS (10.4). |
| Verified, not a bug | 29: every colour and finish returns a different picture (the app must re-request). Straight and Micro have no Ombre. The Recommended dots follow the scan. Dark Brown is the seventh swatch. 35b: Understated and Deliberate renders are clearly different. |
| Questions for the client | The names of the eight colours; LEFT / RIGHT tabs on 74; a sign-up code step (02); the postal address for the email footer; the Apple and Google sign-in IDs. |

Tests: `tests/test_client_review_1.py`.

---

## 13. Demo fixes (2 December 2026)

The client's feedback on the latest build: brows looked like a "white, patchy sticker", Full and Ombre looked identical, Reshape sat oddly, Compare showed no difference, and the tracing controls did nothing. **Measured** on a real face photo, Arch, Defined, Dark Brown, right brow. "Grey levels" means the brow's mean brightness, from 0 to 255.

| Problem | Cause found | Fix | Before → after |
|---|---|---|---|
| Full and Ombre look the same | In REFINE (the starting mode), her own dark hairs at the head hid the fade. | The Ombre head starts at 18% strength (was 28%). In REFINE, her own head hairs are softened along the same ramp and recoloured less. `/strokes` opacities use the same ramp. | Ombre head lighter than Full: REFINE **5 → 61**, RESHAPE **32 → 38** |
| Compare (35b): Understated ≈ Deliberate | In REFINE, the fill barely changed with intensity. | The REFINE fill now runs from a light touch to dense, and recolouring of her own hairs runs from 10% to 65%. | Understated vs Deliberate gap: REFINE **20 → 32**; RESHAPE about 44 (kept) |
| RESHAPE: grey, patchy, sticker-like | Understated hairs at 78% opacity read as grey over the rebuilt skin. A thin band of her natural brow stayed visible under the new one. | RESHAPE hairs at 88–100% opacity. The cover of her own brow reaches further past head and tail, and deeper below, with a firmer rebuild inside it. | Checked by eye on the render grid |
| Old pictures shown | Cached renders | The render cache version moved to `r4`, so every try-on picture is drawn again. | |
| 74 controls do nothing | No backend for START POINT / LENGTH / THICKNESS / RESET | New `PUT /v1/tracing/sessions/{id}/placement` (below) | |

RESHAPE placement itself was checked: the new brow's centre line is fitted to her own brow from head to peak, it stays above the eyelid, and its tail stays inside her face (sections 7.3 and 7.1). A "white sticker" in the app is an app-side display problem: see `FRONTEND.md` D5.

**Tracing API: locked and verified for both brows.**
- `GET /v1/tracing/sessions/{id}/strokes` always returns `brows.left` and `brows.right`, each complete:
  - `outline` (with `segment`), `segments`, `checkpoints`, `hair_strokes` and `centre_line`;
  - `zones`, `mm_per_ew`, `max_tail_s_ew`;
  - new: `placement` (that brow's 74 adjustments).
- The top level adds `placement_controls` (min, max, step and default for each control).
- **`PUT /v1/tracing/sessions/{id}/placement`:**

  | Field | Value |
  |---|---|
  | `brow` (required) | `left`, `right` or `both` |
  | `start_ew` | −0.15 to 0.15 eye widths |
  | `length` | 0.85 to 1.15 |
  | `thickness` | 0.70 to 1.30 |
  | `reset` | `true` restores the style's own placement |

  - Values are clamped. LENGTH never takes the tail past `max_tail_s_ew`.
  - It answers with the whole updated guide. The adjustments stay on the session, so a later `/strokes` returns the same guide.
  - Members only. 409 `SESSION_CLOSED` after the session ends; 422 for any other `brow`.

Tests: `tests/test_smart_mirror.py` (placement: one brow changes and the other doesn't, the face clamp, reset, second brow, closed session) and `tests/test_client_review_1.py` (Ombre and intensity gaps in both modes, on the face photo). The suite: 167 passed with `ARCH_TEST_PHOTO`.

**What the server can't do:** the live camera, finding the pencil tip, green / red feedback and drawing on 73 to 77 all run on the phone (`FRONTEND.md` D1, sections 4 to 7). The backend only supplies the guide geometry and the settings.


---

## 14. Tracing coach and realistic styling (10 December 2026)

After the 9 December demo, the client wasn't satisfied with either part:
- **Tracing:** "the line moves again and again", and the new spec "AR-Guided Brow Tracing: Interactive Brow Shaping Coach" asks for coaching and a score.
- **Styling:** "looks unrealistic". She also asked for tone-based tiles on 29.

The app-side guide is **`FRONTEND_TRACING_STYLING.md`**.

### 14.1 Client brow library: imported and served

| Item | Detail |
|---|---|
| Images | 252 photographed brows (6 tones × 8 styles × 3 intensities, Full and Ombre; Ombre has no Straight or Micro), at 1254 and 512 px WebP |
| Import | `tools/import_library.py "<handoff>/05-assets/brow-styles"`. It copies the images to `ARCH_LIBRARY_DIR` (default `data/library`, git-ignored), writes `app/catalogue/data/library_manifest.csv` (`source=client`), and clears the derived caches. |
| Serving | `GET /library/{v1/…webp}` returns the originals. If `ARCH_LIBRARY_CDN_BASE` is set, URLs point to the CDN. The route only serves `v*/…webp` paths inside the library folder (no `..`). |
| Tiles (29) | `GET /library/tiles/{v}/{finish}/{tone}/{style}.webp`: the whole brow plus a sliver of lid and lash line, 1.6 : 1, matching the client's mockup. The crop is found from each image's own brow and lash line (`app/rendering/library_brow.py`). Ombre uses its Full twin's shape. |
| Preview (29) | `GET /library/preview/{v}/{finish}/{tone}/{style}_{intensity}.webp?colour=`. Dark Brown is the original image. Other colours are recoloured on the server, keeping each strand's light; the shade is capped against the skin so light colours don't glow. |
| `GET /v1/styles` | New query parameters: `tone`, `finish`, `intensity`, `colour`. Each card gains `supports_ombre`, `tile` and `preview`. The top level gains `tone`, `tone_from` (`request`, `brow_profile` or `default_medium`), `finish`, `intensity` and `colour`. |

### 14.2 Try-on renders use the photographed hair

- `POST /v1/tryon/render` now warps the library brow for her skin tone, style, intensity and finish onto her placed brow, along and across the brow. That replaces the procedural strokes.
- Hair texture breathes (no flat fill). The fill under the hair is light. The Ombre fade is kept.
- Her skin tone is read from the scan.
- **Switch:** `ARCH_RENDER_HAIR=photo` (default); `procedural` brings back the old strokes. The old strokes are also used automatically if the library is missing.
- The render cache key is now `r5-photo`, so all old pictures are drawn again. A render takes about 0.7–1.0 s.
- Checked by eye on the test face photo:
  - Understated is clearly lighter than Deliberate;
  - the Ombre head is softer than Full;
  - light colours stay warm.
- **Not checked** on a deep-skin face photo, because there isn't one. Please test with one before the client build.

### 14.3 Tracing coach: scoring, result and stabilisation

| Endpoint / field | What it does |
|---|---|
| `/strokes` adds `feedback` | On the line ≤ 1.5 mm, green. In between, her colour (holds). Off the line ≥ 2.5 mm, red at 1.8× width. Also in `GET /v1/config` → `tracing_feedback`. |
| `/strokes` adds `stabilisation` | The fix for "the line moves": anchor on eye corners plus the nose bridge, never on brow landmarks; a One Euro filter on the frame; a dead zone with a 120 ms ease; lock at BEGIN; freeze on hand / pause / face lost; strokes stored in face space. The phone implements it. |
| `/strokes` adds `photo`, `ui` | Photo mode (trace on her scan photo, which never moves). UI settings: Left first, "1 SHAPE / 2 FILL", "Left Brow Active", toolbar, dotted gold outline, magnifier, final screen. |
| `POST /v1/tracing/sessions/{id}/attempts` | `{brow, step: shape\|fill, space: ew\|photo, mode: append\|replace, strokes}`. Returns per-point status for recolouring plus a running score. |
| `DELETE …/attempts?brow=&step=` | Reset (one brow and step) or Retry (no query: everything) |
| `GET …/result` | Before / After (`face`, `eyes`), `traced` (her lines on her photo), `label` "NN% Accurate", Retry and Save actions |
| `/complete`, `/save` | Store `accuracy` on the session and `look.tracing` (`accuracy`, `label`) on the look |

**Score:** 2PC/(P+C) of precision (points on the line) and coverage (guide or brow traced). Points are resampled every 0.25 mm. Per brow: 60% SHAPE + 40% FILL. Overall: the mean of the brows. Code in `app/services/trace_score.py`.

**Spec conflict, flagged for the client:** Draft 3.2 said she is "never shown a score". The 9 December spec asks for "92% Accurate". I followed the newer spec. If she wants the score hidden, the app simply doesn't show `label`.

**Still on the phone:** the live camera, face tracking with the stabilisation above, finding the pencil tip, the per-frame colour, the magnifier and drawing. The server can't do those live. It gives the guide, the settings, scoring at pen-up and the result.

### 14.4 Tests and deploy

**Tests:**
- New file `tests/test_coach_and_library.py` covers:
  - tone switching, tile crop, Ombre rules, recolour and a path-traversal 404;
  - every library image segments;
  - photo hair in renders;
  - pure scoring, photo mode and reset;
  - result, complete and save keep the accuracy;
  - 409 after close; validation; config.
- `tests/test_block2.py` is updated for the client manifest.
- Suite: **178 passed** with `ARCH_TEST_PHOTO`; 148 passed and 30 skipped without it.

**Deploy (staging first, then production 8010):**
1. Pull the code.
2. ~~Run `tools/import_library.py` on the server~~ Superseded by 15.1: the library is now in git (`library/`), so `git pull` brings it.
3. Restart. Renders redraw automatically (`r5`).
4. Smoke test:
   - `GET /v1/styles?tone=deep` (tile URLs end in `.webp` and open);
   - one `POST /v1/tryon/render`;
   - one `/strokes`, `/attempts` and `/result` on a test account.


---

## 15. Build 11 follow-up (11 December 2026)

App build 1.0.0 (11) implements `FRONTEND_TRACING_STYLING.md` and passes the full flow against staging. Its handoff reported one blocker, the brow library. On a phone, the client side also still saw two problems:
- screen 29 didn't change when she picked a skin tone;
- the tracing line still moved while she drew on her face.

### 15.1 Screen 29 doesn't change with skin tone: the library never reached the server

**Measured on 11 December:**
- `GET /library/tiles/v1/full/deep/arch.webp` and the original images return **404 on both 8010 and 8011**;
- `/v1/styles` returns `tile.url: null` (and `preview.url: null` without `colour`).

**Cause:** the 252 images were imported into `data/library`, and `data/` is git-ignored, so `git pull` never brought them. The code was deployed; the images weren't. With no images, every tile is `null` and the app keeps its bundled pictures. That's why the tone row "does nothing".

| Fix | Detail |
|---|---|
| Library tracked in git | The 504 WebP files (252 images × 1254 / 512 px, 66 MB) are now in **`library/v1/...`** in the repo. `ARCH_LIBRARY_DIR` defaults to `<repo>/library`, so a normal `git pull` deploys them. `tools/import_library.py` writes there too, so a refreshed client set means re-import, commit, pull. |
| Caches split out | Tile crops, recoloured previews and hair textures now go in `ARCH_LIBRARY_CACHE_DIR` (default `data/library_cache`, not tracked; rebuilt on demand). |
| Library status | `GET /v1/config` → `library: {source, expected, present, ok, cdn}`. After the deploy it must read `expected 504, present 504, ok true`. At start-up the server logs an **error** if any image is missing. |
| No dead URLs | When the library is missing, `preview` is `null` (it used to hand out a recolour URL that answered 404). With the library present, `preview.url` comes back **without `colour`** (the Dark Brown original). |

**Deploy check** (from the app team's handoff):
```bash
curl -s -o /dev/null -w "%{http_code} %{content_type}\n" http://2.25.159.7:8011/library/tiles/v1/full/deep/arch.webp   # 200 image/webp
curl -s http://2.25.159.7:8011/v1/config | python3 -c "import sys,json;print(json.load(sys.stdin)['library'])"     # ok: True
```
The app switches to the tone images as soon as they load; no new app build is needed for 29.

### 15.2 The tracing line still moves while she draws: stabilisation v2

Build 11 keeps the outline still when the face is still (unit tests with heavy noise). On a real face there are two problems:
- while the pencil hand is near the eye, Face Landmarker pulls the eye-corner points around;
- one eye's width is a noisy scale.

Build 11 froze only when the hand covered the brow itself. `/strokes` → `stabilisation` is now **version 2**:

| Rule | v1 | v2 |
|---|---|---|
| Lock while drawing | Only "hand over the brow" | **The frame doesn't change at all** while a stroke is in progress or a hand is inside her face box (grown by 30%). Released 400 ms after the hand leaves, then one ease, only if the dead zone is exceeded. |
| Scale and angle | One eye's corners | The span between both outer eye corners (33 ↔ 263): about 2.5× longer, so about 2.5× less noise. The ratio to her eye width is fixed at BEGIN. |
| One-frame jumps | Followed | Ignored if more than 0.20 ew, unless they last 300 ms |
| One Euro | min_cutoff 0.8, beta 0.005 | **0.5, 0.003** |
| Dead zone | 0.025 ew, 2%, 1.2°, 120 ms | **0.04 ew, 3%, 2°, `ease_ms` 150** |
| Big move while locked | — | If she moves more than 0.15 ew for 700 ms: show "Hold still - realigning", then one ease |

**Needs a new app build** for the new rules (lock while drawing, both-eye span, jump rejection, realign). The new numbers apply as soon as the app reads them from `/strokes` instead of hard-coding them.

### 15.3 Staging media URLs say 8010

The app team found that on 8011, `photo.url`, `before`, `after`, `traced` and render images all start with `http://2.25.159.7:8010/media/...`, **and they load**.
- `.env` values never override variables already in the shell (`setdefault`). So if the staging process inherits production's `ARCH_*` settings, it uses production's base URL, and very likely production's **`ARCH_DATA_DIR` and database** too.
- **`run_staging.sh` now unsets every inherited `ARCH_*`** (except `ARCH_STAGING_PORT`) before loading `.env.staging`.

**On the server, please check:**
- `.env.staging` has `ARCH_PUBLIC_BASE_URL=http://2.25.159.7:8011` and `ARCH_DATA_DIR=data/staging`;
- staging is started with `./run_staging.sh`;
- if staging was writing to production's `data/arch.db`, the testers' accounts are in the production database.

### 15.4 Answers to the app team's questions

| Question | Answer |
|---|---|
| Preview without a colour | Fixed by 15.1: `preview.url` is the Dark Brown original when `colour` is left out. |
| Staging media host | 15.3. |
| Score on screen | Keep showing `label`, following the 9 December spec. If the client wants it hidden, the app stops showing it; no server change needed. |
| Live tolerance | Kept at 1.5 / 2.5 mm, `hold_ms` as before. If testers see flicker, we'll widen them on the server (`TRACING_TOLERANCE`); the app reads them. |
| Deep skin | Still not checked; neither team has a deep-skin face photo. Please send one real scan from the tester. |
| White outlines | Noted: from the app's own `assets/dev/test_face.jpg`. |

**Tests:** 4 new in `tests/test_coach_and_library.py` cover:
- the library tracked in git (504 files);
- `/v1/config` library status;
- tiles and preview without `colour` for a guest;
- nulls (never 404 URLs) when the library is missing;
- stabilisation v2.

Suite: **182 passed** with `ARCH_TEST_PHOTO`; 152 passed and 30 skipped without it.

**Deploy:** `git pull` (it now brings `library/`), restart production and staging (staging with `./run_staging.sh`), then run the two checks in 15.1.
