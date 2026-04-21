import os
import json
from dotenv import load_dotenv
from openai import OpenAI

load_dotenv()

client = OpenAI(api_key=os.getenv("OPENAI_API_KEY"))
MODEL = os.getenv("OPENAI_MODEL", "gpt-4.1-mini")

SYSTEM_PROMPT = """
You are a children's storybook art director building a visual character bible.

Read the provided story and identify every distinct visual element that needs a
consistent reference illustration for visual consistency across all pages.

Look for:
- Named characters (people, animals, creatures)
- Recurring props or objects that appear in multiple scenes
- Magical or special objects central to the story
- Distinctive creatures, pets, or companions
- Key locations or environments that repeat

For each element, provide a STRUCTURED profile that an illustrator can use as an identity lock.
The profile fields depend on the type:

For char_type "character" or "creature":
  profile = {
    "gender": "...",
    "age_appearance": "...",
    "height": "...",
    "build": "...",
    "face": "...",
    "skin": "...",
    "hair_color": "...",
    "hair_style": "...",
    "hair_signature": "any unique hair detail, or empty",
    "clothing": "specific colors, garments, accessories"
  }

For char_type "object" or "prop":
  profile = {
    "material": "...",
    "color": "primary colors and any secondary colors",
    "shape": "overall shape and size relative to a child",
    "details": "surface texture, markings, special features",
    "condition": "new/worn/magical/etc"
  }

For char_type "location":
  profile = {
    "atmosphere": "overall mood and feeling",
    "colors": "dominant color palette",
    "key_features": "main visual landmarks or elements",
    "notable_elements": "recurring or signature details",
    "lighting": "typical lighting conditions"
  }

Rules:
- Only include elements that ACTUALLY appear in the story text or scenes
- Do NOT include Bailey or Beau — they are handled by the base system
- If scene breakdowns are provided, prioritise characters and props that appear across MULTIPLE scenes — they need the most visual consistency
- Use the scene data to confirm which names/props are used by the illustration pipeline (match those exact names in the `name` field)
- Focus on elements that would benefit from visual consistency across pages
- Be SPECIFIC and VISUAL — write as an art director briefing an illustrator
- Output MUST be valid JSON array only — no markdown, no extra text
"""


def _summarise_scenes(scenes_data: dict) -> str:
    """Convert scenes.json into a compact scene summary string for the prompt."""
    pages = scenes_data.get("pages", {})
    if not pages:
        return ""
    lines = []
    for scene in sorted(pages.values(), key=lambda s: s.get("page_number", 0)):
        pg = scene.get("page_number", "?")
        setting = scene.get("setting", "")
        chars = [c.get("name", "") for c in scene.get("characters", []) if isinstance(c, dict)]
        props = scene.get("props", [])
        parts = []
        if setting:
            parts.append(f"setting={setting}")
        if chars:
            parts.append(f"characters=[{', '.join(chars)}]")
        if props:
            parts.append(f"props=[{', '.join(props)}]")
        lines.append(f"  Page {pg}: {'; '.join(parts)}")
    return "\n".join(lines)


def analyze_book_for_characters(book_title: str, all_pages_text: str, scenes_data: dict = None) -> list:
    """
    Analyze full book text (and optional scene breakdowns) and return a list of visual elements
    with structured profiles.
    Returns list of dicts: {name, description, keywords, char_type, profile}
    """
    user_payload = {
        "book_title": book_title,
        "story_text": all_pages_text,
        "output_schema": [
            {
                "name": "string — short identifier (use underscore for multi-word names, e.g. Toy_Airplane)",
                "description": "string — one-sentence visual summary for an illustrator",
                "keywords": "string — comma-separated trigger words (singular, plural, synonyms)",
                "char_type": "character | creature | prop | object | location",
                "profile": "object — structured visual profile (fields depend on char_type, see instructions)"
            }
        ]
    }

    if scenes_data:
        scene_summary = _summarise_scenes(scenes_data)
        if scene_summary:
            user_payload["generated_scene_breakdowns"] = (
                "These scenes were already generated for illustration — use the character and prop names "
                "listed here as the canonical names in your output:\n" + scene_summary
            )

    resp = client.chat.completions.create(
        model=MODEL,
        messages=[
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": json.dumps(user_payload)}
        ],
        temperature=0.3,
        max_tokens=4000
    )

    content = resp.choices[0].message.content.strip()

    try:
        result = json.loads(content)
        if isinstance(result, list):
            return _normalise(result)
        if isinstance(result, dict):
            for v in result.values():
                if isinstance(v, list):
                    return _normalise(v)
        return []
    except json.JSONDecodeError:
        start = content.find("[")
        end = content.rfind("]")
        if start != -1 and end != -1 and end > start:
            return _normalise(json.loads(content[start:end + 1]))
        raise


def _normalise(items: list) -> list:
    """Ensure every item has a profile field serialised as a JSON string."""
    out = []
    for item in items:
        profile = item.get("profile", {})
        if isinstance(profile, dict):
            item["profile"] = json.dumps(profile)
        elif not isinstance(profile, str):
            item["profile"] = "{}"
        out.append(item)
    return out
