"""
Locked catalogue content and screen copy for screens 12 to 38.

Where the copy is quoted from the client package it says so (source=...).
Where the client has not supplied a value yet, the entry is marked
`provisional: True` so the app and the client can see what still needs a
decision. Change values here only; routers never hard-code copy.
"""

# ---------------------------------------------------------------- styles
# Grid order and readings: Developer Handoff, "Style library (eight styles,
# locked)". Ids match the Measurement JSON v1.3.1.
STYLE_ORDER = ["arch", "structured", "feathered", "bold",
               "straight", "micro", "sharp", "rounded"]

# ---------------------------------------------------------------- finishes
# Build plan M5 / Dev Notes 7: Full and Ombre. Ombre is not made for
# Straight or Micro (144 Full + 108 Ombre library images).
FINISHES = {
    "full":  {"id": "full", "name": "Full", "line": "Even colour from head to tail."},
    "ombre": {"id": "ombre", "name": "Ombre", "line": "Soft at the head, deepening toward the tail."},
}
FINISH_ORDER = ["full", "ombre"]

# ---------------------------------------------------------------- refunds
# Screen 71, one key by billing path (build plan M13). iOS is quoted from the
# screen map. Android is approved by the client but its text was not in the
# files received (None = pending). Web is empty: the line is hidden.
REFUND_WORDING = {
    "ios": "Refunds for App Store purchases are handled by Apple, under Apple’s policies.",
    "android": None,
    "web": "",
}

# --------------------------------------------------------------- languages
# Screen 57.
LANGUAGES = [
    {"id": "en-GB", "name": "English (UK)", "english_name": "English"},
    {"id": "fr", "name": "Français", "english_name": "French"},
    {"id": "es", "name": "Español", "english_name": "Spanish"},
    {"id": "de", "name": "Deutsch", "english_name": "German"},
    {"id": "ja", "name": "日本語", "english_name": "Japanese"},
    {"id": "zh", "name": "中文", "english_name": "Chinese"},
]
LANGUAGE_IDS = [lang["id"] for lang in LANGUAGES]
# Full is the base finish: every style has it. A request with no finish
# renders Full and says so (resolved_from.finish = "base_finish").
BASE_FINISH = "full"
SUPPORTS_OMBRE = {s: s not in ("straight", "micro") for s in STYLE_ORDER}

STYLE_READINGS = {
    "arch": "Pronounced lift",
    "structured": "Clean architectural line",
    "feathered": "Visible hair separation",
    "bold": "Fuller body",
    "straight": "Flat, level line",
    "micro": "Finer hair",
    "sharp": "Defined angle",
    "rounded": "Soft curve",
}

# Screen 30 (Style Applied) copy. Only Structured is drawn in the screen map;
# the other seven are drafted in the same voice and marked provisional.
STYLE_APPLIED_COPY = {
    "structured": {
        # Spec Draft 3.2, screen 30: the only style written by the client.
        "headline": "Notice how structure frames your eyes.",
        "body": "A structured line gives the upper face clear shape and quiet precision.",
        "body_by_mode": {"refine": "Your own shape, filled and groomed toward a structured line.",
                         "reshape": "A structured line gives the upper face clear shape and quiet precision."},
        "provisional": False,
    },
    "arch": {
        "headline": "Notice what the arch does to your eyes.",
        "body": "A clear, elegant lift that frames the upper face with precision.",
        "body_by_mode": {"refine": "Your own shape, filled and groomed toward an elegant arch.",
                         "reshape": "A clear, elegant lift that frames the upper face with precision."},
        "provisional": True,
    },
    "feathered": {
        "headline": "Notice how softly it settles.",
        "body": "Brushed-up texture and visible hairs keep the shape light and natural.",
        "body_by_mode": {"refine": "Your own shape, filled and brushed up toward a soft, feathered line.",
                         "reshape": "Brushed-up texture and visible hairs keep the shape light and natural."},
        "provisional": True,
    },
    "bold": {
        "headline": "Notice the presence it gives you.",
        "body": "A fuller body that holds its shape and makes the brow the point of focus.",
        "body_by_mode": {"refine": "Your own shape, filled and groomed toward a fuller line.",
                         "reshape": "A fuller body that holds its shape and makes the brow the point of focus."},
        "provisional": True,
    },
    "straight": {
        "headline": "Notice how the line carries across.",
        "body": "A level brow draws the eye across the face rather than up.",
        "body_by_mode": {"refine": "Your own shape, filled and groomed toward a level line.",
                         "reshape": "A level brow draws the eye across the face rather than up."},
        "provisional": True,
    },
    "micro": {
        "headline": "Notice how little it takes.",
        "body": "Fine, precise hairs close to the skin. Modern, clean and understated.",
        "body_by_mode": {"refine": "Your own shape, filled with fine, precise hairs.",
                         "reshape": "Fine, precise hairs close to the skin. Modern, clean and understated."},
        "provisional": True,
    },
    "sharp": {
        "headline": "Notice the lift at the peak.",
        "body": "A defined angle with a quick rise and fall gives the face a clear point of focus.",
        "body_by_mode": {"refine": "Your own shape, filled and groomed toward a defined peak.",
                         "reshape": "A defined angle with a quick rise and fall gives the face a clear point of focus."},
        "provisional": True,
    },
    "rounded": {
        "headline": "Notice how the curve softens.",
        "body": "Curved from head to tail with no hard angle. Gentle, and quietly full.",
        "body_by_mode": {"refine": "Your own shape, filled and groomed toward a soft curve.",
                         "reshape": "Curved from head to tail with no hard angle. Gentle, and quietly full."},
        "provisional": True,
    },
}

# Editorial titles (24, style x intensity): Developer Handoff, locked.
EDITORIAL_TITLES = {
    "arch":       {"understated": "A Suggestion of Lift", "defined": "The Shape That Was Always There", "deliberate": "The Highest Point"},
    "structured": {"understated": "Quietly Composed", "defined": "The One She Keeps Returning To", "deliberate": "Every Line Decided"},
    "feathered":  {"understated": "As If You Woke Up With It", "defined": "Effortless, On Purpose", "deliberate": "Full, and Still Soft"},
    "bold":       {"understated": "Strength, Held Back", "defined": "She Means It", "deliberate": "Nothing Held Back"},
    "straight":   {"understated": "Level, and Light", "defined": "The Modern Line", "deliberate": "Horizon"},
    "micro":      {"understated": "The Lightest Touch", "defined": "Fine, and Exact", "deliberate": "Every Hair Accounted For"},
    "sharp":      {"understated": "A Hint of an Edge", "defined": "Cut Clean", "deliberate": "Drawn With a Steady Hand"},
    "rounded":    {"understated": "A Gentle Turn", "defined": "Warmth, Given Shape", "deliberate": "The Full Curve"},
}

# ------------------------------------------------------------ intensities
# Names locked (Understated, Defined, Deliberate). Opacity bands from the
# master reference B3/B4 (30-40 / 60-70 / 90-100 %, default mid-point).
# Intensity changes fill weight and colour density ONLY, never shape.
INTENSITY_ORDER = ["understated", "defined", "deliberate"]

INTENSITIES = {
    "understated": {
        "name": "Understated",
        "opacity": 0.35,
        "selector_lines": ["A whisper. Barely there.", "Effortless. Natural confidence."],
        "tagline": "Present, not pronounced.",
        "body": {
            "reshape": "The style’s shape, softly placed on your brow.",
            "refine": "Your own shape, softly filled and groomed. Still unmistakably yours.",   # spec 3.2, 32
        },
    },
    "defined": {
        "name": "Defined",
        "opacity": 0.65,
        "selector_lines": ["Polished and present.", "Your everyday at its best."],
        "tagline": "Polished. Present. Effortlessly exact.",
        "body": {
            "reshape": "A brow that has clearly been thought about. Not overdone.",
            "refine": "Your own shape, filled and defined with a groomed, polished finish.",
        },
    },
    "deliberate": {
        "name": "Deliberate",
        "opacity": 0.95,
        "selector_lines": ["Precise. Intentional.", "A brow with a point of view."],
        "tagline": "This is a brow with a point of view.",
        "body": {
            "reshape": "Strong. Assured. Makes a statement without asking for permission.",
            "refine": "Your own shape, built up and sharply defined. Unmistakably groomed.",
        },
    },
}

# --------------------------------------------------------------- modes
# Screen 30a copy is quoted from the screen map.
MODES = {
    "refine": {
        "label": "REFINE MINE",
        "line": "Your own shape, filled and groomed toward the style.",
        # Working assumption (not confirmed by the client): Refine mine keeps
        # her own brow and fills / grooms it toward the style.
        "assumed_behaviour": "Keeps her own brow, fills sparse areas and grooms it toward the style shape.",
    },
    "reshape": {
        "label": "RESHAPE MINE",
        "line": "The style’s shape, placed on your brow.",
        "assumed_behaviour": "Softly conceals her own brow and renders the style’s exact shape on it.",
    },
}
MODE_INTRO = {
    "title": "TWO WAYS TO SEE IT",
    "items": [MODES["refine"], MODES["reshape"]],
    "cta": "GOT IT",
}
# Build plan M3: the remembered mode is stored per account and starts as
# Refine mine. It changes when she taps the toggle (30, 32-36, 35b). Before
# she taps, a style direction's own default_mode (screen 17) applies.
STARTING_MODE = "refine"

# ---------------------------------------------------------------- colours
# Screen 29 shows eight swatches, light to dark, with Dark Brown seventh.
# Hex values are sampled from the screen map; names other than Dark Brown
# are PROVISIONAL until the client confirms the palette.
COLOURS = [
    {"id": "blonde",       "name": "Blonde",       "hex": "#D6B081", "provisional": True},
    {"id": "light_taupe",  "name": "Light Taupe",  "hex": "#BD9970", "provisional": True},
    {"id": "taupe",        "name": "Taupe",        "hex": "#A6845F", "provisional": True},
    {"id": "light_brown",  "name": "Light Brown",  "hex": "#8C6C4E", "provisional": True},
    {"id": "medium_brown", "name": "Medium Brown", "hex": "#72573C", "provisional": True},
    {"id": "chestnut",     "name": "Chestnut",     "hex": "#5B402C", "provisional": True},
    {"id": "dark_brown",   "name": "Dark Brown",   "hex": "#422A1C", "provisional": False},
    {"id": "soft_black",   "name": "Soft Black",   "hex": "#29150B", "provisional": True},
]
COLOUR_BY_ID = {c["id"]: c for c in COLOURS}
# No default colour (Spec Rule 2). A render takes the colour from the request,
# else her brow profile (screen 15), else her scan's recommended colour.

# -------------------------------------------------------------- profile
# Screen 14 skin tone row and screen 15 "brow shades for this tone".
SKIN_TONES = [
    {"id": "fair",   "name": "Fair",   "hex": "#F3DCC4"},
    {"id": "light",  "name": "Light",  "hex": "#E9C39C"},
    {"id": "medium", "name": "Medium", "hex": "#C99A5B"},
    {"id": "tan",    "name": "Tan",    "hex": "#A86A3D"},
    {"id": "deep",   "name": "Deep",   "hex": "#7A4A2C"},
    {"id": "rich",   "name": "Rich",   "hex": "#4E2E20"},
]
SKIN_TONE_BY_ID = {t["id"]: t for t in SKIN_TONES}
UNDERTONES = ["warm", "neutral", "cool"]

# Best + two close shades per tone (screen 15). PROVISIONAL mapping: the
# client has not supplied this table. Cool undertones swap the warm
# 'close' shade for an ash one.
BROW_SHADES_FOR_TONE = {
    "fair":   {"best": "light_taupe",  "close": ["blonde", "taupe"]},
    "light":  {"best": "taupe",        "close": ["light_taupe", "light_brown"]},
    "medium": {"best": "chestnut",     "close": ["dark_brown", "medium_brown"]},
    "tan":    {"best": "dark_brown",   "close": ["chestnut", "medium_brown"]},
    "deep":   {"best": "dark_brown",   "close": ["soft_black", "chestnut"]},
    "rich":   {"best": "soft_black",   "close": ["dark_brown", "chestnut"]},
}
COOL_SWAP = {"chestnut": "medium_brown", "light_brown": "taupe", "medium_brown": "taupe"}

BROW_GOALS = [
    {"id": "shape", "name": "Shape"},
    {"id": "colour", "name": "Colour"},
    {"id": "both", "name": "Both"},
]

# Screens 16 and 17. Refined & natural copy is quoted; the other two
# confirmation lists are drafted to match and marked provisional.
STYLE_DIRECTIONS = {
    "refined_natural": {
        "name": "Refined & natural",
        "line": "Soft shaping that works with your features, not over them.",
        "confirmation": ["Arch presented first",
                         "Colours that enhance rather than overpower.",
                         "Understated intensity recommended by default"],
        "first_style": "arch",
        "default_intensity": "understated",
        "default_mode": "refine",
        "provisional": False,
    },
    "precise_defined": {
        "name": "Precise & defined",
        "line": "A brow with intention. Clear lines, confident shape.",
        "confirmation": ["Structured presented first",
                         "Colours with clear definition.",
                         "Defined intensity recommended by default"],
        "first_style": "structured",
        "default_intensity": "defined",
        "default_mode": "reshape",
        "provisional": True,
    },
    "show_me": {
        "name": "Show me what suits me",
        "line": "A brief discovery to find the shape that’s meant for you.",
        "confirmation": ["Your face scan chooses the first style",
                         "Colours matched to your tone.",
                         "Defined intensity recommended by default"],
        "first_style": None,
        "default_intensity": "defined",
        "default_mode": "reshape",
        "provisional": True,
    },
}
DIRECTION_ORDER = ["refined_natural", "precise_defined", "show_me"]

# ------------------------------------------------------------- face shapes
# Taglines: master reference, Part E2.
FACE_SHAPE_TAGLINES = {
    "oval": "Every style was made for you.",
    "round": "Soft lines deserve a beautiful lift.",
    "square": "Your structure is your statement.",
    "heart": "The most romantic face shape there is.",
    "diamond": "Rare proportions. Rare possibilities.",
    "oblong": "Length is elegance in its purest form.",
    "triangle": "Strength below. Width above. Your brow leads the eye.",
}

# ------------------------------------------------------------- error routes
# Error code -> screen the app should show. Scan errors per the screen map.
ERROR_ROUTES = {
    # accounts (M1). Codes not listed here keep the app on the same screen
    # (route_to null), except 5xx errors, which route to 88.
    "EMAIL_REGISTERED": "07",
    "AUTH_REQUIRED": "08",          # token missing / expired / revoked: refresh, else sign in
    "INVALID_CODE": "11",
    "CODE_EXPIRED": "11",
    "MEMBERSHIP_REQUIRED": "64",
    "SCAN_REQUIRED": "22",
    "FINISH_NOT_AVAILABLE": None,   # Ombre on Straight / Micro: stay on the screen
    "SERVER_ERROR": "88",
    "ACCOUNT_REQUIRED": "13",       # Scan Gate (13a for Looks / Profile)
    "CONSENT_REQUIRED": "23",
    "NO_FACE": "26",
    "MULTIPLE_FACES": "26",
    "FACE_NOT_CENTRED": "26",
    "FACE_TOO_SMALL": "26",
    "FACE_TURNED": "26",
    "BROWS_NOT_VISIBLE": "26",
    "LOW_LIGHT": "84",
    "SCAN_NOT_FOUND": "22",
    "BAD_IMAGE": "26",
}


def colour_label(colour_id: str) -> str:
    return COLOUR_BY_ID[colour_id]["name"]


def look_caption(style_id: str, intensity: str, colour_id: str, upper=False, finish: str = "full") -> str:
    """36 / 37 look name: style · intensity · colour, plus · Ombre when the
    finish is Ombre. Full adds nothing (spec Draft 3.2, screen 37)."""
    from app.catalogue.measurements import load_measurements
    name = load_measurements().style(style_id).name
    s = f"{name} · {INTENSITIES[intensity]['name']} · {colour_label(colour_id)}"
    if finish == "ombre":
        s += f" · {FINISHES['ombre']['name']}"
    return s.upper() if upper else s


def caption_29(style_id: str, colour_id: str, finish: str = "full") -> str:
    """29 caption: STYLE · COLOUR, plus · OMBRE in Ombre (spec Draft 3.2)."""
    from app.catalogue.measurements import load_measurements
    s = f"{load_measurements().style(style_id).name} · {colour_label(colour_id)}"
    if finish == "ombre":
        s += f" · {FINISHES['ombre']['name']}"
    return s.upper()
