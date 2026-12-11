## NEW (10 Dec 2026): Tracing Coach & Realistic Styling

**11 Dec, build 12:** see "Build 12" at the top of FRONTEND_TRACING_STYLING.md. The tracing line must lock while her hand is near her face (stabilisation v2). Skin-tone tiles start working after the server deploy, with no app change.

After the 9 December demo: the stable guide line, 1 SHAPE → 2 FILL coaching, green / in between / red, the accuracy score with Before / After, tone-based tiles on 29, and photographed-hair try-on. **Read [FRONTEND_TRACING_STYLING.md](FRONTEND_TRACING_STYLING.md) first**; it wins wherever it differs from the sections below.

---

## URGENT: App Crash & UI Fixes

From the client's latest screenshots (3 December 2026). Full steps and "done when" checks: [FRONTEND_UI_FIXES.md](FRONTEND_UI_FIXES.md). Work in this order: **U1 → U3 → U5 → U2 → U4**. No backend change is needed; every endpoint below exists.

| # | Screen | What's broken | Fix (short) |
|---|---|---|---|
| **U1** P0 | **73 Ready to Trace** | The app closes on iOS and Android at BEGIN or on touch. The checks never tick ("Opening your camera…"). | Add `NSCameraUsageDescription` (iOS) and `CAMERA` (Android). **Ask for permission before opening the camera** (on 36a BEGIN or on entering 73); if refused → 49c, never a crash. Load Face / Hand Landmarker on a **background thread**, once per session. Light, Phone and Face are checked live, so the camera runs on 73; BEGIN is active only when those 3 pass **and** Product is ticked. Draw nothing until `/strokes` returns 200. Any camera or model error → 49c. |
| **U2** P1 | **Home → Draw your tracing guide (45 → 46)** | 46 shows the stock model photo. | 45 BEGIN DRAWING opens the **live front camera** with Face Landmarker. When her face is framed, capture one frame and she draws on **her own face** with her fingertip. If the camera is unavailable or she's offline, use her scan photo (`GET /v1/scans/latest` → `before_images.face`). Never use a bundled image. |
| **U3** P0 | **75 / 76 Trace Mode** | A still image; there's no live camera and she can't trace. | Live front camera full screen from 73 to 76 (§2–§7 below). Place the gold guide from `/strokes` **`s_ew` / `n_ew`** and the live eye corners (§4.1), never `x` / `y`. Pencil tip via Hand Landmarker (§5), green / red by `tracing_tolerance` (§6), SHAPE → FILL and controls from one state object (§7, D2, D3). |
| **U4** P1 | **29 Style Selector** | The Full / Ombre control shows on some styles only. On Rounded the caption says OMBRE but there's no control. | Show it for **every style except Straight and Micro** (`/v1/catalogue` → `supports_ombre`), on top of the preview, never hidden while the image loads. Start from `GET /v1/styles` → `remembered_finish` (`null` → FULL). Each tap → `POST /v1/tryon/render` with `finish`. On Straight / Micro, hide it and send `full`; it comes back with her last finish. With a scan, the preview is **her** render, not a library image. |
| **U5** P0 | **74 Make it yours** | START POINT, LENGTH, THICKNESS and RESET do nothing. | Each tap → `PUT /v1/tracing/sessions/{id}/placement` with `{"brow": activeBrow, "start_ew" / "length" / "thickness": value}` or `{"brow": activeBrow, "reset": true}`. Steps and limits come from `placement_controls`. The response is the whole updated guide: replace it and redraw. Debounce 150 ms and drop stale responses (D2). |

---

## Demo Fixes (Client Feedback)

From the client's test of the latest build, before the live demo. **Every item here is app-side.** The backend fixes for this round are listed at the end (D9) and need the server deploy. Do D1 to D3 first: without them, tracing, the product the client sells, can't be shown.

### D1 · Tracing opens a live camera on HER face, not a static image (36a → 73 → 74 → 75 / 76)

- **Today:** BEGIN TRACING shows a still picture, so she can't see herself or trace.
- **Fix:**
  - 73 to 77 must show the **live front camera**, full screen. No bundled image, and no scan photo.
  - Start the camera and MediaPipe Face Landmarker on 73.
  - Draw the gold guide on the live frame from `GET /v1/tracing/sessions/{id}/strokes`, using `s_ew` / `n_ew` and the live eye corners (section 4 below).
  - Green / red near the pencil, and the SHAPE → FILL steps, are in sections 5 to 7.
- **If the live camera cannot be shown in the demo,** say so beforehand. Don't show a still image as if it were tracing.

### D2 · Trace Mode Interaction: the buttons are dead (fix the state management)

On 74, START POINT − / +, LENGTH − / +, THICKNESS − / + and RESET PLACEMENT do nothing. On 75 / 76, PAUSE, ZOOM and BROW DONE do nothing.

1. **Keep one state object for the session:**
   - `session_id`, `type` (sculpt / refine) and the last `/strokes` response;
   - `activeBrow` (`left` / `right`), `step` (`shape` / `fill`) and `stage` (`75-01`…);
   - `paused`, `zoom`, and per-brow progress (traced segments, current hair stroke).
   
   Every button changes this state, and the view re-renders from it. No button may hold its own hidden state.
2. **74 placement controls now have a backend call.** Each tap sends `PUT /v1/tracing/sessions/{id}/placement` with `{"brow": activeBrow, "start_ew" | "length" | "thickness": newValue}`.
   - **RESET PLACEMENT** sends `{"brow": activeBrow, "reset": true}`.
   - Every call returns the **whole updated guide** (same shape as `/strokes`). Replace the stored response and redraw at once.
   - Step sizes and limits come from `placement_controls`: START POINT ±0.15 in 0.03 steps; LENGTH 0.85–1.15 in 0.03 steps; THICKNESS 0.70–1.30 in 0.05 steps.
   - At a limit, disable that − or + button.
   - **LENGTH + can't take the tail past her face:** the server clamps it to `max_tail_s_ew`.
   - Current values are in `brows.<side>.placement`. Show them (for example a small dot scale).
   - Debounce taps to about 150 ms, and drop older responses.
3. **PAUSE** sets `paused`:
   - freeze the guide and the feedback;
   - send `PATCH …` `{"stage": "75-09"}` (or `76-09`), or `{"event": "paused"}` on the first brow;
   - the button becomes RESUME.
4. **ZOOM − / +** changes `zoom` (1.0×–2.5×). Scale the camera view around the active brow, and keep the guide on it.
5. **BROW DONE** ends the current step. SHAPE → FILL (stage 06); FILL → brow complete (stage 07, which shows NEXT BROW).
6. **× (exit)** → 75d: KEEP TRACING and **LEAVE SESSION** (`POST …/leave` → 36).

### D3 · Second Brow: switching and editing both brows

- **The LEFT / RIGHT pill** sets `activeBrow`. Both brows are always in `/strokes` (`brows.left`, `brows.right`), and each has its own `placement`.
- **NEXT BROW** (75-07) and **CONTINUE** (75-08) switch `activeBrow` to the other brow. Send stage 08.
- **The 74 controls act on `activeBrow` only.** THICKNESS on the second brow must send `"brow": "<that brow>"`. Use `"both"` only for a "match both" action, if you add one.
- Remember `left` / `right` are **her** brows. On the mirrored front-camera preview, her right brow appears on the screen's right. Label the pill by her side.

### D4 · Save Flow: make saving obvious

On SAVE THIS LOOK (37) and on 77 SAVE LOOK:
1. disable the button and show a spinner on it;
2. on success, show the drawn confirmation (38 "Saved.", or 77 state 2), with the look name and a short haptic;
3. on error, open the `route_to` screen (64 for `MEMBERSHIP_REQUIRED`, 88 for 5xx).

Never leave the screen unchanged after a tap.

### D5 · Realism / Patches: no white sticker

The server's try-on images are complete JPEG photos of her face (no transparency). They must be shown **as they are**:
- **No overlay** of a brow PNG on top of another photo. No blend modes, no tint, and no extra alpha on the image view.
- Image view background black. Aspect-fill, never stretched (P3 above).
- **For the live overlay on 29 to 37 and in tracing,** if the app draws its own brow:
  - use premultiplied alpha (iOS: `CGImageAlphaInfo.premultipliedLast`; Android: `Bitmap.Config.ARGB_8888` with `isPremultiplied = true`);
  - draw hair strokes in the chosen colour with alpha ≤ 0.85, and a soft 1–2 px feather;
  - a white or light fringe means straight (non-premultiplied) alpha, or a PNG exported with a white matte. Re-export with a transparent matte.
- **Ombre:** use the `opacity` values (`centre_line`, `hair_strokes`) as alpha. They now start at 0.18 at the head.

### D6 · Mirror View Text: larger and readable

On 73 to 77, every prompt ("Follow the line.", "Bring this stroke back to the guide.", "Your place is held."…):
- **Title:** Cormorant Garamond italic, **22 pt**, full white.
- **Second line:** Montserrat Medium, **14 pt**, full white at 90%.
- **Control labels** (PAUSE, ZOOM, BROW DONE, START POINT…): Montserrat SemiBold, **12 pt**, full white, on the translucent bar (`#080808` at 70%, blurred), never directly on the face.
- **Readability:** a text shadow of black at 60%, 0 / 1 pt offset, 4 pt blur. Minimum contrast 4.5:1 on the bar.

### D7 · Unexpected Navigation: after FINISH

- **FINISH** on 75-10 / 76-10: `POST /v1/tracing/sessions/{id}/complete`, then open **77 Tracing · Completion** (state 1).
  - Don't go to Home, 36 or the finger guide.
  - 77 shows **her** image (T9 above).
- **On 77:**
  - **SAVE LOOK:** `POST …/save` (spinner, D4) → 77 state 2.
  - **LOOKS GOOD** → 20.
  - **State 2:** VIEW IT IN MY LOOKS → 50 (TRACED tab); LOOKS GOOD → 20.
- **If `/complete` answers 409 because stage 10 wasn't reached:** send `{"stage": "75-10"}` first, then complete.

### D8 · Compare (35b) and Full / Ombre (29): show the server's pictures

- The server now renders clearly different Understated, Defined and Deliberate looks, and a visibly fading Ombre, in both REFINE and RESHAPE.
- If the app still shows no difference, it isn't using the new image:
  - re-request on every change;
  - key the image cache by `scan_id + style + intensity + mode + finish + colour` (Y1, Y11 above).

### D9 · Backend changes this round (local commit, needs the server deploy)

- **Ombre:** the head now starts at 18% strength instead of 28%. In REFINE, her own head hairs are softened too.
  - The Ombre head is now about **61** grey levels lighter than Full in REFINE (was 5) and **38** in RESHAPE (was 32).
- **Intensities in REFINE:** Understated is a light touch and Deliberate is dense, about **32** grey levels apart (was 20). RESHAPE is about 44.
- **RESHAPE realism:**
  - Understated hairs are firmer, so they're no longer grey and wispy.
  - Her own brow is covered more fully under the new shape (wider at head and tail, and deeper below), so no ghost of her old brow shows.
- **New call `PUT /v1/tracing/sessions/{id}/placement`** for the 74 controls, per brow, with a face-edge clamp. `/strokes` returns `placement` per brow and `placement_controls`.
- **Old renders are not reused:** the render cache version moved to r4, so every try-on picture is drawn again with these fixes.

---

## Client Review 1 (29 Nov 2026) - Frontend Action Items

Source: `ARCH_Build_Review_First_Findings.pdf` (Build 7 on TestFlight, checked against the 7 November walkthrough). The client's "page" numbers are walkthrough pages; the screen numbers below are the screen map's. Work top to bottom: **P0 blocks the client's test**.

Backend changes made for this review are listed at the end (section R). They need the server deploy before the app can rely on them.

### P0 · Tracing (the client couldn't complete a trace)

| # | Screen | What the client saw | Fix |
|---|---|---|---|
| T1 | **75d Exit Confirmation** (page 95) | Only KEEP TRACING shows. About half the screen is black. **There is no LEAVE SESSION, so she can't leave. This stops the test.** | Make the overlay full screen (both orientations, safe areas included), with both buttons as drawn: KEEP TRACING → back to the same stage; **LEAVE SESSION** → `POST /v1/tracing/sessions/{id}/leave` → **36** (walkthrough page 50). |
| T2 | **75-01 / 76-01 Session begins** (page 80) | No brow outline and no guide line on her brows; only a small gold arrow beside the face. | The guide is being drawn in the wrong place. Don't plot `x`, `y` (they are fractions of the **scan photo**) on the live camera. Place every point with `s_ew` / `n_ew` and the live eye corners (section 4.1 below). Do the maths in raw camera pixels, then mirror for display (4.3). Check that `/strokes` returned 200 and that its `outline` isn't empty. |
| T3 | 75-01 / 76-01 | The guide keeps moving, so it can't be followed, and there's no way to lock it. | Smooth the corner landmarks with a One Euro filter (4.2). **Lock the placement** when she taps BEGIN TRACING on 74: after that, the guide only moves when her face clearly moves. Freeze it completely while her hand is over the brow. |
| T4 | 75-01 / 76-01 prompt | "Follow the line" is very thin and hard to read. | Put prompts on the translucent bottom band, not over the face. Use 15 pt Cormorant Garamond italic or larger, at full white, with a soft shadow. Keep the secondary line at 12 pt or larger. |
| T5 | **75c** "Let's try that again" | The text sits on top of the face; PAUSE, ZOOM and BROW DONE are very faint. | Show recovery messages in a bottom panel (`#080808` at 70%, blurred) that doesn't cover the eyes or brows. The controls bar must follow section 7.3: labels at full opacity, icons 22 pt, a 44 pt touch area for each control. |
| T6 | **74 Make it yours** (page 78) | START POINT, LENGTH, THICKNESS and RESET PLACEMENT are thin and faint over the face. | Put them on the translucent bar (7.3) with readable labels (11 pt Montserrat SemiBold, full white, gold − / + at 44 pt). Clamp LENGTH + to `max_tail_s_ew`. |
| T7 | 74 | BEGIN TRACING is cut off at the bottom. | Respect the bottom safe-area inset, plus 16 pt. Check on iPhone SE (small) and 15 Pro Max (large). |
| T8 | 74 | LEFT BROW / RIGHT BROW tabs aren't in the drawing; the client asks whether they're intended. | They're needed for the Smart Mirror (one brow at a time; her reference images show LEFT / RIGHT). **Backend team will confirm with the client.** Until then, keep them styled as the slim pill in 7.3. |
| T9 | **77 There it is** (page 90) | The picture shows a different face, not the face she traced. | Show **her** image: the look the session saved (`POST /v1/tracing/sessions/{id}/save` → `look.images.eyes`), or, before saving, the session scan's `before_images.eyes` from `GET /v1/scans/{scan_id}`. Never use a bundled image. |

### P0 · Every picture must be her, sharp and unstretched

| # | Screen | What the client saw | Fix |
|---|---|---|---|
| P1 | **25 → 22a, 27, 30, 35b, 36, 50, 77** | "Every face picture I see is the same woman, not the person using the phone." | The app appears to upload, or show, a **bundled stand-in photo**. On 25, capture the **real front-camera frame** and upload that with `POST /v1/scans`. Every later screen must show only URLs from the API (`before_images.*`, `images.*`). Remove the stand-in from the release build. |
| P2 | 25 (upload) | Pictures are soft. | Upload the full camera frame as JPEG, quality 0.9 or higher, at least 1080 px on the short side. Don't downscale on the device (the server scales to 1600 px on the long side). On our test photo (497 × 622 px), the brow view is only 179 × 110 px, which is why it looks blurry when enlarged. |
| P3 | **27** (page 40), **30** (page 43), **36** (page 50), **44** (page 45) | Pictures are stretched narrow, with black bands, and cut off at the lips. | Never stretch. Show each view with **aspect-fill** (iOS `scaledAspectFill`, Compose `ContentScale.Crop`) in a frame of that view's shape. `face` is 4:5 portrait: make the 30 / 36 frame 4:5, eyes and brows centred. `eyes` is a wide strip, about 2.6:1. `brow` is about 1.6:1. The backend now always returns these exact shapes, even when her face is near the photo edge. |
| P4 | **22 Face Scan Intro** (page 33) | The face is cut off, with black bands; the chin is missing. | This is the app's bundled intro image: show the whole face filling the frame (aspect-fill, anchored to the top of the face). |
| P5 | **22a Scan Held** (page 34) | Soft, low resolution, with a white hand mark on the cheek. | Show `before_images.face` from her real scan (P1, P2). The mark is in the stand-in photo itself. |
| P6 | **03 Brand Manifesto** (page 8) | The brow picture runs off both sides; ENTER is wider than the picture. | Show the whole brow, centred, with the soft dark edge (aspect-fit). Make ENTER slightly narrower than the picture, as drawn. |

### P1 · Try-on screens

| # | Screen | What the client saw | Fix |
|---|---|---|---|
| Y1 | **29 Style Selector** (page 42) | Tapping a colour swatch, or FULL / OMBRE, changes the caption but **not the picture**. | The server returns a different image for every colour and finish (checked: each one changes the brow view). On **every** swatch or toggle tap, call `POST /v1/tryon/render` again and swap in the new `images.brow`. Keep the old image on screen until the new one has loaded, and drop responses from older taps. |
| Y2 | 29 | The preview strip is an extreme, blurry close-up and lighter than the tiles. | Show `images.brow` with aspect-fill in a frame of about 1.6:1 (P3), from a full-resolution scan (P2). Don't zoom further. |
| Y3 | 29 | The style tiles are cropped too tightly; the Arch tail and Straight run off the edges. | The tiles are app assets: fit each whole brow inside its tile (aspect-fit, with about 8% padding). |
| Y4 | 29 | FULL / OMBRE didn't show for Straight. | **Correct, as specified**: Straight and Micro have no Ombre (spec Draft 3.2). No change. |
| Y5 | 29 | Recommended dots on Bold and Straight, not Arch and Structured as drawn. | **Correct**: the dots follow her scan's face shape (oblong → Straight, Bold). No change. |
| Y6 | 29 | The sixth swatch is "Chestnut"; the walkthrough says "Dark Brown". | The build is right: Dark Brown is the **seventh** swatch, as in the drawing. The other seven names are still provisional and are being confirmed with the client. Show `name` from `GET /v1/colours`, never hardcoded. |
| Y7 | **27 Scan Complete** (page 40) | PREVIEW with a style chip selected opens 43. | Per the screen map: **PREVIEW + style → 30**, with that style. "Why these suit you" → 42. |
| Y8 | **30 Style Applied** (page 43) | The line under the style name is the same in REFINE MINE and RESHAPE MINE. | Fixed on the server: `copy.style_applied.body` now differs by mode for every style. Re-read it from each render response when the toggle changes; don't keep the first one. |
| Y9 | 30 | Switching mode sometimes shows the C by G logo, and the toggle stops responding. | Never replace the picture with the logo while loading. Keep the current image, show a small spinner, and keep the toggle live (cancel the stale request). A render takes about 0.3–0.5 s on the server. |
| Y10 | 30 | RESHAPE looks flat, pale, set higher and patchy. | Retest with a real full-resolution scan (P1, P2) first. If it still looks wrong, send the backend the scan id and a screenshot. |
| Y11 | **35b Two Looks** (page 49) | Switching mode swaps in pictures of other people, then they disappear. | Image cache bug: key cached images by `scan_id + style + intensity + mode + finish + colour`, or simply use the URLs from each `POST /v1/tryon/compare` response. Clear the cache when the scan changes. |
| Y12 | 35b | Understated and Deliberate look almost the same. | The server renders are clearly different (Understated is light, Deliberate dense). Use the `eyes` view for each item, from her real scan, at the drawn size. |
| Y13 | **50 My Looks** (page 53) | The "…" menu on each card is missing; the thumbnail shows the stand-in. | Add "…" with Rename (`PATCH /v1/looks/{id}` with `name`), Share (→ 52) and Delete (`DELETE /v1/looks/{id}`, with a confirmation). The thumbnail is `look.images.eyes` (P1). |

### P1 · Sign-in, account and profile

| # | Screen | What the client saw | Fix |
|---|---|---|---|
| A1 | **02 Before We Begin** (page 7) | Terms of Use opens screen 62 in the app. | Open `terms_url` from `GET /v1/config` (`https://cbygroyals.com/terms`) in the browser, as Privacy does with `privacy_policy_url`. |
| A2 | **53 Profile** (page 153) | The Terms of Use row opens 62. | Same as A1. |
| A3 | **07 Account Already Exists** (page 12) | The warning appears only after CREATE ACCOUNT. | When she leaves the email box, call the **new** `POST /v1/auth/email-check` with `{"email"}`. If `available` is false, show `issue` ("This email is already linked to an existing account.") under the box, plus "Sign in instead" → 08. Keep the 409 on register as a backstop. |
| A4 | **08a Wrong password** (page 14) | Wording and position differ. | The server now says **"Email or password is incorrect."** (`detail`). Show it **under** the password box, on the left, with "Forgot password?" on the right, as drawn, not inside the box. |
| A5 | **09 Forgot Password** (page 15) | The back arrow clears the email and keeps the password. | Keep the email and clear the password. |
| A6 | **05 / 08** (pages 10, 13) | The Apple and Google buttons say "arrives with the next release". | The server endpoints are ready (`/v1/auth/apple`, `/v1/auth/google`). They need the client's Apple Services ID and Google client IDs. **Backend will confirm the plan with the client.** |
| A7 | **14 Skin Tone and Goal** (page 20) | The note reads "You can update your profile in Settings." | Change the text to **"You can change these before you finish."** It's an app string. |
| A8 | **21 Home** (page 134) | The tile reads "RESHAPE MINE" in capitals. | The server now sends `saved_line` in sentence case ("… · Reshape mine"). Show it as sent; don't uppercase it. |
| A9 | All screens | The C by G logo should be tappable and return to Home. | Logo → Home: 20 / 21 when signed in (use `GET /v1/home` → `screen`), 12 for a guest. Not during live tracing (73 to 77), where × → 75d applies. |

### P2 · Emails and web pages (app side)

| # | Item | Fix |
|---|---|---|
| E1 | Reset link | The email link opens `/reset-password?token=…`. With Associated Domains (iOS) and app links (Android), the app should open "set new password" with that token. |
| E2 | New email buttons | The designed emails link to `/open` (open the app) and `/signin` (Sign In, 08). Add both paths to Associated Domains / intent filters. The `apple-app-site-association` file now lists them. |
| E3 | 01 / 02 | The client asks whether sign-up should have a code step. Today there is none. **Waiting on the client's answer; don't build it yet.** |

### R · Backend changes made for this review (local commit, needs the server deploy)

- The designed emails from `06-emails/` now go out as HTML plus text, with the logo, gold button and footer: welcome (01), two-factor code (02), password reset (03), **password changed (04, new)**, **email changed (14, new)**, deletion requested (06), **account restored (19, new)**, payment failed (11) and membership cancelled (12).
- `GET /v1/config` → `terms_url`.
- New `POST /v1/auth/email-check`, for 07.
- 08a wording: "Email or password is incorrect."
- `saved_line` in sentence case.
- The 30 line differs by mode for every style.
- Picture crops keep their exact shape at the photo edge.
- The reset web page and the "Password saved" page are restyled to ARCH (logo, fonts, gold button).

**Not app work, being arranged:**
- The sender is still a Gmail address until a `@cbygroyals.com` mailbox is set up (`SMTP_FROM`).
- Links start with `http://2.25.159.7` and show "Not secure" until HTTPS on `api.cbygroyals.com` is live.

---

# ARCH Smart Mirror: live tracing, frontend guide

**For:** the mobile developer (iOS and Android).
**Covers:** screens 36a and 73 to 77: the full-screen live camera where she traces her brow with a real pencil and gets green / red feedback.
**Backend:** `BACKEND_HANDOVER.md` v10, section 7.1. Every field named here is in `GET /v1/tracing/sessions/{id}/strokes` and `GET /v1/config` today.
**Libraries:** free and open source only: **MediaPipe Tasks Vision** (Apache 2.0).
- Face Landmarker: 478 points, iris included.
- Hand Landmarker: 21 points per hand.
- iOS: CocoaPod `MediaPipeTasksVision`. Android: `com.google.mediapipe:tasks-vision`.
- Run both in `LIVE_STREAM` mode on the front camera.

---

## 1. What she sees

Full screen, like a mirror:
- the live front camera fills the screen (aspect-fill, no letterbox);
- a thin **gold line** sits on her real brow and moves with her face;
- as her pencil moves along it, the stretch nearest the pencil turns **green and heavier** when she is on the line, and **red and dashed** when she drifts;
- a **magnifier circle** at the top shows the pencil tip close up;
- a **mini-map** shows the whole outline with 4 numbered points;
- slim translucent controls float over the camera.

Two steps per brow, one brow at a time:

| Step | What is drawn | What she does |
|---|---|---|
| **1 SHAPE** | The brow outline (`brows.<side>.outline`) | Traces the outline. Green / red per segment. |
| **2 FILL** | The outline is **locked** (plain gold, no feedback). Hair strokes (`brows.<side>.hair_strokes`) appear **one at a time**. | Follows each hair stroke. Green / red on the current stroke only. |

Then MOVE TO RIGHT (or LEFT), and the same two steps on the other brow. After both brows → FINISH → 77.

---

## 2. Entry flow and API calls

**Important:** BEGIN on 36a must open the **live camera** (73). It must not open the finger-drawing guide (45–49). The finger guide is only the fallback after `tracking_failed` (49c).

1. **36 → TRACE THIS LOOK → 36a:** show "You will need".
2. **36a BEGIN:** `POST /v1/tracing/sessions` with `{"look_id": "<id>"}`, or with `{"scan_id", "style", "mode", "finish", "intensity"}`.
   - `MEMBERSHIP_REQUIRED` (403) → 64. Back on 36a, BEGIN is ready.
   - The response holds `session.id`, `session.type` (`sculpt` / `refine`) and `stages`.
3. **Straight away:** `GET /v1/tracing/sessions/{id}/strokes`. Keep the response for the whole session.
   - `SCAN_REQUIRED` (409) → 22.
4. **73 Setup Check:** start the camera, Face Landmarker and Hand Landmarker. Run the light, face and phone checks. Low light → 73a.
5. **74 Position & Adjust:** show the gold outline on her live brow, then run pencil calibration (section 5.2). BEGIN TRACING → 75-01 (`sculpt`) or 76-01 (`refine`).
6. **While tracing:** `PATCH /v1/tracing/sessions/{id}`:
   - with `{"stage": "75-03"}` as she progresses (section 8);
   - with `{"event": "tracking_lost"}` and the other events as they happen.
7. **FINISH:** `POST /v1/tracing/sessions/{id}/complete` → 77. On 77, SAVE LOOK → `POST /v1/tracing/sessions/{id}/save`.
8. **Exit mark:** 75d. LEAVE SESSION → `POST /v1/tracing/sessions/{id}/leave` → 36.
9. **Repeated tracking failure:** `PATCH` with `{"event": "tracking_failed"}` → 49c.

---

## 3. The `/strokes` fields you use

```jsonc
{
  "mode": "reshape",               // reshape = SCULPT (75), refine = REFINE (76)
  "finish": "ombre",               // full | ombre
  "tracing_tolerance": {"green_mm": 1.5, "red_mm": 2.5, "hold_ms": 200},
  "steps": [{"id": "shape", ...}, {"id": "fill", ...}],
  "brows": {
    "right": {                     // HER right brow = landmarks 133 / 33 (see 4.3)
      "outline": [                 // 64 points: top head→tail, then bottom tail→head (closed ring)
        {"x": 0.31, "y": 0.27, "u": 0.42, "edge": "top", "segment": 3,
         "s_ew": 0.81, "n_ew": 0.88, "add_zone": false}
      ],
      "segments": [{"id": 0, "edge": "top", "u_from": 0.0, "u_to": 0.125}, ...],   // 16, ids 0..15
      "checkpoints": [             // the 4 numbered points on the mini-map
        {"order": 1, "name": "head",       "u": 0.0,  "x": .., "y": .., "s_ew": -0.03, "n_ew": 0.67},
        {"order": 2, "name": "arch_start", "u": 0.28, ...},
        {"order": 3, "name": "peak",       "u": 0.57, ...},
        {"order": 4, "name": "tail",       "u": 1.0,  ...}
      ],
      "hair_strokes": [            // about 14, in drawing order head → tail
        {"order": 1, "u": 0.04, "zone": "head", "angle_deg": 75.4, "length_ew": 0.21,
         "add_zone": false, "opacity": 0.28,
         "points": [{"x": .., "y": .., "s_ew": .., "n_ew": ..}, ... 4 points root → tip]}
      ],
      "centre_line": [{"x", "y", "u", "thickness", "opacity"}],
      "zones": [{"edge", "u_from", "u_to", "kind"}],      // REFINE add-zone runs
      "mm_per_ew": 26.67,          // millimetres in one of HER eye widths
      "mm_source": "iris",         // or "typical_eye_width" (fallback)
      "max_tail_s_ew": 1.477       // the tail may never pass this (face edge)
    },
    "left": { ... }
  }
}
```

- **`x`, `y`:** fractions of her **scan photo**. Use them only for still images, such as the mini-map thumbnail.
- **`s_ew`, `n_ew`:** the same point in **eye widths**, in that brow's eye-line frame. **Use these on the live camera** (section 4).
- **`segment`:** ids in drawing order. Top edge head→tail is 0–7; bottom edge tail→head is 8–15.
- **REFINE:** in SHAPE, draw and judge only outline points with `add_zone: true`. In FILL, show only hair strokes with `add_zone: true`. If a brow has none, that brow needs nothing: say so and move on.
- **Ombre:** use each hair stroke's `opacity` as its alpha: soft at the head, full at the tail. In Full, it is always 1.0.

---

## 4. Anchoring the gold line to her live brow (Face Landmarker)

### 4.1 Live eye-line frame, every frame

Use the same landmarks as the server. Enable 478 landmarks, iris included.

| Brow | Inner corner | Outer corner |
|---|---|---|
| `right` | 133 | 33 |
| `left` | 362 | 263 |

```text
inner, outer = live landmarks in camera-image pixels (NOT the mirrored preview)
ew   = |outer - inner|                          // live eye width, px
out  = (outer - inner) / ew                     // unit vector, head → tail
up   = perpendicular to out, pointing to the forehead (image y grows down: pick the one with up.y < 0)

toScreen(s_ew, n_ew) = inner + s_ew * ew * out + n_ew * ew * up
toLocal(p)           = ( dot(p - inner, out) / ew ,  dot(p - inner, up) / ew )   // → (s_ew, n_ew)
```

Draw the outline by passing every point through `toScreen`, then apply the preview's mirror transform.

### 4.2 Smoothing and staying still

- Run a **One Euro filter** on the 4 corner landmarks (min cutoff about 1.0, beta about 0.01). This keeps the line still when she is still and quick when she moves.
- **Freeze the frame while her hand is over the brow.** If the hand's box overlaps the brow's box, keep the last good `inner`, `out`, `up` and `ew`. MediaPipe's landmarks are least reliable exactly then. Only update again if the face clearly moves, for example the nose tip (landmark 1) moves more than 0.15 × ew. This is 75e.
- **Face lost:** remove the line at once. Never leave it floating (75c). PATCH `tracking_lost`; when the face is found again, show 75f.

### 4.3 Left, right and the mirror

- The API's `right` is **her** right brow. In the raw camera image, that's the brow on the image **left**.
- The front-camera preview is usually mirrored, so on screen it appears on the right.
- **Do all maths in raw camera-image pixels.** Mirror only when drawing.
- The LEFT / RIGHT toggle must name **her** left and right.

### 4.4 Never past her face

- `max_tail_s_ew` is where her face edge stops the tail.
- On 74, the LENGTH + control must not push the tail's `s_ew` beyond `max_tail_s_ew`. Clamp it.

---

## 5. Finding the pencil tip (Hand Landmarker)

MediaPipe Hands tracks the **hand**, not the pencil. The tip is estimated from the grip, and one calibration at the start makes that estimate personal.

### 5.1 Every frame

Hand landmarks used: 4 thumb tip, 8 index tip, 12 middle tip, 5 index knuckle (MCP), 0 wrist.

```text
grip   = mean(lm[4], lm[8], lm[12])             // where the fingers pinch the pencil
axis   = normalize(lm[8] - lm[5])               // the pencil roughly continues the index finger
side   = perpendicular(axis)
handSz = |lm[9] - lm[0]|                        // hand scale, so the offset follows distance to the camera

tip    = grip + handSz * (cal.a * axis + cal.b * side)
```

Default before calibration: `cal.a = 0.55`, `cal.b = 0`.

### 5.2 Calibration on 74 (one tap, about 2 seconds)

1. Show checkpoint 1 (the head of the active brow) as a pulsing gold dot: "Touch your pencil tip to the dot."
2. When the hand has been nearly still for about 1 second (grip moves less than 0.02 × ew between frames), take the dot's live position as the true tip.
3. Solve the offset: `d = dot_live - grip`; `cal.a = dot(d, axis) / handSz`; `cal.b = dot(d, side) / handSz`.
4. Keep `cal` for the session. Offer "Recalibrate" in the PAUSE sheet.

### 5.3 Refining the tip in the pixels (optional, free)

- Cut a small window around `tip`, about 0.25 × ew across.
- Find the darkest small blob along `axis` (OpenCV, or a few lines of image code). A cosmetic pencil tip is darker than skin.
- If one is found, use it. If not, keep the hand estimate.

### 5.4 Smooth and gate

- Run a One Euro filter on `tip`.
- **Judge only when the tip is near the brow:** within 4 mm of the active guide. Further away, show plain gold, with no green and no red.

> **Honest accuracy note.** A hand-based tip estimate is less exact than the guide. Expect a few millimetres of error that changes with grip and angle. Before the client sees it, measure it on 2–3 iPhones and 2–3 Android phones. If green / red jumps, widen the band **on the server** (`ARCH_TRACE_GREEN_MM`, `ARCH_TRACE_RED_MM`, `ARCH_TRACE_HOLD_MS`). The app reads it from `/v1/config` and `/strokes`, so no app release is needed.

---

## 6. Green / red logic

### 6.1 The distance in millimetres

Work in the eye-line frame, so the result doesn't depend on how far the phone is:

```text
P        = toLocal(tip)                                   // (s, n) in eye widths
guide    = SHAPE: active brow's outline as consecutive pairs (closed ring; REFINE: add_zone points only)
           FILL:  current hair stroke's 4 points as 3 pairs
best     = for each pair (A, B): distance from P to segment AB in eye widths; keep the smallest
d_mm     = best.distance * mm_per_ew
segId    = SHAPE: the `segment` of the nearer end (A or B) of the best pair
           FILL:  the hair stroke's `order`
```

Point-to-segment distance: `t = clamp(dot(P-A, B-A) / |B-A|², 0, 1)`, then `d = |P - (A + t(B-A))|`.

### 6.2 Colour with a dead band and a 200 ms hold

```text
tol = strokes.tracing_tolerance          // {green_mm: 1.5, red_mm: 2.5, hold_ms: 200}

if   d_mm < tol.green_mm: wanted = GREEN
elif d_mm > tol.red_mm:   wanted = RED
else:                     wanted = shown[segId]          // dead band: keep what is shown

if wanted != shown[segId]:
    if pending[segId] != wanted: pending[segId] = wanted; pendingSince[segId] = now
    elif now - pendingSince[segId] >= tol.hold_ms: shown[segId] = wanted
else:
    pending[segId] = none
```

- **Colour only `segId`.** Every other segment stays plain gold.
- When the tip moves to another segment, the old one goes back to gold. If it was traced, it keeps the "traced" tint (6.4).
- **Ignore far points:** if `d_mm` is greater than 4 mm (5.4), show nothing.

### 6.3 What each state looks like

The second cue is for colour-blind users, so never rely on colour alone.

| State | Colour | Line |
|---|---|---|
| Guide, idle | Gold `#C9A84C` | 1.5 pt, solid |
| On the line | Green `#3FBF6A` | **3 pt, solid** (heavier) |
| Off the line | Red `#E0565B` | 1.5 pt, **dashed** (4 on, 3 off) |
| Locked outline (FILL step) | Gold at 60% | 1 pt, solid, no feedback |
| Traced segment | Gold at 100% | 2 pt, solid |

- No fill, ever. No score and no percentages, ever.
- **Confirm with the client** that green / red replaces the spec's heavier-gold / dashed-rose wording. The backend is the same either way.

### 6.4 When a segment counts as "traced"

- A SHAPE segment is traced when the tip has been GREEN over at least 70% of its length.
- A hair stroke is traced when the tip has passed within `green_mm` of its last point (the tip) after starting near its root.

---

## 7. The two-step flow and the controls

### 7.1 Per brow

```text
SHAPE:  show outline (REFINE: add zones only) → green / red per segment
        when every segment is traced, or she taps DONE → lock the outline
FILL:   show hair_strokes[0] → she follows it → next stroke ... (REFINE: add_zone strokes only)
        after the last stroke, or she taps DONE → this brow is complete
then:   MOVE TO RIGHT / LEFT → same two steps on the other brow
```

### 7.2 Controls

Translucent, floating, with thumbs-reach spacing:

| Control | What it does |
|---|---|
| **LEFT / RIGHT** (toggle, top) | Active brow. Only the active brow shows feedback; the other is plain gold at 40%. |
| **MOVE TO RIGHT ›** | Switches the active brow once the first is complete. Sends stage 75-08 / 76-08. |
| **DRAW** | Tracing on: the tip is judged and progress is recorded. |
| **ERASE** | While held, clears "traced" from segments or strokes under the tip. Use it after she wipes off a stray mark. |
| **UNDO** | Removes the last recorded stretch of progress. |
| **RESET** | Clears this brow's progress and goes back to SHAPE. Confirm with a sheet first. |
| **DONE** | Ends the current step: SHAPE → FILL, or FILL → brow complete. |
| **PAUSE** | 75-09 / 76-09: freezes the frame and shows the zoomed section. |
| **×** | 75d Exit Confirmation. |

ERASE / UNDO / RESET affect the app's record of progress, not the pencil on her skin.

### 7.3 Layout

- **Camera:** full screen, edge to edge, including under the status bar. It replaces the current 56% preview.
- **Controls:** one bottom bar, 64 pt tall:
  - background `#080808` at 45% with a background blur;
  - 1 pt gold border at 30%;
  - icons 22 pt with labels 9 pt Montserrat;
  - keep it inside the safe area.
- **LEFT / RIGHT and the step label** ("1 SHAPE" / "2 FILL"): a small pill under the notch, same translucent style.
- **Magnifier:** a circle at the top centre, 120 pt across, 1 pt gold ring:
  - shows the camera around `tip` at 2.5× zoom, with the guide and the colour state drawn inside it;
  - visible only while the tip is near the brow (5.4);
  - moves to the opposite top corner if her hand is under it.
- **Mini-map:** top-left, about 96 × 48 pt:
  - the active brow's outline in gold;
  - `checkpoints` as small numbered dots 1–4;
  - traced segments filled in gold;
  - in FILL, the current hair stroke highlighted.
- **Prompts:** one line, centred above the bar, from spec section 8 ("Follow the line.", "Bring this stroke back to the guide.", "Softly fill this area.").

### 7.4 Landscape

74a / 75g: the same layout, rotated. The magnifier goes top-right and the controls go down the right edge. All maths stays in camera-image pixels.

---

## 8. Stages to send

Stages only move forward. Send each one once; skipping is allowed. FINISH needs stage 10. The prefix is 75 for SCULPT and 76 for REFINE.

| Stage | Send when |
|---|---|
| 01 Session begins | BEGIN TRACING on 74 |
| 02 First strokes | First GREEN on the first brow |
| 03 Partway | Half the SHAPE segments of the first brow are traced |
| 04 Stroke drift | First RED that holds (only if still before 05) |
| 05 Correction resolved | GREEN again after that red |
| 06 Zone change | SHAPE → FILL on the first brow |
| 07 One brow complete | FILL done on the first brow (show NEXT BROW) |
| 08 Second-brow transition | MOVE TO RIGHT / LEFT |
| 09 Paused · zoomed | PAUSE on the second brow (optional) |
| 10 Both brows complete | Second brow done → FINISH → `/complete` → 77 |

Events: `light_low` (75b), `tracking_lost` (75c), `hand_occlusion` (75e), `recovered` (75f), `interrupted` / `resumed` (75a), `landscape` / `portrait`, `paused`, `tracking_failed` (→ 49c).

---

## 9. Performance

- Camera at 30 fps, 720p is enough. Run the Face Landmarker every frame and the Hand Landmarker every frame, with 1 hand.
- Keep the `/strokes` response in memory. Never call it per frame.
- Draw with the GPU (Metal / SceneKit overlay on iOS; OpenGL / Canvas on Android). Recompute only the 4 corner points and the tip each frame.
- If either model drops below 15 fps, show 75b-style "Hold still" guidance rather than a lagging line.

---

## 10. Checklist before the client sees it

- [ ] 36a BEGIN opens the live camera (73), not the finger guide.
- [ ] The gold line sits on her brow and stays there as she turns her head (both brows, both orientations).
- [ ] With a pencil on the line: the nearest segment is green and heavier. Off the line: red and dashed. In between: no flicker.
- [ ] Only one segment is coloured at a time.
- [ ] SHAPE locks, then FILL shows one hair stroke at a time.
- [ ] REFINE shows only the add zones and add-zone hair strokes.
- [ ] The magnifier follows the tip; the mini-map shows the 4 numbered points.
- [ ] The Bold tail never goes past her face edge, including at LENGTH +.
- [ ] Face lost → the line disappears. Hand over the brow → the line holds still.
- [ ] Measured tip error on real phones is written down and sent to the backend, so the tolerance can be set.
