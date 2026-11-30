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
