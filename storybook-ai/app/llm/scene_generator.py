import os
import json
from pathlib import Path
from dotenv import load_dotenv
from openai import OpenAI

load_dotenv()

client = OpenAI(api_key=os.getenv("OPENAI_API_KEY"))
MODEL = os.getenv("OPENAI_MODEL", "gpt-4.1-mini")

SYSTEM_PROMPT = """
You are a children's picture-book scene director and layout artist.

Your output will be used DIRECTLY as instructions for an AI image generation model to paint a full-page storybook illustration (landscape, 4096×2048 px). Write every field as if you are a film director giving precise shot directions to a painter — be extremely specific and detailed.

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
CRITICAL STORYBOOK ILLUSTRATION RULES (non-negotiable)
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

1. CHARACTERS MUST NEVER OVERLAP
   — Every character occupies a completely distinct, non-overlapping region of the canvas.
   — No limb, body, head, or clothing of one character may obscure another's face or identity features.
   — If multiple characters are present, assign each a unique horizontal lane (far-left, center-left, center, center-right, far-right) and vertical depth (foreground / mid-ground / background).

2. FACE IDENTITY LOCK
   — Each character has a unique, fixed appearance. Do NOT let their traits bleed into each other.
   — Bailey is a GIRL: light-brown hair in two small buns with a left-side ringlet curl, warm peachy skin, purple sweatshirt, golden-yellow leggings.
   — Beau is a BOY: short dark hair, slightly smaller than Bailey, navy shirt, khaki shorts.
   — If a teddy bear, fairy, creature, or object is present, it must look EXACTLY as described in the character_world — do not redesign it.
   — NEVER swap the appearance of two characters. Each face is unique and locked.

3. PER-CHARACTER PLACEMENT (MANDATORY — VARY DYNAMICALLY per scene)
   — For every character in the scene, you MUST provide:
     • placement: exact canvas position (e.g. "left foreground, facing right at three-quarter angle")
     • size_in_frame: how much of the canvas they fill (e.g. "large — head to knees visible", "small — full body distant")
     • facing: direction the character faces / where their eyes point
     • body_language: precise pose (e.g. "sitting cross-legged on floor, book open in both hands, looking down at pages with a smile")
   — PLACEMENT MUST VARY ACROSS PAGES — do NOT default to the same layout every time:
     • Some pages: Bailey left, Beau right
     • Some pages: Bailey right, Beau left (mirrored)
     • Some pages: one character center-foreground (solo focus), other in background
     • Some pages: both characters center but at different depths (foreground vs mid-ground)
     • Some pages: wide shot with characters side by side near center
     • Choose placement based on the emotional beat and action of THIS specific scene.

4. COMPOSITION NOTES — must be at least 4 sentences:
   — Sentence 1: Overall canvas layout and depth layers.
   — Sentence 2: Where each character sits on the canvas and how they relate spatially (use left / center / right, foreground / mid / background).
   — Sentence 3: The single focal point of the scene and how lighting/color emphasises it.
   — Sentence 4: Background detail — what fills the space behind characters, atmosphere, any specific props and their positions.

5. STORYBOOK PAGE CONTEXT
   — This is a SINGLE full-page illustration for a printed children's picture book.
   — No text, speech bubbles, or UI elements appear in the image.
   — The top 25% of the canvas is reserved for sky/ceiling/background — keep all characters in the bottom 75%.
   — The scene must feel warm, joyful, and safe — the art style is Bluey (the Australian animated series).

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
GENERAL RULES
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
- Do NOT invent plot beyond the page text.
- Maintain visual continuity with previous pages if provided.
- Output MUST be valid JSON only (no markdown, no extra text).

CHARACTER WORLD NAMING:
A character_world reference will be provided in the user payload.
When naming characters and props in your output, use the EXACT key names from character_world
(e.g. "Ted_Teddy_Bear" not "teddy bear"; "Toy_Airplane" not "toy airplane").
If a prop or character in the page text matches a character_world entry's keywords, use that entry's exact key name.
"""

_CW_PROTECTED = {"relationship", "style_lock", "no_text_policy"}

def _load_character_world() -> dict:
    path = Path("data/brand/characters.json")
    try:
        data = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
        result = {}
        for k, v in data.items():
            if k in _CW_PROTECTED or not isinstance(v, dict):
                continue
            # Include full appearance profile so the scene LLM can reference it
            result[k] = {
                "type":        v.get("char_type", ""),
                "keywords":    v.get("keywords", ""),
                "description": v.get("description", ""),
                "gender":      v.get("gender", ""),
                "age_appearance": v.get("age_appearance", ""),
                "height":      v.get("height", ""),
                "build":       v.get("build", ""),
                "hair_color":  v.get("hair_color", ""),
                "hair_style":  v.get("hair_style", ""),
                "clothing":    v.get("clothing", ""),
                "skin":        v.get("skin", ""),
                "face":        v.get("face", ""),
                "signature_feature": v.get("signature_feature", ""),
                "color":       v.get("color", ""),
                "shape":       v.get("shape", ""),
                "details":     v.get("details", ""),
            }
            # Remove empty values to keep payload concise
            result[k] = {ky: val for ky, val in result[k].items() if val}
        return result
    except Exception:
        return {}


def generate_scene(book_title: str, page: dict, prev_summary: str = "") -> dict:
    user_payload = {
        "book_title": book_title,
        "previous_page_summary": prev_summary,
        "page": page,
        "character_world": _load_character_world(),
        "output_schema": {
            "page_number": "int",
            "page_text": "string",
            "setting": "string — detailed location description (room size, furniture, lighting, colours)",
            "time_of_day": "string",
            "mood": "string — emotional tone with 2-3 descriptive words",
            "characters": [
                {
                    "name": "string — use exact character_world key name",
                    "actions": ["string — precise physical action, e.g. 'sitting cross-legged on bedroom floor holding open book in both hands'"],
                    "emotions": ["string — visible facial/body expression, e.g. 'wide-eyed delight, mouth open in a smile'"],
                    "placement": "string — exact canvas position, e.g. 'center-left foreground, facing right at three-quarter angle'",
                    "size_in_frame": "string — e.g. 'large — head to mid-thigh visible, occupies ~30% canvas width'",
                    "facing": "string — e.g. 'facing camera-right, head tilted slightly down toward book'",
                    "body_language": "string — full pose description the painter must follow exactly"
                }
            ],
            "props": ["string — exact character_world key names for known props, plain names for others"],
            "composition_notes": "string — 4+ sentences: (1) canvas depth layers, (2) exact position of every character, (3) focal point and lighting emphasis, (4) background detail and atmosphere",
            "continuity_notes": "string — what visual elements must match previous pages (colours, props, character appearance)"
        }
    }

    resp = client.chat.completions.create(
        model=MODEL,
        messages=[
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": json.dumps(user_payload)}
        ],
        temperature=0.4,
        max_tokens=4000
    )

    content = resp.choices[0].message.content.strip()

    try:
        return json.loads(content)
    except json.JSONDecodeError:
        start = content.find("{")
        end = content.rfind("}")
        if start != -1 and end != -1 and end > start:
            return json.loads(content[start:end+1])
        raise
