import os
import io
import json
import logging
from pathlib import Path
from typing import Dict, Optional
from PIL import Image
from dotenv import load_dotenv
from google import genai

logger = logging.getLogger("storybook-ai")

load_dotenv()

CHARACTERS_PATH = Path("data/brand/characters.json")

# ── Output canvas specs — landscape 4096 × 2048 px ───────────────────────────
TARGET_W = 4096
TARGET_H = 2048

def post_process_for_print(img: Image.Image) -> Image.Image:
    """Resize generated image to exactly 4096×2048 landscape (2:1)."""
    img_ratio = img.width / img.height
    target_ratio = TARGET_W / TARGET_H

    # Scale so the image *covers* the target (zoom to fill, then center-crop)
    if img_ratio > target_ratio:
        # Image is wider than target — scale by height
        scale_h = TARGET_H
        scale_w = round(img.width * TARGET_H / img.height)
    else:
        # Image is taller than target — scale by width
        scale_w = TARGET_W
        scale_h = round(img.height * TARGET_W / img.width)
    
    img_resized = img.resize((scale_w, scale_h), Image.LANCZOS)
    
    # Precise center-crop
    crop_x = (scale_w - TARGET_W) // 2
    crop_y = (scale_h - TARGET_H) // 2
    return img_resized.crop((crop_x, crop_y, crop_x + TARGET_W, crop_y + TARGET_H))
# ─────────────────────────────────────────────────────────────────────────────

def _load_characters() -> dict:
    if CHARACTERS_PATH.exists():
        with CHARACTERS_PATH.open(encoding="utf-8") as f:
            return json.load(f)
    return {}

GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")
GEMINI_IMAGE_MODEL = os.getenv("GEMINI_IMAGE_MODEL", "gemini-3-pro-image-preview")

if not GEMINI_API_KEY:
    raise ValueError("Set GEMINI_API_KEY in .env")

client = genai.Client(api_key=GEMINI_API_KEY)

BRAND_REF_DIR = Path("data/brand/reference")
_IMG_EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp"}

def _load_brand_refs(max_px: int = 1024) -> list[tuple[str, Image.Image]]:
    """
    Dynamically load every image in data/brand/reference/.
    Returns list of (name, thumbnailed_image) tuples.
    Always thumbnails to max_px — raw reference images (4700×4000px etc) are too
    large for Gemini's multimodal window and get ignored or distorted.
    """
    if not BRAND_REF_DIR.exists():
        return []
    refs = []
    for f in sorted(BRAND_REF_DIR.iterdir()):
        if f.suffix.lower() not in _IMG_EXTENSIONS:
            continue
        img = _open_ref(str(f))
        if img:
            # Always resize — never pass a 4000px+ image as a reference
            thumb = img.copy()
            thumb.thumbnail((max_px, max_px), Image.LANCZOS)
            refs.append((f.stem.capitalize(), thumb))
    return refs

def _open_ref(path: str) -> Optional[Image.Image]:
    if not path or not os.path.exists(path):
        return None
    img = Image.open(path)
    # Force consistent mode (VERY important)
    if img.mode != "RGB":
        img = img.convert("RGB")
    return img

def _thumbnail_for_context(img: Image.Image, max_px: int = 512) -> Image.Image:
    """Return a resized copy of img fitting within max_px × max_px, preserving aspect ratio."""
    thumb = img.copy()
    thumb.thumbnail((max_px, max_px), Image.LANCZOS)
    return thumb.convert("RGB")

def _load_book_refs(book_id: str) -> list[tuple[str, Image.Image]]:
    """Load per-book reference images from data/books/{book_id}/references/."""
    refs_dir = Path("data/books") / book_id / "references"
    if not refs_dir.exists():
        return []
    result = []
    for f in sorted(refs_dir.iterdir()):
        if f.suffix.lower() not in _IMG_EXTENSIONS:
            continue
        img = _open_ref(str(f))
        if img:
            result.append((f.stem, img))
    return result
def _open_refs(paths):
    imgs = []
    for p in paths:
        img = _open_ref(p)
        if img:
            imgs.append(img)
    return imgs

def _combine_refs_side_by_side(bailey: Image.Image, beau: Image.Image) -> Image.Image:
    """
    Stronger identity anchoring: one combined reference image (no text labels).
    This often reduces drift vs sending two separate images.
    """
    # Normalize heights
    target_h = 768
    def resize_keep_aspect(im: Image.Image, h: int) -> Image.Image:
        w = int(im.width * (h / im.height))
        return im.resize((w, h))

    b1 = resize_keep_aspect(bailey, target_h)
    b2 = resize_keep_aspect(beau, target_h)

    gap = 48
    canvas = Image.new("RGB", (b1.width + gap + b2.width, target_h), (255, 255, 255))
    canvas.paste(b1, (0, 0))
    canvas.paste(b2, (b1.width + gap, 0))
    return canvas

def build_actions_block(characters: list) -> str:
    """
    Builds a clean, visual-only description of what is happening in the scene.
    One clear moment, no dialogue.
    """
    if not characters:
        return "- No character action (environment-focused scene)."

    action_lines = []

    for ch in characters:
        name = ch.get("name", "").strip()
        actions = ch.get("actions", [])

        if actions:
            # take only the first visual action
            primary_action = actions[0]
            action_lines.append(f"- {name} is {primary_action}.")
        else:
            action_lines.append(f"- {name} is present in the scene.")

    return "\n".join(action_lines)
# ─────────────────────────────────────────────
# DNA TEMPLATE BUILDER
# Technique from OpenAI community (polepole):
# Compact, labeled, machine-readable character
# spec prepended to EVERY prompt. "DO NOT DEVIATE"
# language consistently outperforms prose descriptions
# for cross-image character consistency.
# ─────────────────────────────────────────────

def _build_dna_block(name: str, entry: dict) -> str:
    """Build a compact DNA block for one character/object/location."""
    char_type = entry.get("char_type", "character")
    description = entry.get("description", "")

    # Field priority map — most identity-critical fields first
    FIELD_ORDER = [
        "gender", "age_appearance", "height", "build",
        "face", "skin", "hair_color", "hair_style", "hair_signature", "signature_feature",
        "clothing", "wings", "color", "material", "shape", "details",
        "personality_visual", "atmosphere", "lighting",
    ]
    SKIP = {"char_type", "keywords", "tags", "description", "condition", "_book_ids"}

    lines = [f"[{name.replace('_', ' ').upper()} — {char_type.upper()}]"]
    if description:
        lines.append(f"  Summary: {description}")
    for key in FIELD_ORDER:
        val = entry.get(key, "")
        if val:
            lines.append(f"  {key.replace('_', ' ').title()}: {val}")
    # Any remaining fields not in the priority list
    for key, val in entry.items():
        if key.startswith("_") or key in SKIP or key in FIELD_ORDER or not val:
            continue
        lines.append(f"  {key.replace('_', ' ').title()}: {val}")
    lines.append(f"  !! LOCK: Reproduce {name.replace('_', ' ')}'s appearance EXACTLY — DO NOT DEVIATE !!")
    return "\n".join(lines)


def _build_dna_header(page: dict, chars: dict) -> str:
    """
    Build the full DNA template header for a page.
    Characters present in the scene get DNA blocks.
    Bailey and Beau always included.
    Other characters/objects injected if they appear in scene.
    """
    scene_chars = page.get("characters", [])
    scene_props = page.get("props", [])

    scene_names_lower = {c.get("name", "").lower().replace("_", " ") for c in scene_chars}
    scene_props_lower = {p.lower().replace("_", " ") for p in scene_props if isinstance(p, str)}
    all_scene_tokens = scene_names_lower | scene_props_lower

    PROTECTED_META = {"relationship", "style_lock", "no_text_policy"}

    dna_blocks = []

    # Always include Bailey and Beau
    for key in ("Bailey", "Beau"):
        entry = chars.get(key, {})
        if entry:
            dna_blocks.append(_build_dna_block(key, entry))

    # Include other characters/objects that appear in this scene
    for key, entry in chars.items():
        if key in ("Bailey", "Beau") or key in PROTECTED_META or not isinstance(entry, dict):
            continue
        char_type = entry.get("char_type", "character")
        name_lower = key.lower().replace("_", " ")
        keywords = {k.strip().lower() for k in entry.get("keywords", "").split(",") if k.strip()}

        if char_type in ("character", "creature"):
            # Characters always included — they may appear even if not named in scene
            include = True
        else:
            # Objects/locations only if referenced in scene
            include = name_lower in all_scene_tokens or bool(keywords & all_scene_tokens)

        if include:
            dna_blocks.append(_build_dna_block(key, entry))

    if not dna_blocks:
        return ""

    header = (
        "==========================================================\n"
        "  CHARACTER DNA -- DO NOT DEVIATE FROM THESE SPECS\n"
        "  These are FROZEN. Reproduce IDENTICALLY on every page.\n"
        "==========================================================\n\n"
        + "\n\n".join(dna_blocks)
        + "\n\n"
        "==========================================================\n"
        "  END DNA -- NOW GENERATE THE SCENE BELOW\n"
        "=========================================================="
    )
    return header


# -------------------------
# SCENE PROMPT BUILDER
# -------------------------
def build_page_prompt(page: dict) -> str:
    page_no = page.get("page_number")
    page_text = page.get("page_text", "")
    setting = page.get("setting", "")
    time_of_day = page.get("time_of_day", "")
    mood = page.get("mood", "")
    characters = page.get("characters", [])
    props = page.get("props", [])
    composition = page.get("composition_notes", "")
    continuity = page.get("continuity_notes", "")

    # Build rich per-character staging block from all available scene fields
    char_lines = []
    for ch in characters:
        name         = ch.get("name", "")
        actions      = "; ".join(ch.get("actions", []))
        emotions     = "; ".join(ch.get("emotions", []))
        placement    = ch.get("placement", "")
        size_frame   = ch.get("size_in_frame", "")
        facing       = ch.get("facing", "")
        body_lang    = ch.get("body_language", "")
        parts = [f"CHARACTER: {name.replace('_', ' ').upper()}"]
        if placement:   parts.append(f"  Canvas position : {placement}")
        if size_frame:  parts.append(f"  Size in frame   : {size_frame}")
        if facing:      parts.append(f"  Facing          : {facing}")
        if body_lang:   parts.append(f"  Pose / body lang: {body_lang}")
        if actions:     parts.append(f"  Actions         : {actions}")
        if emotions:    parts.append(f"  Expression      : {emotions}")
        char_lines.append("\n".join(parts))

    chars_block = "\n\n".join(char_lines) if char_lines else "- (no characters listed)"
    actions_block = build_actions_block(characters)
    props_block = ", ".join(props) if props else "(none)"
    spatial_zone_block = _build_spatial_zone_block(characters)

    chars = _load_characters()
    dna_header = _build_dna_header(page, chars)

    b = chars.get("Bailey", {})
    beau = chars.get("Beau", {})

    b_gender       = b.get("gender", "Girl")
    b_age          = b.get("age_appearance", "~9 years")
    b_height       = b.get("height", "slightly taller than Beau")
    b_build        = b.get("build", "slim child proportions")
    b_face         = b.get("face", "")
    b_skin         = b.get("skin", "")
    b_hair_color   = b.get("hair_color", "light brown")
    b_hair_texture = b.get("hair_texture", "soft, natural")
    b_hair_style   = b.get("hair_style", "two small buns")
    b_hair_sig     = b.get("hair_signature", "")
    b_clothing     = b.get("clothing", "")

    beau_gender    = beau.get("gender", "Boy")
    beau_age       = beau.get("age_appearance", "~7 years")
    beau_height    = beau.get("height", "clearly shorter than Bailey")
    beau_build     = beau.get("build", "small, active child proportions")
    beau_face      = beau.get("face", "")
    beau_skin      = beau.get("skin", "")
    beau_hair      = ", ".join([beau.get("hair_color", "brown"), beau.get("hair_length", "short"), beau.get("hair_style", "slightly tousled")])
    beau_clothing  = beau.get("clothing", "")
    relationship   = chars.get("relationship", "Bailey and Beau must always look like the SAME siblings on every page.")
    style_lock     = chars.get("style_lock", "Soft watercolor storybook illustration. Gentle outlines, warm lighting. Rich, vivid, deeply saturated watercolor colors — jewel-toned, magical, and glowing. Not pastel, not washed out.")
    no_text        = chars.get("no_text_policy", "NO text of any kind anywhere in the image.")

    # Extra characters synced from Character World (those with a char_type field)
    PROTECTED = {"Bailey", "Beau", "relationship", "style_lock", "no_text_policy"}
    # Normalize underscores → spaces on both sides so "Toy_Airplane" matches "toy airplane"
    scene_char_names_lower = {c.get("name", "").lower().replace("_", " ") for c in characters if isinstance(c, dict)}
    scene_props_lower = {p.lower().replace("_", " ") for p in props if isinstance(p, str)}
    extra_identity_blocks = []
    for name, entry in chars.items():
        if name in PROTECTED or not isinstance(entry, dict):
            continue
        char_type = entry.get("char_type", "character")
        # characters/creatures → always inject if profile has any data
        # objects/props/locations → only inject when present in scene chars or props
        if char_type in ("character", "creature"):
            inject = bool(entry)  # always if exists
        else:
            name_lower = name.lower().replace("_", " ")
            inject = name_lower in scene_char_names_lower or name_lower in scene_props_lower
        if not inject:
            continue
        _SKIP_KEYS = {"char_type", "keywords", "tags", "description"}
        lines = [f"━━━━━━━━━━━━━━━━━━━━━━", f"IDENTITY LOCK — {name.upper()} ({char_type.upper()})", "━━━━━━━━━━━━━━━━━━━━━━"]
        if entry.get("description"):
            lines.append(f"Visual summary: {entry['description']}")
        for k, v in entry.items():
            if k.startswith("_") or k in _SKIP_KEYS or not v:
                continue
            lines.append(f"• {k.replace('_', ' ').title()}: {v}")
        lines.append(f"Reproduce {name}'s appearance EXACTLY. Do NOT alter any visual detail.")
        extra_identity_blocks.append("\n".join(lines))
    extra_locks_text = ("\n\n" + "\n\n".join(extra_identity_blocks)) if extra_identity_blocks else ""

    prompt = f"""{dna_header}
[NATIVE ASPECT RATIO: 2:1 WIDE LANDSCAPE]
[TARGET RESOLUTION: 4096x2048 ULTRA-DETAILED]

You are illustrating a children’s storybook page.
MANDATORY: You MUST generate the image in a 2:1 WIDE LANDSCAPE format.
All characters and background elements must occupy the horizontal space.
Do NOT generate a square or vertical image.

ABSOLUTE PRIORITY — IDENTITY LOCK (NON-NEGOTIABLE):
The character descriptions below define the TRUE and FINAL designs.
Bailey and Beau MUST remain visually identical across every page.
Do NOT redesign, reinterpret, stylize, age, or alter proportions.
If any detail is unclear, DEFAULT to the reference description, not creativity.

━━━━━━━━━━━━━━━━━━━━━━
IDENTITY LOCK — BAILEY (FEMALE)
━━━━━━━━━━━━━━━━━━━━━━
• Gender: {b_gender}
• Age appearance: {b_age}
• Height: {b_height}
• Build: {b_build}
• Face & Skin: {b_face} {b_skin}
• Hair color: {b_hair_color}
• Hair texture: {b_hair_texture}
• Hair style: {b_hair_style}
• SIGNATURE HAIR DETAIL: {b_hair_sig}
• Clothing: {b_clothing}

━━━━━━━━━━━━━━━━━━━━━━
IDENTITY LOCK — BEAU (MALE)
━━━━━━━━━━━━━━━━━━━━━━
• Gender: {beau_gender}
• Age appearance: {beau_age}
• Height: {beau_height}
• Build: {beau_build}
• Face & Skin: {beau_face} {beau_skin}
• Hair: {beau_hair}
• Clothing: {beau_clothing}

{extra_locks_text}

━━━━━━━━━━━━━━━━━━━━━━
SIBLING RELATIONSHIP
━━━━━━━━━━━━━━━━━━━━━━
{relationship}

━━━━━━━━━━━━━━━━━━━━━━
STRICT NO-TEXT POLICY (ZERO TOLERANCE)
━━━━━━━━━━━━━━━━━━━━━━
{no_text}

━━━━━━━━━━━━━━━━━━━━━━
STYLE LOCK (MANDATORY — MATCH EXACTLY)
━━━━━━━━━━━━━━━━━━━━━━
STYLE: Vibrant watercolor children's picture book illustration.
Inspired by The Gruffalo and Room on the Broom (Julia Donaldson / Axel Scheffler style).

• Soft watercolor brush textures throughout — visible watercolor grain on all surfaces
• Bright, richly saturated color palette — jewel-toned and glowing, NEVER washed-out or pastel
• Warm, magical lighting — sunlight dappling, soft inner glow, sense of wonder
• Expressive, friendly characters with large eyes and warm human faces
• Detailed, whimsical environments — lush backgrounds with depth and texture
• Character outlines: soft, slightly uneven watercolor edges (not hard cartoon outlines)
• Shadows: warm lavender or amber tones, soft and diffused — NEVER cold grey or black
• Cozy, immersive storybook atmosphere — the image must feel like a page from a high-quality picture book

Additional style rules:
{style_lock}

DO NOT use: flat vector art, hard cel shading, anime style, photorealism, cold muted tones, or stark black outlines.

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
STORYBOOK PAGE CONTEXT
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
This is a SINGLE full-page illustration for a printed children's picture book (landscape, 4096×2048 px).
The image will be paired with the text below — your job is to visualise it, NOT to write text.
Art style: vibrant watercolor children's picture book illustration, in the style of The Gruffalo — rich saturated colours, soft watercolor textures, warm magical lighting.

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
ANTI-OVERLAP LAW (ABSOLUTE — ZERO EXCEPTIONS)
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
• Every character occupies a DISTINCT, NON-OVERLAPPING region of the canvas.
• No character's face, head, or identity features may be obscured by another character or prop.
• If multiple characters are present, space them across the canvas in clearly separated positions.
• Each character's face must be FULLY VISIBLE and unobstructed at all times.
• Do NOT let one character's visual traits (hair, clothing, colours) bleed onto another character.
• Bailey is ALWAYS a girl. Beau is ALWAYS a boy. Their appearances must NEVER be confused or mixed.

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
SCENE DETAILS
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
Page text (for mood/context only — DO NOT render any text):
{page_text}

Setting:
{setting}

Time of day:
{time_of_day}

Mood:
{mood}

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
CHARACTER STAGING (follow EXACTLY — each character has a unique non-overlapping zone)
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
{chars_block}

Props (all blank/unlabelled — no text on any object):
{props_block}

{spatial_zone_block}

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
DIRECTOR'S COMPOSITION BRIEF
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
{composition}

Continuity with previous pages:
{continuity}

━━━━━━━━━━━━━━━━━━━━━━
BRAND COLOUR PALETTE — match exactly
━━━━━━━━━━━━━━━━━━━━━━
• Bailey sweatshirt: #764F84 (warm medium purple — must be clearly this hue, not faded or shifted)
• Bailey leggings: #F0C75E (warm golden yellow — vibrant, not pale)
• Beau shirt/top: #3D3B62 (deep navy-blue — dark, not bright blue)
• Beau shorts: khaki/tan
• Skin tones: warm peachy-light (never pale/grey/cold/dark)
• Bedroom walls / rugs / soft furnishings: #ECCDCA (light blush pink — warm and cozy)
• Flower accents, book spines, small decorative props: #C84A71 (bright pink — vivid accent)
• Sky, water, window frames, toy details: #3B85A6 (dark turquoise — rich and cool contrast)
• Overall palette: rich, vivid, deeply saturated watercolor tones throughout — including backgrounds. Jewel-toned and magical. Full saturation on character clothing. Lit with warm sunlight or indoor warmth.
• Shadows: warm tints (lavender or amber) — NEVER cold grey or black shadows
• Incorporate brand colours naturally in scene elements — do not force all colours into every scene, only where appropriate

━━━━━━━━━━━━━━━━━━━━━━
COMPOSITION ZONE RULE (MANDATORY)
━━━━━━━━━━━━━━━━━━━━━━
• The TOP 25% of the image is a SAFE ZONE — place ONLY sky, background scenery, or ceiling here
• All characters, focal props, and main action MUST be in the BOTTOM 75% of the image
• This is required for text overlay placement — do not place characters near the top edge

━━━━━━━━━━━━━━━━━━━━━━
COMPOSITION BALANCE
━━━━━━━━━━━━━━━━━━━━━━
• Use rule of thirds — characters should be offset slightly left or right, not dead-centre
• Foreground (characters) must be clearly separated from background
• Leave breathing room around characters — avoid cropping at edges
• Background complements the characters — does not compete or distract
• Soft directional lighting from one warm source (not flat/ambient)

━━━━━━━━━━━━━━━━━━━━━━
FINAL OUTPUT RULES
━━━━━━━━━━━━━━━━━━━━━━
• One single illustration
• Style MUST look like a page from a high-quality watercolor children's picture book (The Gruffalo / Room on the Broom direction)
• Bailey and Beau must match the identity lock EXACTLY
• Bailey’s LEFT-SIDE ringlet curl MUST be clearly visible (mandatory identity feature)
• No text anywhere in the image
• If forced to choose: character accuracy > scene creativity > style accuracy
• Illustrations must feel warm, vibrant, and inviting — not muted or washed out
• Colors must be rich and saturated throughout — background AND foreground



""".strip()


    return prompt


# def generate_image_for_page(page: Dict) -> Image.Image:
#     prompt = build_page_prompt(page)

#     bailey_img = _open_ref(REF_BAILEY)
#     beau_img = _open_ref(REF_BEAU)

#     contents = [prompt]

#     # Best: one combined anchor (stronger identity lock)
#     if bailey_img and beau_img:
#         anchor = _combine_refs_side_by_side(bailey_img, beau_img)
#         contents.append(anchor)
#     else:
#         # fallback: whatever exists
#         if bailey_img:
#             contents.append(bailey_img)
#         if beau_img:
#             contents.append(beau_img)

#     response = client.models.generate_content(
#         model=GEMINI_IMAGE_MODEL,
#         contents=contents,
#     )

#     for part in getattr(response, "parts", []) or []:
#         if getattr(part, "inline_data", None):
#             return part.as_image()

#     raise RuntimeError("No image returned (Gemini responded text-only).")
# def generate_image_for_page(page: Dict) -> Image.Image:
#     prompt = build_page_prompt(page)

#     bailey_img = _open_ref(REF_BAILEY)
#     beau_img = _open_ref(REF_BEAU)

#     contents = [prompt]

#     # Best: one combined anchor (stronger identity lock)
#         # if bailey_img and beau_img:
#         #     anchor = _combine_refs_side_by_side(bailey_img, beau_img)
#         #     contents.append(anchor)

#     if bailey_img and beau_img:
#         anchor = _combine_refs_side_by_side(bailey_img, beau_img)
#         contents.append(anchor)
#     # ✅ ADD THESE LINES (easy fix)
#     for p in REF_BAILEY:
#         img = _open_ref(p)
#         if img:
#             contents.append(img)

#     for p in REF_BEAU:
#         img = _open_ref(p)
#         if img:
#             contents.append(img)

#     else:
#         # fallback: whatever exists
#         if bailey_img:
#             contents.append(bailey_img)
#         if beau_img:
#             contents.append(beau_img)

#     response = client.models.generate_content(
#         model=GEMINI_IMAGE_MODEL,
#         contents=contents,
#     )

#     for part in getattr(response, "parts", []) or []:
#         if getattr(part, "inline_data", None):
#             return part.as_image()

#     raise RuntimeError("No image returned (Gemini responded text-only).")

def _build_identity_block(char: dict) -> str:
    """
    Build a structured identity lock text block from a character's profile JSON.
    Used as part of the Gemini prompt to anchor visual consistency.
    """
    import json as _json
    name = char.get("name", "")
    char_type = char.get("char_type", "character")
    description = char.get("description", "")
    profile_raw = char.get("profile", "{}")

    try:
        profile = _json.loads(profile_raw) if isinstance(profile_raw, str) else (profile_raw or {})
    except Exception:
        profile = {}

    if not profile:
        # Fallback: just use the description
        return f"CHARACTER REFERENCE — {name}: {description}"

    lines = [f"IDENTITY LOCK — {name.upper()} ({char_type.upper()})"]

    if char_type in ("character", "creature"):
        field_map = [
            ("gender",          "Gender"),
            ("age_appearance",  "Age"),
            ("height",          "Height"),
            ("build",           "Build"),
            ("face",            "Face & Expression"),
            ("skin",            "Skin"),
            ("hair_color",      "Hair Color"),
            ("hair_style",      "Hair Style"),
            ("hair_signature",  "SIGNATURE HAIR DETAIL"),
            ("clothing",        "Clothing"),
        ]
    elif char_type in ("object", "prop"):
        field_map = [
            ("color",    "Color"),
            ("shape",    "Shape & Size"),
            ("material", "Material"),
            ("details",  "Details"),
            ("condition","Condition"),
        ]
    else:  # location
        field_map = [
            ("atmosphere",       "Atmosphere"),
            ("colors",           "Color Palette"),
            ("key_features",     "Key Features"),
            ("notable_elements", "Notable Elements"),
            ("lighting",         "Lighting"),
        ]

    for key, label in field_map:
        val = profile.get(key, "")
        if val:
            lines.append(f"• {label}: {val}")

    lines.append(
        f"Reproduce {name}'s appearance EXACTLY as described. "
        "Do NOT redesign, reinterpret, or alter any detail. "
        "This identity lock is NON-NEGOTIABLE."
    )

    return "\n".join(lines)


def find_matching_characters(scene: dict, book_characters: list) -> list:
    """
    Match book characters/props to a scene based on keyword overlap or explicit
    name presence in the scene's characters list.
    Returns up to 6 matched characters that have poses generated.
    """
    import re
    # Build searchable text from scene fields
    # Include underscore in split so "Toy_Airplane" in scene text → tokens ["toy","airplane"]
    scene_text = " ".join([
        scene.get("setting", ""),
        scene.get("time_of_day", ""),
        scene.get("mood", ""),
        scene.get("page_text", ""),
        " ".join(scene.get("props", [])),
        scene.get("composition_notes", ""),
        scene.get("continuity_notes", ""),
    ]).lower()
    tokens = set(re.split(r"[\s,._\-;:!?\"'()]+", scene_text))

    # Named characters explicitly listed in the scene plan
    # Expand each name into tokens so "Ted_Teddy_Bear" matches name_tokens {"ted","teddy","bear"}
    scene_char_name_tokens: set = set()
    for c in scene.get("characters", []):
        if isinstance(c, dict) and c.get("name"):
            raw = c["name"].lower()
            scene_char_name_tokens.add(raw)
            for tok in re.split(r"[\s,._\-]+", raw):
                if tok:
                    scene_char_name_tokens.add(tok)

    # Explicit props listed in the scene plan
    # Split on underscores too so "Toy_Airplane" prop → tokens {"toy","airplane"}
    scene_props_text = " ".join(
        p if isinstance(p, str) else "" for p in scene.get("props", [])
    ).lower()
    scene_props_tokens = set(re.split(r"[\s,._\-;:!?\"'()]+", scene_props_text))

    matched = []
    for char in book_characters:
        if char.get("active", 1) == 0:   # skip deactivated characters
            continue
        keywords_raw = char.get("keywords", "")
        char_keywords = {k.strip().lower() for k in keywords_raw.split(",") if k.strip()}
        name_tokens = set(re.split(r"[\s,._\-]+", char.get("name", "").lower()))

        # match if name appears in scene's explicit characters list
        name_in_scene = bool(scene_char_name_tokens & name_tokens)
        # match if name/keyword appears in scene's explicit props list (Fix A)
        prop_match = bool((char_keywords | name_tokens) & scene_props_tokens)
        # keyword/freetext match (original behaviour)
        keyword_match = bool(keywords_raw and (char_keywords | name_tokens) & tokens)

        if name_in_scene or prop_match or keyword_match:
            matched.append(char)
        if len(matched) >= 6:
            break
    return matched


def _pil_to_bytesio(img: Image.Image, fmt: str = "PNG") -> io.BytesIO:
    buf = io.BytesIO()
    img.save(buf, format=fmt)
    buf.seek(0)
    return buf


def _generate_image_gpt(
    page: Dict,
    prev_page_paths: Optional[list] = None,
    book_id: Optional[str] = None,
) -> Image.Image:
    """
    Generate an illustration using OpenAI gpt-image-1.

    DNA Template technique (OpenAI community):
    - Reference images passed via images.edit() for visual grounding
    - DNA template prepended to prompt text for character consistency
    - Progressive memory: prev pages (thumbnailed) as additional references
    - Brand refs (character sheets) always included
    """
    import base64
    import openai

    gpt_client = openai.OpenAI(api_key=os.getenv("OPENAI_API_KEY"))
    prompt = build_page_prompt(page)  # Already includes DNA header at top

    # Collect all reference images as file-like objects
    # Order: brand character sheets → book refs → prev pages (oldest→newest)
    ref_file_objs: list = []

    brand_refs = _load_brand_refs()
    for name, img in brand_refs:
        buf = _pil_to_bytesio(img)
        buf.name = f"{name}.png"
        ref_file_objs.append(buf)

    if book_id:
        book_refs = _load_book_refs(book_id)
        for name, img in book_refs:
            buf = _pil_to_bytesio(img)
            buf.name = f"book_ref_{name}.png"
            ref_file_objs.append(buf)

    if prev_page_paths:
        for p in prev_page_paths:
            raw = _open_ref(str(p))
            if raw:
                thumb = _thumbnail_for_context(raw)
                buf = _pil_to_bytesio(thumb)
                buf.name = f"prev_{Path(p).stem}.png"
                ref_file_objs.append(buf)

    try:
        if ref_file_objs:
            # Multimodal: pass reference images + DNA prompt via images.edit
            # gpt-image-1 uses the reference images as visual anchors
            response = gpt_client.images.edit(
                model="gpt-image-1",
                image=ref_file_objs,
                prompt=prompt,
                n=1,
                size="1536x1024",
            )
        else:
            # No references available — text-only generation
            response = gpt_client.images.generate(
                model="gpt-image-1",
                prompt=prompt,
                n=1,
                size="1536x1024",
            )
        image_data = base64.b64decode(response.data[0].b64_json)
        return Image.open(io.BytesIO(image_data)).convert("RGB")

    except Exception as e:
        logger.warning(f"GPT multimodal edit failed ({e}), falling back to generate-only.")
        response = gpt_client.images.generate(
            model="gpt-image-1",
            prompt=prompt,
            n=1,
            size="1536x1024",
        )
        image_data = base64.b64decode(response.data[0].b64_json)
        return Image.open(io.BytesIO(image_data)).convert("RGB")


def _build_spatial_zone_block(characters: list) -> str:
    """
    Build hard pixel-percentage coordinate zones for 1 or 2 characters.
    Prevents Gemini from placing characters in each other's spatial territory.
    """
    if not characters:
        return ""

    if len(characters) == 1:
        name = characters[0].get("name", "Character")
        return (
            "━━━━━━━━━━━━━━━━━━━━━━\n"
            "SPATIAL ZONE ENFORCEMENT (PIXEL-LEVEL — ABSOLUTE)\n"
            "━━━━━━━━━━━━━━━━━━━━━━\n"
            f"• {name}: CENTER ZONE — x=20%–80%, y=20%–95%\n"
            f"• {name}'s bounding box MUST stay within these coordinates\n"
            "• Background fills all remaining space"
        )

    if len(characters) >= 2:
        # Determine left/right from scene placement hints
        def _get_side(ch: dict) -> str:
            p = ch.get("placement", "").lower()
            return "right" if "right" in p else "left"

        chars_sorted = sorted(characters[:2], key=lambda c: (0 if _get_side(c) == "left" else 1))
        name_l = chars_sorted[0].get("name", "Character A")
        name_r = chars_sorted[1].get("name", "Character B")

        return (
            "━━━━━━━━━━━━━━━━━━━━━━\n"
            "SPATIAL ZONE ENFORCEMENT (PIXEL-LEVEL — ABSOLUTE)\n"
            "━━━━━━━━━━━━━━━━━━━━━━\n"
            f"• {name_l}: LEFT ZONE   — x=0%–42%,  y=20%–95%  ← {name_l} MUST stay inside this box\n"
            f"• {name_r}: RIGHT ZONE  — x=58%–100%, y=20%–95% ← {name_r} MUST stay inside this box\n"
            f"• CENTER BUFFER x=42%–58% MUST BE EMPTY — no character body part enters this zone\n"
            f"• ZERO OVERLAP between {name_l} and {name_r} bounding boxes\n"
            f"• Each character's face MUST be fully within their own zone\n"
            f"• {name_l}'s visual traits (hair, clothing, colours) must NOT bleed into {name_r}'s zone"
        )

    return ""


def _load_canonical_frames(book_characters: list) -> list:
    """
    Load best previously validated generated images as canonical anchors.
    Returns list of (label_str, PIL.Image) tuples.
    These are injected as the FIRST references — strongest consistency anchor.
    """
    try:
        from app.db import get_canonical_image
    except ImportError:
        return []
    frames = []
    for char in book_characters:
        char_id = char.get("id", "")
        if not char_id:
            continue
        info = get_canonical_image(char_id)
        if not info:
            continue
        img = _open_ref(info["canonical_image_path"])
        if img:
            thumb = _thumbnail_for_context(img, max_px=384)
            name = char.get("name", "Character")
            score = info.get("canonical_score", 0)
            page_no = info.get("canonical_page_number", "?")
            frames.append((
                f"CANONICAL VERIFIED FRAME — {name.upper()} "
                f"(score {score}/100 from page {page_no} — MATCH THIS EXACTLY):",
                thumb,
            ))
    return frames


def _build_contents_for_page(
    page: Dict,
    prev_page_paths: Optional[list],
    book_characters: Optional[list],
    book_id: Optional[str],
    correction_hint: Optional[str] = None,
) -> list:
    """
    Build the full Gemini multimodal contents list for one generation attempt.
    Order (most important first):
      0. Correction hint (only on retries)
      1. Identity packs — canonical + face/hair + clothing (per brand character, SEPARATED)
      2. Canonical verified frames from prior validated generations
      3. Per-book uploaded references
      4. Character World pose grids (book-level characters)
      5. Progressive style memory (previous pages thumbnailed)
      6. Scene prompt text
    """
    from app.llm.character_sheet_generator import load_identity_pack, load_character_grid

    contents = []

    # ── 0. Correction hint (retry only) ──────────────────────────────────────
    if correction_hint:
        contents.append(correction_hint)

    # ── 1. Brand reference images — ALWAYS injected first, ALWAYS separate ──────
    # These are the USER'S actual reference images for Bailey and Beau.
    # CRITICAL: thumbnail to 1024px first — raw 4000px+ images are ignored by Gemini.
    # Send EACH character SEPARATELY (not combined) to prevent identity blending.
    chars = _load_characters()

    contents.append(
        "╔══════════════════════════════════════════════════════╗\n"
        "║  MASTER REFERENCE IMAGES — HIGHEST PRIORITY         ║\n"
        "║  The images below show the EXACT appearance of each ║\n"
        "║  character. You MUST reproduce them with 95%+       ║\n"
        "║  visual fidelity. Do NOT invent or reinterpret.     ║\n"
        "╚══════════════════════════════════════════════════════╝\n"
        "Study each reference image carefully BEFORE generating.\n"
        "Every visual detail — face shape, hair, clothing colour,\n"
        "proportions — is LOCKED. Deviation is a critical error."
    )

    brand_refs = _load_brand_refs(max_px=1024)
    for ref_name, ref_img in brand_refs:
        contents.append(
            f"▼▼▼ THIS IS {ref_name.upper()} — REFERENCE IMAGE ▼▼▼\n"
            f"Reproduce {ref_name}'s face, hair, clothing, and proportions\n"
            f"EXACTLY as shown. This image overrides all other descriptions.\n"
            f"Match this reference at 95%+ fidelity in the generated scene."
        )
        contents.append(ref_img)

    # ── 1b. Identity packs (3 targeted angles) if they exist ────────────────
    # These supplement the main ref — face/hair closeup and clothing detail.
    brand_char_names = [k for k in ("Bailey", "Beau") if k in chars and isinstance(chars[k], dict)]
    for char_name in brand_char_names:
        pack = load_identity_pack(char_name)
        pack_imgs = [(k, v) for k, v in pack.items() if v is not None and k != "canonical"]
        if pack_imgs:
            contents.append(f"▶ {char_name.upper()} DETAIL REFERENCES (supplement to master ref above):")
            labels = {
                "face_hair": f"{char_name} — face and hair close-up:",
                "clothing":  f"{char_name} — clothing colour detail:",
            }
            for key, img in pack_imgs:
                contents.append(labels.get(key, f"{char_name} — {key}:"))
                contents.append(img)

    # ── 2. Canonical verified frames from prior validated pages ───────────────
    if book_characters:
        canon_frames = _load_canonical_frames(book_characters)
        if canon_frames:
            contents.append(
                "CANONICAL VERIFIED FRAMES — best previously validated generations.\n"
                "These are confirmed-correct appearances. Use as secondary identity anchor."
            )
            for label, img in canon_frames:
                contents.append(label)
                contents.append(img)

    # ── 3. Per-book uploaded references ──────────────────────────────────────
    if book_id:
        book_refs = _load_book_refs(book_id)
        if book_refs:
            contents.append(
                "BOOK-SPECIFIC REFERENCES (uploaded by author — mandatory style anchors):"
            )
            for name, img in book_refs:
                contents.append(f"Book reference — {name}:")
                contents.append(img)

    # ── 4. Character World pose grids ─────────────────────────────────────────
    if book_characters:
        matched = find_matching_characters(page, book_characters)
        if matched:
            logger.info(
                f"Page {page.get('page_number')}: injecting {len(matched)} character ref(s): "
                + ", ".join(c.get("name", "?") for c in matched)
            )
        for char in matched:
            char_book_id = char.get("book_id", "")
            char_id = char.get("id", "")
            identity_block = _build_identity_block(char)
            contents.append(identity_block)
            ref_img = load_character_grid(char_book_id, char_id)
            if ref_img:
                contents.append(ref_img)

    # ── 5. Progressive style memory ──────────────────────────────────────────
    if prev_page_paths:
        feedback_imgs = []
        for p in prev_page_paths:
            raw = _open_ref(str(p))
            if raw:
                feedback_imgs.append(_thumbnail_for_context(raw))
        if feedback_imgs:
            contents.append(
                f"PROGRESSIVE STYLE MEMORY — {len(feedback_imgs)} previously generated page(s). "
                "Match character appearance, art style, and color palette EXACTLY across all pages."
            )
            contents.extend(feedback_imgs)

    # ── 6. Scene prompt LAST ─────────────────────────────────────────────────
    contents.append(build_page_prompt(page))

    return contents


def generate_image_for_page(
    page: Dict,
    prev_page_paths: Optional[list] = None,
    book_characters: Optional[list] = None,
    book_id: Optional[str] = None,
    model: str = "gemini",
    max_retries: int = 2,
    validate: bool = True,
) -> tuple:
    """
    Generate an illustration for a single page with optional consistency validation.

    Returns: (PIL.Image, validation_info_dict)
    validation_info = {score, issues, passed, attempt} or {score: None, passed: True}

    Two-pass system:
    - Attempt 1: generate normally
    - Validate against character spec
    - If score < 75: inject correction hint and retry (up to max_retries total)
    - Always return best result even if validation never passes
    """
    if model == "gpt":
        img = _generate_image_gpt(page, prev_page_paths, book_id)
        return img, {"score": None, "issues": [], "passed": True, "attempt": 0}

    best_image = None
    best_score = -1
    best_validation = None
    correction_hint = None

    for attempt in range(max_retries + 1):
        try:
            contents = _build_contents_for_page(
                page, prev_page_paths, book_characters, book_id,
                correction_hint=correction_hint,
            )
            response = client.models.generate_content(
                model=GEMINI_IMAGE_MODEL,
                contents=contents,
            )
            img = None
            for part in getattr(response, "parts", []) or []:
                if getattr(part, "inline_data", None):
                    raw = part.inline_data.data
                    img = Image.open(io.BytesIO(raw)).convert("RGB")
                    break

            if img is None:
                raise RuntimeError("Gemini returned no image")

        except Exception as exc:
            logger.error(f"[page {page.get('page_number')}] attempt {attempt} failed: {exc}")
            if attempt == max_retries:
                if best_image is not None:
                    return best_image, {
                        "score": best_score if best_score >= 0 else None,
                        "issues": best_validation.all_issues if best_validation else [],
                        "passed": False,
                        "attempt": attempt,
                    }
                raise
            continue

        # Validate unless disabled
        if not validate:
            return img, {"score": None, "issues": [], "passed": True, "attempt": attempt}

        try:
            from app.llm.character_identity_validator import validate_page_image, build_correction_hint
            chars = _load_characters()
            validation = validate_page_image(img, page, chars)
            logger.info(
                f"[page {page.get('page_number')}] attempt {attempt}: "
                f"score={validation.overall_score} passed={validation.passed}"
            )
        except Exception as exc:
            logger.warning(f"[validator] error on attempt {attempt}: {exc}")
            # Treat validator failure as neutral pass — don't block image saving
            return img, {"score": None, "issues": [], "passed": True, "attempt": attempt}

        if validation.overall_score > best_score:
            best_image = img
            best_score = validation.overall_score
            best_validation = validation

        if validation.passed:
            return img, {
                "score": validation.overall_score,
                "issues": validation.all_issues,
                "passed": True,
                "attempt": attempt,
            }

        if attempt < max_retries:
            correction_hint = build_correction_hint(validation, attempt)
            logger.info(
                f"[page {page.get('page_number')}] score {validation.overall_score} < 75 "
                f"— retrying with correction hints"
            )

    # All retries exhausted — return best attempt
    return best_image, {
        "score": best_score if best_score >= 0 else None,
        "issues": best_validation.all_issues if best_validation else [],
        "passed": False,
        "attempt": max_retries,
    }