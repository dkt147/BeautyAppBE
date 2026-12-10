# Frontend UI Fixes: App Crash, Live Camera and Dead Controls

**For:** the frontend developer.
**From:** backend, 3 December 2026. This is based on the client's latest test screenshots and on the spec *ARCH Live Brow Experience, Draft 3.2*.
**Detail lives in:** [FRONTEND.md](FRONTEND.md). Section numbers like "FRONTEND §4.1" point there.

**Work in this order:** U1 (crash) → U3 (live tracing) → U5 (74 controls) → U2 (guide screen) → U4 (Ombre toggle). Until U1 is fixed, no other tracing work can be tested on a phone.

No backend change is needed for any item here. Every endpoint below already exists in the local build, and the server deploy is being handled separately.

---

## U1 · Screen 73 (Ready to Trace): the app closes (iOS and Android). P0

**What the client sees**

- 73 shows "You're ready. READY TO TRACE · REFINE MINE" and "Opening your camera…".
- The Light, Phone and Face checks are never ticked, and the line says "Preparing your guide…".
- When she taps BEGIN, or touches the screen, the app closes on both iOS and Android.

**Likely causes, in order**

1. **No camera permission.**
   - **iOS:** opening `AVCaptureSession` without `NSCameraUsageDescription` in Info.plist kills the app at once (a TCC privacy violation, not a catchable exception).
   - **Android:** opening the camera without the runtime `CAMERA` grant throws `SecurityException`.
2. **MediaPipe loading on the UI thread.** Loading `face_landmarker.task` / `hand_landmarker.task` and creating the GPU delegate on the main thread blocks the UI. iOS kills a main thread stalled for several seconds (watchdog), and Android shows an ANR.
3. **A null guide.** The overlay is drawn before `GET /v1/tracing/sessions/{id}/strokes` has returned, so the code reads `brows.left.outline` on a null response.

**Fix**

1. **Declare the permission.**
   - **iOS:** add this to Info.plist:
     ```xml
     <key>NSCameraUsageDescription</key>
     <string>ARCH uses your camera to place the brow guide on your face while you trace.</string>
     ```
   - **Android:** add `<uses-permission android:name="android.permission.CAMERA"/>` and `<uses-feature android:name="android.hardware.camera.front" android:required="false"/>` to AndroidManifest.xml.
   - **Expo / React Native:** set this in the camera plugin config (`expo-camera` / `react-native-vision-camera`) and rebuild the native app. A JS reload is not enough.
2. **Ask for the permission before 73 opens.** Do it on **36a BEGIN**, or as the first thing on 73, before any camera call.
   - **Granted:** continue.
   - **Denied:** never open the camera. Show 49c "Let's do this another way." (OPEN THE GUIDE → 45, TRY TRACING AGAIN → asks again).
   - **Permanently denied:** TRY TRACING AGAIN opens the phone's Settings page for the app.
3. **Start the camera only after permission is granted.**
   - Run MediaPipe set-up on a **background thread**: a `DispatchQueue` (iOS), `Executors` / a coroutine (Android), or a worklet / frame processor (RN).
   - Create the landmarkers **once** per session, and reuse them on 73, 74 and 75/76.
   - Close them when the session ends (77, 75d LEAVE SESSION, or the app going to the background).
4. **Gate BEGIN as the spec says (73):**
   - **Light, Phone and Face** are measured **live**, so the camera has to be running on 73.
   - **Product** is ticked by her.
   - **BEGIN** is active only when all four are ticked. It goes to 74.
   - **While the camera or models are still loading:** show "Opening your camera…" and keep BEGIN disabled. A tap on a disabled BEGIN must do nothing.
5. **Never draw the guide before `/strokes` returns 200.**
   - Hold the response in session state (FRONTEND D2) and draw only from it.
   - On `SCAN_REQUIRED` (409), go to 22. On a 5xx, go to 88.
6. **Wrap the camera start in try / catch.** Any failure (camera busy, no front camera, model load error) goes to **49c**. It must never crash.

> **Note on when the camera starts.** The brief asked for the camera to start only after Product is ticked and BEGIN becomes active. That can't work as written: on 73, BEGIN needs the Light, Phone and Face checks, and those need the camera already running. So the order is **permission → camera + MediaPipe (background) → live checks pass + Product ticked → BEGIN active → 74**. The camera must never be opened before permission is granted, and never on the UI thread.

**Done when:** on a fresh install, on one iPhone and one Android phone:
- 73 asks for camera access once;
- the three checks tick on their own;
- BEGIN lights up after Product is ticked and goes to 74 without closing;
- denying access shows 49c instead of crashing.

---

## U2 · Home → "Draw your tracing guide" (45 → 46) shows a stock photo. P1

**What the client sees**

- **45:** "Draw the shape you want to keep." shows the sample model's face.
- **46:** TRACE YOUR BROW OUTLINE shows the **same stock model photo** (the one from the drawing), not her.

**How this path works (spec Draft 3.2, 45 to 49c)**

- This card is the **hand-drawn guide**: she draws on her own face with her fingertip.
- It is separate from live tracing (36a → 73 → 74 → 75/76).
- It must also work when live tracing isn't available (49c) and when the phone is offline (87). So it can't **depend** on the camera.

**Fix**

1. **45, step 1 "Frame your face in the guide":** BEGIN DRAWING opens the **live front camera** full screen, with Face Landmarker running (same set-up as U1: permission first, background thread).
   - Show a face-frame outline. When her face is centred and steady, capture **one frame** of her face.
   - The capture can be automatic, or done with a shutter tap.
2. **46 / 47 / 48:** she draws with her fingertip on **that captured frame of her own face**, with pinch-zoom.
   - Drawing on a moving live feed isn't usable, so freeze the frame for drawing.
   - LEFT / RIGHT, MOVE TO RIGHT, DRAW, ERASE, UNDO, RESET and DONE each work on the active brow only (spec 46–48).
3. **No camera:** if access is denied or she is offline, use her **stored scan photo** instead:
   - `GET /v1/scans/latest` → `before_images.face`;
   - or `GET /v1/tryon/before?scan_id=…`.
   - Only if she has no scan, offer to scan (22).
4. **Never use a bundled or sample image** on 45–49 (Client Review 1, P0: "Every picture must be her").

**Done when:** 46 shows her own face, either from the camera or from her scan, never the model's.

---

## U3 · Screens 75 / 76 (Trace Mode): no live camera, so she can't trace. P0

**What the client sees**

- The tracing screen shows a still image of a person.
- There is no live camera feed, and nothing responds to her pencil.

**Fix:** follow FRONTEND §2–§7. In short:

1. **73 → 74 → 75/76 is one camera session.**
   - The **live front camera** fills the screen (aspect-fill, mirrored for display).
   - Face Landmarker runs every frame; Hand Landmarker runs from 74 on.
   - No still image appears at any point. 77 shows her saved look image (T9).
2. **The gold guide line.** For each point in `brows.<side>.outline` (and `centre_line`, `hair_strokes`, `checkpoints`) from `/strokes`, place it with **`s_ew` / `n_ew`** and the **live** eye corners. See FRONTEND §4.1:
   ```
   origin = inner eye corner (live landmark: right 133, left 362)
   x_axis = unit vector inner → outer corner (right 33, left 263)
   y_axis = x_axis rotated 90° toward the forehead
   ew     = |outer − inner| in camera pixels
   point  = origin + s_ew·ew·x_axis + n_ew·ew·y_axis
   ```
   - Do this in **raw camera pixels**, then mirror for display (FRONTEND §4.3).
   - **Never** plot `x` / `y`: those are fractions of the *scan photo*.
   - Smooth the corners with a One Euro filter (FRONTEND §4.2).
   - Lock the placement at BEGIN TRACING.
3. **Pencil tip and green / red** (FRONTEND §5–§6):
   - Hand Landmarker gives the tip, with one calibration tap on 74.
   - Get the distance to the guide in mm using `mm_per_ew`.
   - Colour by `tracing_tolerance` from `/v1/config`: green ≤ 1.5 mm, red ≥ 2.5 mm, a dead band in between, and a 200 ms hold.
4. **The two-step flow and controls** (FRONTEND §7, D2, D3):
   - SHAPE (outline segments) → FILL (`hair_strokes` in order).
   - PAUSE, ZOOM, BROW DONE, NEXT BROW, CONTINUE and FINISH all act on **one session state object**.
   - Send stage changes with `PATCH /v1/tracing/sessions/{id}`.
5. **When the face is lost (75c):** remove the overlay; never leave it floating. When her hand covers the brow (75e), dim the held guide and never draw it over the hand.

**Done when:**
- she sees herself live on 74 and 75/76, with the gold outline sitting on her own brow as she turns her head slowly;
- her pencil tip shows green on the line and red off it;
- both brows can be completed and FINISH reaches 77.

---

## U4 · Screen 29 (Style Selector): the Full / Ombre control is missing on some styles. P1

**What the client sees**

- Some styles show the FULL | OMBRE control and some don't.
- In the screenshot (Rounded · Chestnut), the caption reads `ROUNDED · CHESTNUT · OMBRE`, but there is **no control on the preview**, so she can't switch back to Full.

**The rule (spec Draft 3.2, section 2 and entry 29)**

| Style | Control |
|---|---|
| Arch, Structured, Feathered, Bold, Sharp, **Rounded** | **Always shown** on the preview |
| **Straight, Micro** | Removed. Preview and caption show Full, with no suffix |

**Fix**

1. **Draw the control from the rule above.** Read it from `GET /v1/catalogue` → `styles[].supports_ombre`; it is false only for `straight` and `micro`. Don't use image-loading state, layout state or a per-tile flag.
   - Show the control on the **preview panel**, at the bottom centre, 10 pt above its bottom edge.
   - Size: 176 × 36 pt visible, with a hit area of 88 × 44 pt per segment.
   - Fill `#080808` at 84%, with a 1 pt `#C9A84C` border.
   - It sits **on top of** the image, so it must not be clipped by the image view or hidden while the image loads.
2. **Starting state:** use `GET /v1/styles` → `remembered_finish`. If it is `null`, select **FULL**.
3. **On a tap:** send `POST /v1/tryon/render` with the new `finish`, then show the returned image (FRONTEND D8).
   - The server remembers the finish for her account.
   - Never send `ombre` for Straight or Micro: the server answers 422.
4. **Straight or Micro tapped:** hide the control and render with `finish: "full"`.
   - Keep her Ombre choice in the app (the server keeps it too).
   - When she returns to a style that has Ombre, show the control again **with her last finish selected**.
5. **Caption:** `STYLE · COLOUR`, plus ` · OMBRE` only when Ombre is selected and shown. The caption must always match the control.
6. **With a scan, the preview must be her own face** (`/v1/tryon/render` → `images.eyes`), not a library brow image.
   - The screenshot shows a library-style image under a scan account.
   - Library images are for guests or anyone with no scan, and they show **no** control.

**Done when:**
- tapping all eight styles shows the control on exactly six;
- Rounded shows it;
- switching Full ↔ Ombre changes her picture and the caption at once.

---

## U5 · Screen 74 (Make it yours): START POINT, LENGTH, THICKNESS and RESET do nothing. P0

**Fix** (the API exists; full detail in FRONTEND D2):

1. **Each tap sends one call:**
   ```
   PUT /v1/tracing/sessions/{id}/placement
   {"brow": "<activeBrow>", "start_ew": <value>}      // START POINT ‹ ›
   {"brow": "<activeBrow>", "length": <value>}        // LENGTH – +
   {"brow": "<activeBrow>", "thickness": <value>}     // THICKNESS – +
   {"brow": "<activeBrow>", "reset": true}            // RESET PLACEMENT
   ```
   - `activeBrow` is `left` or `right` (**her** side), set by tapping a brow or the LEFT / RIGHT pill.
   - The other brow must not change.
2. **Values, steps and limits** come from `/strokes` → `placement_controls`:
   - START POINT: −0.15 to +0.15, in steps of 0.03;
   - LENGTH: 0.85 to 1.15, in steps of 0.03;
   - THICKNESS: 0.70 to 1.30, in steps of 0.05.
   
   The current values are in `brows.<side>.placement`. Next value = current ± step. At a limit, disable that button.
3. **The response is the whole updated guide** (same shape as `/strokes`).
   - Replace the stored guide and redraw at once on her live face.
   - The guide must move in place, never jump.
   - LENGTH + is clamped by the server at her face edge (`max_tail_s_ew`).
4. **Taps:**
   - Debounce to about 150 ms.
   - Drop out-of-order responses: keep a request counter and ignore any response older than the latest.
   - On `SESSION_CLOSED` (409), return to 36.
5. **Touch areas:** 44 × 44 pt each. Where they overlap, the nearest centre wins. A touch inside BEGIN TRACING always belongs to BEGIN TRACING.
6. **Landscape (74a):** keep the placement.
7. **BEGIN TRACING:** go to 75-01 (`sculpt`) or 76-01 (`refine`) with the placed guide locked.

**Done when:**
- every tap visibly moves, lengthens or thickens the gold guide on the selected brow only;
- RESET puts it back;
- the second brow can be adjusted too.

---

## Test before sending a build

Use one iPhone and one Android phone, on a fresh install and the staging server:

1. Home → Try a brow style → 29: the Full / Ombre control shows on six styles. Rounded shows it; Straight and Micro don't.
2. 36 → TRACE THIS LOOK → 36a BEGIN → the permission prompt → 73: the checks tick live, then tick Product, then BEGIN. **No crash.**
3. 74: her live face with the gold guide; each control changes the selected brow; RESET works.
4. 75/76: a live camera, the guide stays on her brow, pencil green / red, both brows → FINISH → 77 with her picture.
5. Deny camera access on a second install: 49c shows, with no crash.
6. Home → Draw your tracing guide → 46 shows **her** face.
