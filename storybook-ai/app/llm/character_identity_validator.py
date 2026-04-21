import os
import json
import logging
from dataclasses import dataclass, field
from pathlib import Path
from PIL import Image
from dotenv import load_dotenv
from google import genai

load_dotenv()

BRAND_REF_DIR = Path("data/brand/reference")

logger = logging.getLogger("storybook-ai")

PASS_THRESHOLD = 75
GEMINI_VALIDATOR_MODEL = os.getenv("GEMINI_VALIDATOR_MODEL", "gemini-2.5-flash")

_api_key = os.getenv("GEMINI_API_KEY")
if not _api_key:
    raise ValueError("Set GEMINI_API_KEY in .env")

_validator_client = genai.Client(api_key=_api_key)


@dataclass
class CharacterCheckResult:
    name: str
    score: int
    gender_correct: bool = True
    hair_correct: bool = True
    clothing_correct: bool = True
    signature_correct: bool = True
    issues: list = field(default_factory=list)


@dataclass
class ValidationResult:
    overall_score: int
    characters: list
    all_issues: list
    passed: bool
    raw: dict = field(default_factory=dict)


def _build_spec_block(chars_json: dict, scene_char_names: set) -> str:
    lines = []
    for char_name in ("Bailey", "Beau"):
        entry = chars_json.get(char_name)
        if not entry or not isinstance(entry, dict):
            continue
        present = char_name.lower() in scene_char_names or not scene_char_names
        lines.append(f"CHARACTER: {char_name}")
        lines.append(f"  Present in this scene: {'YES' if present else 'NO — skip if absent'}")
        for key in ("gender", "hair_color", "hair_style", "hair_signature", "clothing", "build", "age_appearance"):
            val = entry.get(key, "")
            if val:
                lines.append(f"  {key}: {val}")
        lines.append("")
    return "\n".join(lines)


VALIDATOR_PROMPT = """You are a quality-control inspector for a children's storybook illustration system.

The FIRST images in this message are the OFFICIAL REFERENCE images for each character.
The LAST image is the newly GENERATED illustration that needs to be scored.

Your job: compare the characters in the GENERATED image against the REFERENCE images.
Score 0-100 based on visual similarity — how closely does the generated character match the reference?

{spec_block}

Scoring criteria (visual comparison against reference images):
- 90-100: Near-perfect visual match to reference — same face, hair, clothing colors, proportions
- 75-89: Good match, only minor deviations from reference
- 50-74: Noticeable drift from reference (wrong hair color/style, wrong clothing colors)
- 0-49: Major failure — character looks nothing like the reference image

If a character is NOT present in the scene, set score to null and skip.

For each present character, check against the REFERENCE IMAGE:
1. Face shape and gender match the reference
2. Hair: color, style, and signature details match the reference exactly
3. Clothing: colors and style match the reference exactly
4. Body proportions and age appearance match the reference
5. No identity blending between characters

Respond ONLY with valid JSON, no markdown fences:
{{
  "characters": [
    {{
      "name": "Bailey",
      "score": 85,
      "gender_correct": true,
      "hair_correct": false,
      "clothing_correct": true,
      "signature_correct": false,
      "issues": ["hair color differs from reference — should be dark brown with ringlet curl on left"]
    }},
    {{
      "name": "Beau",
      "score": 90,
      "gender_correct": true,
      "hair_correct": true,
      "clothing_correct": true,
      "signature_correct": true,
      "issues": []
    }}
  ],
  "overall_score": 87,
  "notes": "brief observation about reference match"
}}"""


def validate_page_image(
    image: Image.Image,
    page: dict,
    chars_json: dict,
) -> ValidationResult:
    """
    Use Gemini Vision (text model) to score a generated image against character spec.
    Returns ValidationResult with score 0-100 and list of issues.
    Never raises — on any failure returns a neutral score of 50.
    """
    scene_char_names = {c.get("name", "").lower() for c in page.get("characters", [])}
    spec_block = _build_spec_block(chars_json, scene_char_names)
    prompt = VALIDATOR_PROMPT.format(spec_block=spec_block)

    try:
        # Load reference images — these are the ground-truth the generated image must match
        contents = []
        ref_names = [("Bailey", "bailey"), ("Beau", "beau")]
        for display_name, file_stem in ref_names:
            for ext in ("png", "jpg", "jpeg", "webp"):
                ref_path = BRAND_REF_DIR / f"{file_stem}.{ext}"
                if ref_path.exists():
                    ref_img = Image.open(ref_path)
                    ref_img.thumbnail((512, 512))
                    if ref_img.mode != "RGB":
                        ref_img = ref_img.convert("RGB")
                    contents.append(f"REFERENCE IMAGE — {display_name.upper()} (official character design):")
                    contents.append(ref_img)
                    break

        thumb = image.copy()
        thumb.thumbnail((1024, 1024))
        if thumb.mode != "RGB":
            thumb = thumb.convert("RGB")

        contents.append("GENERATED IMAGE (score this against the reference images above):")
        contents.append(thumb)
        contents.append(prompt)

        response = _validator_client.models.generate_content(
            model=GEMINI_VALIDATOR_MODEL,
            contents=contents,
        )

        text = ""
        for part in getattr(response, "parts", []) or []:
            if hasattr(part, "text") and part.text:
                text = part.text.strip()
                break

        if not text:
            raise ValueError("Validator returned empty response")

        # Strip markdown fences if model added them
        if text.startswith("```"):
            text = text.split("```")[1]
            if text.startswith("json"):
                text = text[4:]

        data = json.loads(text.strip())
        chars_out = []
        all_issues = []
        scores = []

        for c in data.get("characters", []):
            score = c.get("score")
            if score is None:
                continue
            issues = c.get("issues", [])
            all_issues.extend(issues)
            scores.append(int(score))
            chars_out.append(CharacterCheckResult(
                name=c.get("name", ""),
                score=int(score),
                gender_correct=c.get("gender_correct", True),
                hair_correct=c.get("hair_correct", True),
                clothing_correct=c.get("clothing_correct", True),
                signature_correct=c.get("signature_correct", True),
                issues=issues,
            ))

        overall = int(data.get("overall_score", min(scores) if scores else 50))
        logger.info(f"[validator] score={overall} issues={all_issues}")
        return ValidationResult(
            overall_score=overall,
            characters=chars_out,
            all_issues=all_issues,
            passed=overall >= PASS_THRESHOLD,
            raw=data,
        )

    except Exception as exc:
        logger.warning(f"[validator] failed ({exc}) — returning neutral score")
        return ValidationResult(
            overall_score=50,
            characters=[],
            all_issues=["Validator error — manual review recommended"],
            passed=False,
            raw={},
        )


def build_correction_hint(validation: ValidationResult, attempt: int) -> str:
    """Build a correction block prepended to the retry prompt."""
    lines = [
        f"⚠️  CORRECTION REQUIRED (attempt {attempt + 1} of 3) ⚠️",
        "The previous generation had these specific identity errors. Fix them NOW:",
        "",
    ]
    for issue in validation.all_issues:
        lines.append(f"  ✗ {issue}")
    lines += [
        "",
        "Do NOT introduce new errors while fixing these.",
        "Re-read the CHARACTER DNA block above before generating.",
        "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━",
    ]
    return "\n".join(lines)
