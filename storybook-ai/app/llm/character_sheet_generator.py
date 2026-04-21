import os
import io
import json
from pathlib import Path
from typing import Optional
from PIL import Image
from dotenv import load_dotenv
from google import genai

load_dotenv()

GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")
GEMINI_IMAGE_MODEL = os.getenv("GEMINI_IMAGE_MODEL", "gemini-3-pro-image-preview")

if not GEMINI_API_KEY:
    raise ValueError("Set GEMINI_API_KEY in .env")

client = genai.Client(api_key=GEMINI_API_KEY)

POSE_REFERENCE_SIZE = 512  # px — reference use only, not print canvas

_CHARACTERS_PATH = Path("data/brand/characters.json")

def _get_style_ref() -> str:
    """Load style_lock from characters.json for consistent style reference."""
    try:
        if _CHARACTERS_PATH.exists():
            data = json.loads(_CHARACTERS_PATH.read_text(encoding="utf-8"))
            return data.get("style_lock", "")
    except Exception:
        pass
    return ""

# ── Per-type prompts (intentionally separate — style keyword drives model behaviour) ──

def _build_character_prompt(name: str, description: str, pose: str) -> str:
    style_ref = _get_style_ref()
    style_note = f"\nSTYLE REFERENCE: {style_ref}" if style_ref else ""
    return f"""Children's book character reference sheet. Style: Bluey (Australian animated series by Ludo Studio).{style_note}

CHARACTER NAME: {name}
DESCRIPTION: {description}
POSE: {pose}

STYLE:
- MATCH the Bluey animated series art style exactly
- Clean 2D cartoon lines: smooth, rounded, consistent dark outline weight
- Flat cel shading with soft warm shadow tones — no gradients, no 3D rendering
- Bright, saturated, jewel-toned colours — vivid and immersive, never pastel or washed out
- Large expressive eyes, soft rounded face, child-friendly proportions
- Full body visible head-to-toe, centred on plain WHITE background
- No scene, no environment, no props behind the character
- No text or labels

OUTPUT: single polished character illustration in Bluey style, production-ready reference sheet"""


def _build_object_prompt(name: str, description: str, view: str = "") -> str:
    style_ref = _get_style_ref()
    style_note = f"\nSTYLE REFERENCE: {style_ref}" if style_ref else ""
    view_note = f"\nVIEW: {view}" if view else ""
    return f"""IMPORTANT: This is a children's book PROP / OBJECT illustration. It is a completely inanimate object.{style_note}{view_note}

DO NOT draw a face. DO NOT add eyes. DO NOT add a mouth. DO NOT add expressions.
DO NOT anthropomorphize. This object has no face. Zero eyes. Zero expressions.

OBJECT NAME: {name}
DESCRIPTION: {description}

STYLE:
- Bluey-series prop style: clean 2D cartoon illustration, smooth rounded shapes
- Bright saturated colours, flat cel shading, dark clean outlines
- NOT chibi, NOT character style — this is a prop/object only
- Show the full object from a clear front or 3/4 angle
- Centred on plain WHITE background, no scene, no props around it

STRICTLY FORBIDDEN:
- Eyes, mouth, or any expression
- Face markings or face-like patterns
- Any living/personality treatment

OUTPUT: single clean prop illustration, Bluey art style, white background, no face"""


def _build_location_prompt(name: str, description: str, view: str = "") -> str:
    style_ref = _get_style_ref()
    style_note = f"\nSTYLE REFERENCE: {style_ref}" if style_ref else ""
    view_note = f"\nVIEW: {view}" if view else ""
    return f"""IMPORTANT: This is a children's book LOCATION / BACKGROUND illustration. No characters or faces anywhere.{style_note}{view_note}

DO NOT draw any people, animals, or characters. DO NOT put faces on any objects.
Purely scenic environment only.

LOCATION NAME: {name}
DESCRIPTION: {description}

STYLE:
- Bluey-series background style: clean 2D illustration, warm saturated colours
- Flat-to-soft cel shading, clean outlines, lush detailed environment
- NOT chibi, NOT character style — purely scenic background plate
- Full establishing shot, square crop

STRICTLY FORBIDDEN:
- Any characters, people, animals, or creatures
- Faces on clouds, trees, sun, moon, or any object
- Eyes or expressions anywhere

OUTPUT: single clean background/scenery illustration in Bluey style, no characters, no faces"""


# ── Single-call 2×2 grid prompt builders ──────────────────────────────────────
# One Gemini call generates ALL 4 panels in one coherent image → consistent character.

GRID_SIZE_3x3 = 1536  # characters/creatures: 3×3 grid, 512px per cell
GRID_SIZE_2x2 = 1024  # objects/props/locations: 2×2 grid, 512px per cell


def _build_character_grid_prompt(name: str, description: str, related_scenes: list = None) -> str:
    style_ref = _get_style_ref()
    style_note = f"\nSTYLE REFERENCE: {style_ref}" if style_ref else ""

    scenes_block = ""
    if related_scenes:
        lines = []
        for s in related_scenes:
            page_num = s.get("page_number", "?")
            setting = s.get("setting", "")
            time_of_day = s.get("time_of_day", "")
            mood = s.get("mood", "")
            # Collect this character's actions + emotions from the scene
            char_name_norm = name.lower().replace("_", " ")
            actions, emotions = [], []
            for c in s.get("characters", []):
                if isinstance(c, dict) and c.get("name", "").lower().replace("_", " ") == char_name_norm:
                    actions = c.get("actions", [])
                    emotions = c.get("emotions", [])
                    break
            detail_parts = [a for a in actions] + [e for e in emotions]
            detail = ", ".join(detail_parts) if detail_parts else ""
            meta = ", ".join(filter(None, [setting, time_of_day, mood]))
            line = f"• Page {page_num} ({meta})"
            if detail:
                line += f": {detail}"
            lines.append(line)
        scenes_block = (
            "\n\nSTORY APPEARANCES — pages where this character appears:\n"
            + "\n".join(lines)
            + "\n\nUse these appearances to capture this character's personality, energy, and emotional range across the 9 panels."
        )

    return f"""Generate a professional CHARACTER REFERENCE SHEET for a children's storybook.
Style: Bluey (Australian animated series by Ludo Studio) — clean 2D vector cartoon.{style_note}

CHARACTER: {name}
DESCRIPTION: {description}

CHARACTER IDENTITY LOCK — every attribute below must be IDENTICAL across all 9 panels.
Treat this as a legally binding character bible:
  FACE: exact same face shape, eye colour, eye size, nose, mouth in every panel
  HAIR: exact same hair colour, cut, and every strand detail in every panel
  SKIN/FUR TONE: exact same tone in every panel — no variation allowed
  CLOTHING: exact same garments, colours, and accessories in every panel
  PROPORTIONS: exact same height, head size, limb length in every panel{scenes_block}

OUTPUT: a SINGLE square image divided into exactly 9 equal panels, 3 columns × 3 rows.

PANEL RULE: Panel 1 (top-left) establishes the definitive canonical look.
Panels 2–9 are direct copies of that SAME individual shown from different angles.
Do NOT redesign, reinterpret, or vary any feature between panels.
Every panel is the same person — not a cousin, not a similar character — the EXACT SAME individual.

PANEL LAYOUT (left-to-right, top-to-bottom):
• Panel 1 (top-left)    — Full-body FRONT view: A-pose, neutral expression, head-to-toe — CANONICAL
• Panel 2 (top-centre)  — FACE CLOSE-UP: front-facing, identical to panel 1 face
• Panel 3 (top-right)   — SIDE PROFILE LEFT: full body, facing left — same hair/clothes as panel 1
• Panel 4 (mid-left)    — SIDE PROFILE RIGHT: full body, facing right — same hair/clothes as panel 1
• Panel 5 (mid-centre)  — 3/4 PERSPECTIVE: full body, turned slightly — same character as panel 1
• Panel 6 (mid-right)   — FULL-BODY BACK VIEW: standing upright — same hair/clothes as panel 1
• Panel 7 (bot-left)    — ACTION POSE: energetic — same face/hair/clothes as panel 1
• Panel 8 (bot-centre)  — CLOTHING DETAIL: close-up of outfit — identical colours to panel 1
• Panel 9 (bot-right)   — HANDS / FEET DETAIL: close-up — matching skin/fur tone to panel 1

STYLE (apply equally to all 9 panels):
• Bluey animated series art style — clean 2D cartoon, thick consistent dark outlines, flat cel shading
• No gradients, bright saturated jewel-toned colours, large expressive eyes, child-friendly proportions
• Plain WHITE background in every panel, character fully visible in each panel

STRICT CONSISTENCY RULES:
• Same eye colour in panel 1 → same eye colour in ALL panels — zero exceptions
• Same hair colour in panel 1 → same hair colour in ALL panels — zero exceptions
• Same clothing in panel 1 → same clothing in ALL panels — zero exceptions
• Any deviation from panel 1's appearance is an ERROR

No text, no labels, no visible border lines between panels.
Output: single square image, 3×3 grid, 9 panels, plain white background in every panel."""


def _build_object_grid_prompt(name: str, description: str) -> str:
    style_ref = _get_style_ref()
    style_note = f"\nSTYLE REFERENCE: {style_ref}" if style_ref else ""
    return f"""Generate a 2×2 OBJECT REFERENCE SHEET for a children's storybook.
Style: Bluey (Australian animated series by Ludo Studio).{style_note}

OBJECT: {name}
DESCRIPTION: {description}

The output must be a SINGLE square image divided into exactly 4 equal panels (2 columns × 2 rows).
ALL 4 panels show the EXACT SAME OBJECT — same colours, proportions, and details.

PANEL LAYOUT:
• TOP-LEFT    — Front view: full front-facing, centred, complete object
• TOP-RIGHT   — 3/4 angle: front-right perspective showing depth and dimension
• BOTTOM-LEFT — Side profile: clean left-side silhouette of the object
• BOTTOM-RIGHT — Close-up detail: zoomed in on the most distinctive features and textures

STYLE (apply to all 4 panels equally):
• Bluey prop style — clean 2D cartoon illustration, smooth rounded shapes
• Bright saturated colours, flat cel shading, dark clean outlines
• Plain WHITE background in every panel, object fully visible
• STRICTLY NO face, eyes, mouth, or expression on the object — it is inanimate

CONSISTENCY — same colours, shape, and key details across all 4 panels.
No text, no labels, no visible border lines between panels.
Output: single square image containing the 2×2 grid of 4 object views."""


def _build_location_grid_prompt(name: str, description: str) -> str:
    style_ref = _get_style_ref()
    style_note = f"\nSTYLE REFERENCE: {style_ref}" if style_ref else ""
    return f"""Generate a 2×2 LOCATION REFERENCE SHEET for a children's storybook.
Style: Bluey (Australian animated series by Ludo Studio).{style_note}

LOCATION: {name}
DESCRIPTION: {description}

The output must be a SINGLE square image divided into exactly 4 equal panels (2 columns × 2 rows).
ALL 4 panels show the SAME location — consistent colours, lighting, and key features.

PANEL LAYOUT:
• TOP-LEFT    — Wide establishing shot: full panoramic view of the entire location
• TOP-RIGHT   — Ground-level view: as if standing inside, showing foreground and mid-ground in detail
• BOTTOM-LEFT — Focal detail: the single most iconic or distinctive feature of this location, close-up
• BOTTOM-RIGHT — Elevated overview: bird's eye or raised angle showing the layout and scale

STYLE (apply to all 4 panels equally):
• Bluey background style — clean 2D illustration, warm saturated colours
• Flat-to-soft cel shading, clean outlines, lush detailed environments
• NO characters, people, animals, or creatures in any panel
• NO faces on clouds, trees, sun, moon, or any object

CONSISTENCY — same colour palette, lighting direction, and key landmarks across all 4 panels.
No text, no labels, no visible border lines between panels.
Output: single square image containing the 2×2 grid of 4 location views."""


def _build_grid_prompt(character: dict, related_scenes: list = None) -> str:
    """Select the right grid prompt based on char_type."""
    name = character.get("name", "")
    description = character.get("description", "") or name
    char_type = character.get("char_type", "character")
    if char_type in ("character", "creature"):
        return _build_character_grid_prompt(name, description, related_scenes=related_scenes)
    elif char_type in ("object", "prop"):
        return _build_object_grid_prompt(name, description)
    else:
        return _build_location_grid_prompt(name, description)


def _generate_grid_image(prompt: str, size: int = GRID_SIZE_2x2) -> Image.Image:
    """Single Gemini call → returns the grid image resized to size × size."""
    response = client.models.generate_content(
        model=GEMINI_IMAGE_MODEL,
        contents=[prompt],
    )
    for part in getattr(response, "parts", []) or []:
        if getattr(part, "inline_data", None):
            raw = part.inline_data.data
            img = Image.open(io.BytesIO(raw)).convert("RGB")
            return img.resize((size, size), Image.LANCZOS)
    raise RuntimeError("No image returned from Gemini")


def _crop_cells(grid: Image.Image, cols: int) -> list:
    """Crop a cols×cols grid into individual cell images, left-to-right top-to-bottom."""
    cell_w = grid.width // cols
    cell_h = grid.height // cols
    cells = []
    for row in range(cols):
        for col in range(cols):
            cells.append(grid.crop((
                col * cell_w,       row * cell_h,
                (col + 1) * cell_w, (row + 1) * cell_h,
            )))
    return cells


def save_brand_character_ref(name: str, char_data: dict) -> str:
    """
    Generate a reference sheet for a brand-level character and save to data/brand/reference/.
    These are used as global references injected into every page generation.

    Characters/creatures → 3×3 grid saved as {name.lower()}.png
    Objects/props → 2×2 grid saved as {name.lower()}.png
    """
    ref_dir = Path("data/brand/reference")
    ref_dir.mkdir(parents=True, exist_ok=True)

    char_type = char_data.get("char_type", "character")
    is_character = char_type in ("character", "creature")
    size = GRID_SIZE_3x3 if is_character else GRID_SIZE_2x2

    char_with_name = {**char_data, "name": name}
    prompt = _build_grid_prompt(char_with_name)
    grid = _generate_grid_image(prompt, size=size)

    out_path = ref_dir / f"{name.lower()}.png"
    grid.save(str(out_path), "PNG")
    return str(out_path)


def save_character_poses(character: dict, book_id: str, char_id: str, related_scenes: list = None) -> list:
    """
    Generate a reference sheet grid for a character/object/location in ONE Gemini call.

    Characters/creatures → 3×3 grid (1536×1536), 9 panels of different angles
    Objects/props/locations → 2×2 grid (1024×1024), 4 panels of different views

    Saves:
      reference_grid.png — full grid used for page generation injection and UI thumbnails
    Returns list of saved file paths.
    """
    char_type = character.get("char_type", "character")
    is_character = char_type in ("character", "creature")
    size = GRID_SIZE_3x3 if is_character else GRID_SIZE_2x2

    poses_dir = Path("data/books") / book_id / "characters" / char_id
    poses_dir.mkdir(parents=True, exist_ok=True)

    # Single API call → full grid image
    prompt = _build_grid_prompt(character, related_scenes=related_scenes)
    grid = _generate_grid_image(prompt, size=size)

    grid_path = poses_dir / "reference_grid.png"
    grid.save(str(grid_path), "PNG", dpi=(96, 96))

    return [str(grid_path)]


def load_character_pose(book_id: str, char_id: str, pose_num: int = 1) -> Optional[Image.Image]:
    """Load a saved pose image for keyword-matching injection into page prompts."""
    pose_path = Path("data/books") / book_id / "characters" / char_id / f"pose_{pose_num:02d}.png"
    if not pose_path.exists():
        return None
    img = Image.open(pose_path)
    if img.mode != "RGB":
        img = img.convert("RGB")
    return img


def load_character_grid(book_id: str, char_id: str) -> Optional[Image.Image]:
    """
    Load the 2×2 reference grid for injection into page prompts.
    Falls back to pose_01 for characters generated before the grid feature.
    """
    grid_path = Path("data/books") / book_id / "characters" / char_id / "reference_grid.png"
    if grid_path.exists():
        img = Image.open(grid_path)
        return img.convert("RGB") if img.mode != "RGB" else img
    return load_character_pose(book_id, char_id, pose_num=1)


# ── Identity Pack — 3 targeted reference images per brand character ───────────
# Replaces single combined reference with three purpose-specific images that
# give the model separate anchors for: full body / face+hair / clothing.

IDENTITY_PACK_DIR = Path("data/brand/identity_pack")

_IDENTITY_PACK_VARIANTS = [
    {
        "key": "canonical",
        "label": "canonical full-body front pose",
        "instruction": (
            "Full body head-to-toe, A-pose (arms slightly away from body), "
            "facing front, neutral expression, plain WHITE background. "
            "This is the master canonical reference — every detail must be perfect."
        ),
        "size": 768,
    },
    {
        "key": "face_hair",
        "label": "face and hair close-up",
        "instruction": (
            "Head and neck only (shoulders just visible for context). "
            "Show exact hair colour, hair style, and signature hair detail with maximum clarity. "
            "Front-facing, slightly warm lighting, plain WHITE background. "
            "No body below the collar."
        ),
        "size": 512,
    },
    {
        "key": "clothing",
        "label": "clothing detail close-up",
        "instruction": (
            "Torso only (chin to mid-thigh), showing the exact clothing with colour accuracy. "
            "Match hex colours precisely. Show fabric texture, any logos/patterns/accessories. "
            "Front-facing, plain WHITE background. No face in frame."
        ),
        "size": 512,
    },
]


def _build_identity_pack_prompt(name: str, description: str, variant: dict) -> str:
    style_ref = _get_style_ref()
    style_note = f"\nSTYLE REFERENCE: {style_ref}" if style_ref else ""
    return f"""Generate a targeted CHARACTER IDENTITY REFERENCE image for a children's storybook system.{style_note}

CHARACTER: {name}
DESCRIPTION: {description}

THIS IMAGE TYPE: {variant['label'].upper()}

INSTRUCTION:
{variant['instruction']}

STYLE:
- Bluey animated series art style — clean 2D cartoon, consistent outlines, flat cel shading
- Bright, saturated jewel-toned colours — vivid, never pastel or washed out
- Large expressive eyes, child-friendly proportions
- No text, no labels, no background scenery

CRITICAL: This image will be used as a LOCKED IDENTITY REFERENCE injected into every scene.
Accuracy of colour and detail is more important than artistic flourish.
Reproduce {name}'s appearance EXACTLY per the description.

OUTPUT: single clean {variant['label']} illustration on white background."""


def generate_identity_pack(name: str, char_data: dict) -> dict:
    """
    Generate 3 targeted reference images for a brand-level character.
    Returns dict: {"canonical": path, "face_hair": path, "clothing": path}
    Saves to: data/brand/identity_pack/{name.lower()}_{key}.png
    """
    IDENTITY_PACK_DIR.mkdir(parents=True, exist_ok=True)
    description = char_data.get("description", "") or name

    # Enrich description from profile fields
    profile_lines = []
    for key in ("gender", "age_appearance", "hair_color", "hair_style", "hair_signature", "clothing", "skin"):
        val = char_data.get(key, "")
        if val:
            profile_lines.append(f"{key.replace('_', ' ')}: {val}")
    if profile_lines:
        description = description + "\n" + "\n".join(profile_lines)

    results = {}
    for variant in _IDENTITY_PACK_VARIANTS:
        prompt = _build_identity_pack_prompt(name, description, variant)
        try:
            response = client.models.generate_content(
                model=GEMINI_IMAGE_MODEL,
                contents=[prompt],
            )
            for part in getattr(response, "parts", []) or []:
                if getattr(part, "inline_data", None):
                    raw = part.inline_data.data
                    img = Image.open(io.BytesIO(raw)).convert("RGB")
                    s = variant["size"]
                    img = img.resize((s, s), Image.LANCZOS)
                    out_path = IDENTITY_PACK_DIR / f"{name.lower()}_{variant['key']}.png"
                    img.save(str(out_path), "PNG")
                    results[variant["key"]] = str(out_path)
                    break
        except Exception as exc:
            import logging
            logging.getLogger("storybook-ai").warning(
                f"[identity_pack] {name}/{variant['key']} failed: {exc}"
            )
    return results


def load_identity_pack(name: str) -> dict:
    """
    Load the 3-image identity pack for a brand character.
    Returns dict with keys: canonical, face_hair, clothing (PIL Images or None).
    Falls back to the old brand reference grid if pack not generated.
    """
    result = {}
    for variant in _IDENTITY_PACK_VARIANTS:
        path = IDENTITY_PACK_DIR / f"{name.lower()}_{variant['key']}.png"
        if path.exists():
            try:
                img = Image.open(path).convert("RGB")
                result[variant["key"]] = img
            except Exception:
                result[variant["key"]] = None
        else:
            result[variant["key"]] = None

    # If no pack generated yet, fall back to old brand reference
    if not any(result.values()):
        old_ref = Path("data/brand/reference") / f"{name.lower()}.png"
        if old_ref.exists():
            try:
                img = Image.open(old_ref).convert("RGB")
                result["canonical"] = img
            except Exception:
                pass

    return result


def get_identity_pack_status(name: str) -> dict:
    """Return which identity pack images exist for a brand character."""
    status = {}
    for variant in _IDENTITY_PACK_VARIANTS:
        path = IDENTITY_PACK_DIR / f"{name.lower()}_{variant['key']}.png"
        status[variant["key"]] = {
            "exists": path.exists(),
            "url": f"/media/brand/identity_pack/{name.lower()}_{variant['key']}.png" if path.exists() else None,
        }
    return status
