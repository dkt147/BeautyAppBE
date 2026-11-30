# ARCH: what's left (27 November 2026)

Sources: `BACKEND_HANDOVER.md` v9, the client's screen flow, and the client's two new tracing reference screens: "Trace your brow outline" (1 SHAPE) and "Follow the hair strokes" (2 FILL). The reference video wasn't shared with the backend, so this list is based on the two screenshots.

**Already working in the backend:** sign-up and sign-in, onboarding, the scan, the recommendation (27, 42, 43), try-on with Full / Ombre / Bold, saved looks, the thin-line tracing outline (`/strokes`), tracing sessions, profile, deletion and the library. Tests cover all of these.

---

## 1. The new tracing design: what the screenshots show

The screens show two steps per brow, done one brow at a time:
- **1 SHAPE:** she traces the whole outline. A green segment shows near the pencil tip, red when she goes over the line. A magnified circle shows the pencil tip. A small "whole outline" map has 4 numbered points.
- **2 FILL:** the outline is locked. Hair-stroke guides inside it are drawn one at a time.
- **Controls:** LEFT / RIGHT active brow, "Move to right", and DRAW / ERASE / UNDO / RESET / DONE.

### Backend (me)
- [x] (done 30 Nov) **Hair-stroke guides for 2 FILL.** `/strokes` returns the outline and a `centre_line`, but no individual hair strokes. Add `brows.<side>.hair_strokes[]`, in drawing order, each with points in `x,y` and `s_ew,n_ew`, plus an angle and a length, inside the outline. The renderer already makes hair strokes (`_hairs`), but they aren't exposed.
- [x] (done 30 Nov) **The 4 numbered points on the outline map.** Add `brows.<side>.checkpoints[]` (for example head, arch start, peak, tail) with `x,y`, `s_ew,n_ew` and an order number. Ask the client which 4 points she means.
- [x] (done 30 Nov) **Segments for "colour only the nearest segment".** Add a `segment` number to each outline point, so iOS and Android colour the same stretch.
- [x] (done 30 Nov) **A millimetre scale.** Add `mm_per_ew` for each brow (from the iris on her scan), so the app can turn 1.5 mm / 2.5 mm into guide units.
- [x] (done 30 Nov) **The face-fit limit.** Add `max_tail_s_ew` for each brow (the tail kept inside her face), so the live overlay and the screen 74 LENGTH control never go past the face.
- [x] (done 30 Nov) **Drift settings in `GET /v1/config`:** green mm, red mm, hold time (ms), and smoothing. These can then be tuned without an app release.
- [ ] **The step model in the session (optional).** `FRONTEND.md` section 8 maps SHAPE / FILL and the brows onto the existing stages 75-01 to 75-10 / 76-01 to 76-10, so nothing is blocked. Add `phase` (`shape` / `fill`) and `active_brow` (`left` / `right`) to `PATCH /v1/tracing/sessions/{id}`, and a step "done" per brow. DONE then completes the session. Agree the mapping with the frontend and the client first.
- [x] (done 30 Nov) **Tests** for every new field: SCULPT and REFINE, Full and Ombre, Bold.

### Frontend (Daniel)
- [ ] **Pencil-tip tracking.** No standard ARKit / ARCore / MediaPipe feature does this; it needs a custom on-device model. Build a prototype and measure the real error on real phones before promising 1.5 mm.
- [ ] **Green / red on the nearest segment only:**
  - a dead band: green below 1.5 mm, red above 2.5 mm, and between the two the colour stays as it is;
  - about 200 ms hold time before the colour changes;
  - smoothing;
  - judge only while the tip is touching her skin.
- [ ] **A colour-blind cue:** a heavier line when on the guide, and a dashed line when off it.
- [ ] **The magnified circle** around the tip, and the **whole-outline map** with the 4 numbered points (from `checkpoints`).
- [ ] **FILL step:** lock the outline and show one hair stroke at a time (from `hair_strokes`).
- [ ] **The guide stays on her brow** while she moves, using `s_ew` / `n_ew` and the live eye corners.
- [ ] **Freeze the guide position while her hand covers the brow.** When the face is lost, remove the guide (75c).
- [ ] **Left and right.** The API's `right` is her own right brow. The front camera's preview is mirrored, so map the LEFT / RIGHT labels carefully.
- [ ] **DRAW / ERASE / UNDO / RESET / DONE** run on the device. DONE calls `/complete`.
- [ ] **A bigger camera view** (more than the current 56% of the screen) with slim, translucent controls.
- [ ] **Thin gold line, never a filled patch.** In REFINE, draw only the add zones.

### Ask the client (in writing)
- [ ] Green / red **replaces** the spec's gold / dashed rose: yes or no?
- [ ] Which 4 points go on the outline map, and how long one "segment" is.
- [ ] The SHAPE → FILL steps apply to both SCULPT and REFINE?
- [ ] **Which Bold look ran past the ear:** screen, intensity, mode, finish, and a screenshot.

---

## 2. Recommendation (the product's core)

### Backend (me)
- [ ] **Screen 28 brow-shape and symmetry wording:** waiting on the client (question 6). The wording is still a placeholder.
- [ ] **Screen 30 wording** for the 7 styles other than Structured is provisional. Replace it with the client's copy.
- [ ] **Screen 43 outline image:** the same image is used for every face shape. If the client asks, make 7 shape-specific outlines.
- [ ] **Screen 41 / 57:** waiting on the client's written confirmation of retired or kept.
- [ ] **Accuracy check:** run the recommendation on a set of real faces (all 7 face shapes, several skin tones), and have the client approve the results.

### Frontend (Daniel)
- [ ] Show the recommendation on 27 and the "why" on 42 / 43 exactly as the API sends it, without hardcoding any wording.
- [ ] If she already has a scan, start try-on at 22a (`has_scan`), not 22.

---

## 3. Things the client's users will hit (outside the tracing screens)

### Backend (me)
- [ ] **Deploy** this code to 8011 and keep 8010 up to date. This needs the server login.
- [ ] **HTTPS** on `api.cbygroyals.com`: nginx, a certificate and Cloudflare. iOS release builds, app links and store notifications need it.
- [ ] **Billing keys on the server:** the Apple `.p8` key, Key ID, Issuer ID and root certificate, and the Google service-account JSON. Until then, verify answers 503.
- [ ] **Push notifications aren't sent.** There is no APNs / FCM provider, so push is only logged. The trial-ending, renewal and payment-failed reminders go out by email only.
- [ ] **SMS (65):** needs the Twilio keys.
- [ ] **Library images (89 to 94, and 29 without a scan):** host the client's images and set `ARCH_LIBRARY_CDN_BASE`.
- [ ] **Web payments (66, 69):** not built, because no provider has been chosen.
- [ ] **Android app links:** set `ARCH_ANDROID_CERT_SHA256`.
- [ ] **Apple and Google sign-in** haven't been tested against the live stores yet.

### Frontend (Daniel)
- [ ] **App Store Connect:** create `com.cbygroyals.arch.monthly` / `.annual` under `com.cbyg.arch`, in a subscription group, Ready to Submit, with the Paid Apps agreement active. This causes the "Plan is not available" error.
- [ ] **Send `app_account_token`** with every purchase.
- [ ] **Open `route_to` on every error.** 88 is for 5xx and billing errors.
- [ ] **Treat media URLs as possibly relative,** and fetch fresh ones after 15 minutes.
- [ ] **Placeholders** for library images until they're hosted.
- [ ] **The Full / Ombre toggle on 29 only,** hidden for Straight and Micro.
- [ ] **Point the TestFlight build at the server that has the code it needs.** For testing tracing, that's staging after the deploy, with `grant-membership`.
