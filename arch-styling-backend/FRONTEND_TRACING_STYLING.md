# ARCH: Tracing Coach and Realistic Styling (frontend guide)

**For:** the mobile (frontend) developer.
**Date:** 10 December 2026, after the client demo of 9 December.
**Why:** the client was unhappy with two things.
- **Tracing:** "the line moves again and again", and there was no coaching or score.
- **Styling:** the brows "look unrealistic".

The backend side of both is done and tested locally; it ships with the next server deploy (see `BACKEND_HANDOVER.md` section 14). This file is the app side.

## Build 12: what changed after build 11 (11 December 2026)

Build 11 was good work and passes the flow against staging. Two things still failed for the client on a real phone:

| # | Problem | Server | App, build 12 |
|---|---|---|---|
| **B1** | 29: picking a skin tone changes nothing | **Server side.** The images never reached the server (they were in a git-ignored folder). They are now tracked in git and arrive with the next deploy. `preview.url` also comes back without `colour`, and `/v1/config` → `library.ok` reports whether the images are present. | **No change needed.** After the deploy, check: tone row → all 8 tiles and the preview change. Optional: if `library.ok` is false, keep the bundled pictures without trying the URLs. |
| **B2** | The line still moves while she draws on her face | `stabilisation` is now version 2, with firmer numbers | **Implement T1 v2** (below), mainly: **lock the frame while a hand is near her face or a stroke is in progress**, scale and angle from **both outer eye corners**, and ignore one-frame jumps. Read every number from `/strokes`. |

Also:
- Staging media URLs showing 8010 is a server set-up problem; we're fixing it. Nothing for the app.
- Please get one **real deep-skin face scan** from the tester to the backend.
- Test live tracing with a real pencil on a phone, not only on the simulator.

---

Work in this order: **T1 → T2 → T3 → T4 → S1 → S2 → T5.** Older notes in `FRONTEND.md` and `FRONTEND_UI_FIXES.md` still apply. Where they disagree with this file, this file wins.

---

## Part 1 · Styling (screen 29 and every try-on picture)

### S1 · Screen 29: tiles and preview follow her skin tone

The client supplied real photographed brows: 6 skin tones × 8 styles × 3 intensities, Full and Ombre. When she picks a skin tone, **every tile and the large preview switch to that tone's images.**

**Call:**
```
GET /v1/styles?tone=<fair|light|medium|tan|deep|rich>&finish=<full|ombre>&intensity=<understated|defined|deliberate>&colour=<colour id>
```
- Every parameter is optional.
- Leave `tone` empty and the server uses her saved skin tone, else Medium. `tone_from` in the response tells you which: `request`, `brow_profile` or `default_medium`.

**Call it again** whenever she changes tone, finish, intensity or brow colour. Keep the previous images on screen until the new URLs arrive, so nothing flashes.

**Each style card now has:**

| Field | Use |
|---|---|
| `tile.url` | The tile image, already cropped by the server. It shows the whole brow plus a sliver of lid and lash line, as in the client's mockup. Aspect **1.6 : 1** (`tile.aspect`). Show it with `aspectFit`, and don't crop it again. |
| `tile.crop` | `[x0, y0, x1, y1]` as fractions of the square source image. You only need it if you crop `tile.source_url_512` yourself. Prefer `tile.url`. |
| `preview.url` | The large preview: same tone, with the chosen finish, intensity and brow colour. A Dark Brown preview is the client's original photo; other colours are recoloured on the server. |
| `supports_ombre` | Show the Full / Ombre control on every style except Straight and Micro (FRONTEND_UI_FIXES U4). |

Top level: `tone`, `tone_from`, `finish`, `intensity`, `colour`.

**Rules:**
- **Never bundle brow images in the app.** The client may refresh images under the same file names, and the server serves them with long cache headers per version.
- The style **tiles always come from the library** (tone images), even when she has a scan.
- Once she has a scan, the large preview is **her own render** (`POST /v1/tryon/render`, below). Before a scan, use `preview.url`.

### S2 · Try-on renders are now photographed hair: show them as they are

Every picture from `POST /v1/tryon/render` (29, 30, 32 to 36, Compare 35b, My Looks) now uses the client's photographed brow hair, warped onto her face, in place of the drawn strokes. Old cached pictures are retired (cache version `r5`), so the server draws new ones.

**App side:**
- **No overlays, tint, blur or opacity on the render.** Show the JPEG exactly as returned. Any extra layer brings back the "sticker" look.
- **Do not cache render URLs** across style, colour, intensity or finish changes; always use the URL from the latest response.
- The first render of a new combination takes about 1 s. Show the previous image with a small spinner, not a blank view.

---

## Part 2 · Tracing coach (36a → 73 → 75 / 76 → 77)

What the client wants, in one line: a still, thin, golden dotted outline sits on each brow; she traces it (1 SHAPE), then fills it (2 FILL); the line turns green on the line, holds her colour in between, and turns red and heavier off the line; then she gets Before / After with a score like "92% Accurate", and Retry or Save.

### T1 · Stop the line from moving (the main complaint): stabilisation v2

`GET /v1/tracing/sessions/{id}/strokes` → **`stabilisation`** (`version: 2` since 11 December). **Read every number from it; hard-code none.** Implement exactly this:

1. **Anchor:**
   - The origin of each brow's frame comes from that brow's own eye corners (right 133 / 33, left 362 / 263).
   - **Scale and angle come from the span between both outer eye corners (33 ↔ 263)**, not from one eye. At BEGIN TRACING, average 10 frames and fix `k = span / active eye width`. After that, eye width = span / k.
   - The nose bridge (168, 6) steadies the angle.
   - **Never anchor on brow landmarks.**
2. **Filter the frame, not the points:** One Euro on origin x, origin y, scale and angle (`filter`: min_cutoff 0.5, beta 0.003, d_cutoff 1.0).
3. **Dead zone:** keep the last frame until her face moves more than `dead_zone` (0.04 ew, 3%, 2°), then ease to the new frame over `ease_ms` (150).
4. **Reject jumps:** a new frame more than `reject_jumps.max_step_ew` (0.20) away is a landmark glitch. Ignore it unless it lasts `confirm_ms` (300).
5. **Lock at BEGIN TRACING.**
6. **Lock while drawing (new, the fix for "it moves while I draw"):**
   - The frame doesn't change **at all** while a stroke is in progress, or while Hand Landmarker sees a hand inside her face box grown by 30%. (Build 11 froze only when the hand was over the brow, but a hand anywhere near the eye drags the eye-corner landmarks.)
   - Release `release_after_ms` (400) after the hand leaves, then update once, and only if the dead zone is exceeded.
7. **Realign:** if, while locked, her face has moved more than `realign.move_ew` (0.15) for `after_ms` (700), show "Hold still - realigning", then ease once to the new frame.
8. **Freeze** on PAUSE; when her face is lost (75c), hide the guide and never let it drift.
9. **Strokes in face space:** store each point as `(s_ew, n_ew)` using the frame in force when it was drawn. Redraw from the current frame.
10. **Photo mode** never moves.

**Done when, on a real phone with a real pencil:**
- the outline doesn't move at all during a stroke, or while her hand is near her face;
- with her face still and no hand, it moves less than 1 px over 10 s;
- a small head turn between strokes is followed in one smooth ease.

### T2 · The screen (live camera or her photo)

All the text and styling come from `strokes.ui`, so nothing is hard-coded:

| Item | Value from `ui` |
|---|---|
| Outline | Thin dotted line: `#C9A84C`, 1.5 pt, dash `[2, 4]`, drawn from `brows.<side>.outline` |
| Brow toggle | Left / Right. **Start on Left** (`start_brow`). After Left is done, show the button "Move to Right". |
| Progress | "1 SHAPE", then "2 FILL" (`progress`) |
| Status | "Left Brow Active" / "Right Brow Active" (`status_line`; also `brow_status` in every attempt response) |
| Toolbar | Draw · Erase · Undo · Reset · Done |
| Magnifier | A circle at the top: 120 pt, 2.5× zoom. It follows the pencil point and shows the camera, guide and her strokes. |

**Two modes:**
- **Live camera** (default): front camera, full screen, with face tracking, as in T1.
- **Photo:** if the camera is refused, unavailable, or she chooses it, trace on `strokes.photo.url` (her scan photo). Its size is in `photo.width` / `photo.height`. In this mode, `outline` `x` / `y` are fractions of that photo.

### T3 · Live colour: green / in between / red (on the phone, every frame)

Use `strokes.feedback` (also in `GET /v1/config` → `tracing_feedback`):

| Distance from the pencil point to the guide | Colour of her line |
|---|---|
| ≤ `on_line.max_mm` (1.5 mm) | Green `#2FBF71` |
| between the two | Her brow colour. **The colour already shown holds** (no flicker). |
| ≥ `off_line.min_mm` (2.5 mm) | Red `#E5484D`, and the line is **1.8× heavier** |

- **SHAPE** measures to the nearest point of the outline. **FILL** measures to the inside of the outline (anywhere inside counts as 0).
- Convert eye widths to mm with `brows.<side>.mm_per_ew`.
- Keep a colour for at least `hold_ms` before changing it.

### T4 · Send each stroke at pen-up; the server scores it

```
POST /v1/tracing/sessions/{id}/attempts
{ "brow": "left", "step": "shape", "space": "ew", "mode": "append",
  "strokes": [ [ {"s_ew": 0.12, "n_ew": -0.03}, ... ] ] }
```

**Fields:**
- `space`:
  - `ew`: points in face space, as stored in T1.6 (live camera);
  - `photo`: `{x, y}` as fractions of `photo.url`.
- `mode`:
  - `append`: send only the new stroke at each pen-up;
  - `replace`: after **Undo** or **Erase**, send her whole remaining drawing for that brow and step.
- At most 400 strokes per call.

**Response:**
- `strokes[i].status[]`: per point `on_line` / `in_between` / `off_line`. **Recolour the stroke she just drew from this**, so the final colours match the score.
- `score`: `precision`, `coverage`, `accuracy` and `label`. SHAPE also returns `traced_segments`, which you can use to tick the parts of the outline she has covered.

**Toolbar:**

| Button | Call |
|---|---|
| Draw / Erase | Erase removes points locally, then sends `replace` |
| Undo | Drop the last stroke locally, then send `replace` |
| Reset | `DELETE /v1/tracing/sessions/{id}/attempts?brow=left&step=shape` (this brow, this step) |
| Done | SHAPE → FILL on this brow; after FILL on Left → "Move to Right"; after FILL on Right → T5 |

Keep reporting stages with `PATCH /v1/tracing/sessions/{id}` as before, so `/complete` knows both brows are done.

### T5 · Final screen: Before / After, score, Retry or Save

```
GET /v1/tracing/sessions/{id}/result
```
Call this while the session is still active.

| Field | Use |
|---|---|
| `before.face` / `before.eyes` | Before image |
| `after.face` / `after.eyes` | After: her render with the style she traced |
| `traced` | Optional: her actual tracing drawn on her photo in green / red |
| `label` | "92% Accurate" (`accuracy` holds the number, plus per brow and per step detail) |
| `copy` | Title and button text |

**Buttons:**
- **Retry:**
  1. `DELETE /v1/tracing/sessions/{id}/attempts` (no query: clears everything);
  2. go back to Left, 1 SHAPE.
- **Save:**
  1. `POST /v1/tracing/sessions/{id}/complete`;
  2. if it returns `state: 1`, then `POST /v1/tracing/sessions/{id}/save`.
  - The accuracy is stored on the look as `look.tracing.label`. Show it on My Looks.

After `/complete` the session is closed (409 on attempts). To trace again, start a new session.

### How the score is worked out (if she asks)

- Precision is how much of what she drew is on the line. Coverage is how much of the guide (SHAPE) or of the brow (FILL) she covered.
- Each step scores `2PC/(P+C)`. A brow is 60% SHAPE + 40% FILL. The overall score is the mean of the two brows.

---

## Checklist before the next client build

- [ ] 29: switching tone changes all 8 tiles and the preview. The tiles show brow + lid sliver, 1.6 : 1, not cropped again.
- [ ] Try-on pictures are shown untouched (no tint or overlay), and refresh on every change.
- [ ] Real phone, real pencil: the outline doesn't move during a stroke or with her hand near her face. Face still for 10 s: no movement. A small head turn between strokes: one smooth ease.
- [ ] Starts on Left; "Left Brow Active"; 1 SHAPE → 2 FILL; "Move to Right".
- [ ] Green / in between / red with the heavier red line; the magnifier follows the pencil.
- [ ] Undo, Erase, Reset and Done all work; the colours after pen-up match the server.
- [ ] The final screen shows Before / After, "NN% Accurate", Retry and Save. Retry clears and restarts; Save shows the look in My Looks with its score.
- [ ] Photo mode works with the camera refused (never a crash; see FRONTEND_UI_FIXES U1).
