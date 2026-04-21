# from fastapi import FastAPI, UploadFile, File
# import shutil
# import os
# import json

# from app.ingest.document_parser import parse_docx
# from app.llm.scene_generator import generate_scene

# app = FastAPI(title="Storybook AI – Milestone 1")


# @app.post("/v1/upload-docx")
# async def upload_docx(file: UploadFile = File(...)):
#     os.makedirs("data", exist_ok=True)

#     file_path = f"data/{file.filename}"
#     with open(file_path, "wb") as f:
#         shutil.copyfileobj(file.file, f)

#     extracted = parse_docx(file_path)

#     scenes = []
#     prev_summary = ""

#     for page in extracted["pages"]:
#         scene = generate_scene(
#             book_title=extracted["book_title"],
#             page=page,
#             prev_summary=prev_summary
#         )

#         prev_summary = scene["continuity_notes"]
#         scenes.append(scene)

#     output = {
#         "book_title": extracted["book_title"],
#         "scenes": scenes
#     }

#     with open("data/output/scenes.json", "w") as f:
#         json.dump(output, f, indent=2)

#     return output

from fastapi import FastAPI, UploadFile, File, HTTPException, BackgroundTasks
import shutil
import os
import json
from datetime import datetime
from pathlib import Path
from PIL import Image, ImageOps
from dotenv import load_dotenv
load_dotenv()


from app.ingest.document_parser import parse_docx
from app.llm.scene_generator import generate_scene
from app.utils import slugify
import logging
import re
from typing import List, Set, Optional

# --- LOGGING CONFIGURATION ---
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler("app.log"),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger("storybook-ai")

# --- USAGE TRACKER (In-Memory for now) ---
class UsageStats:
    def __init__(self):
        self.llm_requests = 0
        self.image_requests = 0
        self.uploads = 0

    def to_dict(self):
        return {
            "llm_requests": self.llm_requests,
            "image_requests": self.image_requests,
            "uploads": self.uploads
        }

stats = UsageStats()

# from app.llm.image_generator import build_page_prompt, generate_page_image_bytes

#from app.llm.gemini_image_generator import generate_image_for_page
from app.llm.image_generator import generate_image_for_page, post_process_for_print
from app.db import (
    init_db, upsert_book, update_book_status, list_books, delete_book,
    upsert_page_scene, mark_image_generated, get_pages_needing_regen, hash_scene,
    upsert_character, get_characters_for_book, get_character,
    mark_poses_generated, delete_character, delete_characters_for_book,
    update_character,
    mark_page_validated, get_consistency_report, set_canonical_image,
    get_canonical_image, get_unvalidated_pages, get_failing_pages,
)
from app.llm.character_analyzer import analyze_book_for_characters
from app.llm.character_sheet_generator import save_character_poses, generate_identity_pack, get_identity_pack_status
init_db()

from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi import File, UploadFile

from pydantic import BaseModel

class ScenesUpdateRequest(BaseModel):
    book_title: str
    pages: list

class PageGenerateRequest(BaseModel):
    custom_prompt: str = None

class CharacterItem(BaseModel):
    name: str
    description: str = ""
    keywords: str = ""
    char_type: str = "character"
    tags: str = ""
    active: int = 1
    profile: str = "{}"   # JSON string — structured visual identity fields


class CharacterUpdateItem(BaseModel):
    name: Optional[str] = None
    description: Optional[str] = None
    keywords: Optional[str] = None
    char_type: Optional[str] = None
    tags: Optional[str] = None
    active: Optional[int] = None
    profile: Optional[str] = None  # JSON string


class SetCanonicalRequest(BaseModel):
    page_number: int



app = FastAPI(title="Storybook AI – Milestone 1")
_raw_origins = os.getenv("ALLOWED_ORIGINS", "http://localhost:5173,http://localhost:5174,http://localhost:5175,http://localhost:3000,http://127.0.0.1:5173,http://127.0.0.1:5174,http://127.0.0.1:3000")
_allowed_origins = [o.strip() for o in _raw_origins.split(",") if o.strip()]
app.add_middleware(
    CORSMiddleware,
    allow_origins=_allowed_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.mount(
    "/media",
    StaticFiles(directory="data"),
    name="media"
)

BASE_DIR = "data/books"

SYSTEM_PROMPT_PATH = "app/prompts/illustration_system.txt"
USER_PROMPT_PATH = "app/prompts/illustration_user.txt"

REF_BAILEY = "data/brand/reference/Bailey.png"
REF_BEAU = "data/brand/reference/Beau.png"


# @app.post("/v1/upload-docx")
# async def upload_docx(file: UploadFile = File(...)):
#     # 1) Save uploaded file temporarily first (needed for parsing)
#     os.makedirs("data/tmp", exist_ok=True)
#     tmp_path = f"data/tmp/{file.filename}"

#     with open(tmp_path, "wb") as f:
#         shutil.copyfileobj(file.file, f)

#     # 2) Extract book title + pages from DOCX
#     extracted = parse_docx(tmp_path)
#     book_title = extracted["book_title"]
#     book_slug = slugify(book_title)

#     # Optional: make each upload unique (same title uploaded twice)
#     # comment this out if you want to overwrite same-title book folder
#     timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
#     book_folder = os.path.join(BASE_DIR, f"{book_slug}_{timestamp}")

#     input_dir = os.path.join(book_folder, "input")
#     output_dir = os.path.join(book_folder, "output")
#     os.makedirs(input_dir, exist_ok=True)
#     os.makedirs(output_dir, exist_ok=True)

#     # 3) Store input file permanently (input/original.docx)
#     saved_docx_path = os.path.join(input_dir, f'{book_title}.docx')
#     shutil.move(tmp_path, saved_docx_path)

#     # 4) Store extracted pages JSON (output/extracted_pages.json)
#     extracted_json_path = os.path.join(output_dir, "extracted_pages.json")
#     with open(extracted_json_path, "w", encoding="utf-8") as f:
#         json.dump(extracted, f, indent=2, ensure_ascii=False)

#     # 5) Run LLM to generate scenes page-by-page
#     scenes = []
#     prev_summary = ""

#     for page in extracted["pages"]:
#         scene = generate_scene(
#             book_title=book_title,
#             page=page,
#             prev_summary=prev_summary
#         )

#         # continuity strategy: use continuity_notes as "memory"
#         prev_summary = scene.get("continuity_notes", "")
#         scenes.append(scene)

#     # 6) Store final book-wise scenes JSON (output/scenes.json)
#     final_output = {
#         "book_title": book_title,
#         "pages": scenes
#     }

#     scenes_json_path = os.path.join(output_dir, "scenes.json")
#     with open(scenes_json_path, "w", encoding="utf-8") as f:
#         json.dump(final_output, f, indent=2, ensure_ascii=False)

#     # 7) Return response + paths (useful for Milestone 2 & 3)
#     return {
#         "book_title": book_title,
#         "book_folder": book_folder,
#         "input_file": saved_docx_path,
#         "book_file_id":book_folder.replace("\\", "/").split("books/")[-1],
#         "extracted_pages_json": extracted_json_path,
#         "scenes_json": scenes_json_path,
#         "pages_count": len(scenes),
#         "page":scenes
#     }


@app.post("/v1/upload-docx")
async def upload_docx(file: UploadFile = File(...)):
    # ---- 1) Save uploaded file temporarily ----
    logger.info(f"Received upload request for file: {file.filename}")
    stats.uploads += 1
    
    tmp_dir = Path("data/tmp")
    tmp_dir.mkdir(parents=True, exist_ok=True)

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    tmp_path = tmp_dir / f"upload_{timestamp}.docx"

    try:
        with tmp_path.open("wb") as f:
            shutil.copyfileobj(file.file, f)
        logger.info(f"Saved temporary file to {tmp_path}")
    except Exception as e:
        logger.error(f"Failed to save uploaded file: {str(e)}")
        raise HTTPException(status_code=500, detail="Failed to save file")

    # ---- 2) Extract book title + pages from DOCX ----
    try:
        logger.info(f"Parsing DOCX: {tmp_path}")
        extracted = parse_docx(str(tmp_path))
        if not extracted or not extracted.get("pages"):
            logger.warning("DOCX parsing returned no pages.")
            raise ValueError("No pages extracted from document. Please check the file structure.")
        logger.info(f"Extracted {len(extracted['pages'])} pages from '{extracted['book_title']}'")
    except Exception as e:
        logger.error(f"Error parsing DOCX: {str(e)}")
        if tmp_path.exists():
            tmp_path.unlink()
        raise HTTPException(status_code=400, detail=str(e))
        
    book_title = extracted["book_title"]
    book_slug = slugify(book_title)[:60] or "untitled"
    book_id = f"{book_slug}_{timestamp}"
    book_folder = Path(BASE_DIR) / book_id

    input_dir = book_folder / "input"
    output_dir = book_folder / "output"
    input_dir.mkdir(parents=True, exist_ok=True)
    output_dir.mkdir(parents=True, exist_ok=True)

    # ---- 3) Store input file permanently ----
    saved_docx_path = input_dir / "original.docx"
    shutil.move(str(tmp_path), str(saved_docx_path))
    logger.info(f"Moved original to permanent storage: {saved_docx_path}")

    # ---- 4) Store extracted pages JSON ----
    extracted_json_path = output_dir / "extracted_pages.json"
    with extracted_json_path.open("w", encoding="utf-8") as f:
        json.dump(extracted, f, indent=2, ensure_ascii=False)

    # ---- 5) Initialize empty scenes.json ----
    scenes_skeleton = {
        "book_title": book_title,
        "pages": [] 
    }
    scenes_json_path = output_dir / "scenes.json"
    with scenes_json_path.open("w", encoding="utf-8") as f:
        json.dump(scenes_skeleton, f, indent=2, ensure_ascii=False)
    
    logger.info(f"Book initialization complete for {book_id}")
    upsert_book(book_id, book_title, len(extracted["pages"]))

    return {
        "book_title": book_title,
        "book_id": book_id,
        "book_folder": str(book_folder),
        "pages_count": len(extracted["pages"]),
        "extracted_pages": extracted["pages"]
    }

@app.get("/v1/books")
def get_all_books():
    return list_books()


# ── Per-book reference images ─────────────────────────────────────────────────

@app.post("/v1/books/{book_id}/references")
async def upload_book_references(book_id: str, files: list[UploadFile] = File(...)):
    refs_dir = Path("data/books") / book_id / "references"
    refs_dir.mkdir(parents=True, exist_ok=True)
    uploaded = []
    for f in files:
        safe_name = Path(f.filename).name.replace(" ", "_")
        dest = refs_dir / safe_name
        with dest.open("wb") as out:
            shutil.copyfileobj(f.file, out)
        uploaded.append(safe_name)
    return {"uploaded": uploaded, "count": len(uploaded)}


@app.get("/v1/books/{book_id}/references")
def list_book_references(book_id: str):
    refs_dir = Path("data/books") / book_id / "references"
    if not refs_dir.exists():
        return {"references": []}
    exts = {".png", ".jpg", ".jpeg", ".webp"}
    refs = []
    for f in sorted(refs_dir.iterdir()):
        if f.suffix.lower() in exts:
            refs.append({
                "filename": f.name,
                "url": f"/media/books/{book_id}/references/{f.name}"
            })
    return {"references": refs}


@app.delete("/v1/books/{book_id}/references/{filename}")
def delete_book_reference(book_id: str, filename: str):
    refs_dir = Path("data/books") / book_id / "references"
    target = (refs_dir / filename).resolve()
    # Path traversal guard
    if not str(target).startswith(str(refs_dir.resolve())):
        raise HTTPException(status_code=400, detail="Invalid filename")
    if not target.exists():
        raise HTTPException(status_code=404, detail="File not found")
    target.unlink()
    return {"status": "deleted", "filename": filename}


@app.delete("/v1/books/{book_id}")
def delete_book_endpoint(book_id: str):
    import shutil
    book_dir = Path(BASE_DIR) / book_id
    if book_dir.exists():
        shutil.rmtree(book_dir)
    delete_book(book_id)
    return {"status": "deleted", "book_id": book_id}


@app.get("/v1/books/{book_id}/regen-status")
def get_regen_status(book_id: str):
    scenes_path = Path("data/books") / book_id / "output" / "scenes.json"
    if not scenes_path.exists():
        raise HTTPException(status_code=404, detail="Book not found")
    with scenes_path.open(encoding="utf-8") as f:
        data = json.load(f)
    pages = data.get("pages", [])
    needs_regen = get_pages_needing_regen(book_id, pages)
    return {"book_id": book_id, "pages_needing_regen": needs_regen, "total": len(needs_regen)}


@app.get("/v1/system/usage")
def get_system_usage():
    return stats.to_dict()

@app.get("/v1/books/{book_id}")
def get_book_status(book_id: str):
    book_dir = Path(BASE_DIR) / book_id
    output_dir = book_dir / "output"
    
    extracted_path = output_dir / "extracted_pages.json"
    scenes_path = output_dir / "scenes.json"
    
    if not extracted_path.exists():
        raise HTTPException(status_code=404, detail="Book not found")
        
    with extracted_path.open("r", encoding="utf-8") as f:
        extracted_data = json.load(f)
        
    scenes_data = {"pages": []}
    if scenes_path.exists():
        with scenes_path.open("r", encoding="utf-8") as f:
            scenes_data = json.load(f)
            
    return {
        "book_title": extracted_data["book_title"],
        "book_id": book_id,
        "extracted_pages": extracted_data["pages"],
        "generated_scenes": scenes_data.get("pages", [])
    }

@app.post("/v1/books/{book_id}/pages/{page_number}/generate")
async def generate_page_scene(book_id: str, page_number: int, request: PageGenerateRequest = None):
    book_dir = Path(BASE_DIR) / book_id
    output_dir = book_dir / "output"
    
    extracted_path = output_dir / "extracted_pages.json"
    scenes_path = output_dir / "scenes.json"
    
    if not extracted_path.exists():
        raise HTTPException(status_code=404, detail="Book not found")
        
    with extracted_path.open("r", encoding="utf-8") as f:
        extracted_data = json.load(f)
        
    # Find the specific page text
    page_data = next((p for p in extracted_data["pages"] if p["page_number"] == page_number), None)
    if not page_data:
        raise HTTPException(status_code=404, detail=f"Page {page_number} not found in document")
        
    # Get continuity notes from previous page if it exists in scenes.json
    prev_summary = ""
    scenes_list = []
    if scenes_path.exists():
        with scenes_path.open("r", encoding="utf-8") as f:
            scenes_full_data = json.load(f)
            scenes_list = scenes_full_data.get("pages", [])
            
        if page_number > 1:
            prev_page = next((p for p in scenes_list if p["page_number"] == page_number - 1), None)
            if prev_page:
                prev_summary = prev_page.get("continuity_notes", "")

    # Generate the scene
    try:
        logger.info(f"Generating scene for book {book_id}, page {page_number}")
        stats.llm_requests += 1
        new_scene = generate_scene(
            book_title=extracted_data["book_title"],
            page=page_data,
            prev_summary=prev_summary
        )
        logger.info(f"Successfully generated scene for page {page_number}")
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"LLM Generation failed: {str(e)}")

    # Update scenes.json (Page Isolation / Regeneration)
    existing_page_idx = next((i for i, p in enumerate(scenes_list) if p["page_number"] == page_number), -1)
    
    if existing_page_idx != -1:
        scenes_list[existing_page_idx] = new_scene
    else:
        scenes_list.append(new_scene)
        # Sort by page number to keep it tidy
        scenes_list.sort(key=lambda x: x["page_number"])
        
    final_output = {
        "book_title": extracted_data["book_title"],
        "pages": scenes_list
    }
    
    with scenes_path.open("w", encoding="utf-8") as f:
        json.dump(final_output, f, indent=2, ensure_ascii=False)

    upsert_page_scene(book_id, page_number, hash_scene(new_scene))
    update_book_status(book_id, "scenes_ready")

    return new_scene



def _load_scenes_json(scenes_path: Path) -> dict:
    if not scenes_path.exists():
        raise HTTPException(status_code=404, detail=f"scenes.json not found at {scenes_path}")
    try:
        with open(scenes_path, "r", encoding="utf-8") as f:
            return json.load(f)
    except json.JSONDecodeError as e:
        logger.error(f"Corrupt scenes.json at {scenes_path}: {e}")
        raise HTTPException(status_code=500, detail=f"scenes.json is corrupt or unreadable: {e}")

# Regular expression to match page image filenames like "page_001.png"
PAGE_FILE_RE = re.compile(r"^page_(\d+)\.(png|jpg|jpeg|webp)$", re.IGNORECASE)

def _list_generated_page_numbers(images_dir: Path) -> List[int]:
    if not images_dir.exists():
        return []
    nums: List[int] = []
    for fn in os.listdir(images_dir):
        m = PAGE_FILE_RE.match(fn)
        if m:
            nums.append(int(m.group(1)))
    return sorted(set(nums))

def _expected_page_numbers_from_scenes(pages: list) -> List[int]:
    exp: Set[int] = set()
    for p in pages:
        pn = p.get("page_number")
        if pn is None:
            continue
        exp.add(int(pn))
    return sorted(exp)





REF_BAILEY = "data/brand/reference/bailey.png"
REF_BEAU = "data/brand/reference/beau.png"


@app.post("/v1/books/{book_id}/generate-images-gemini")
def generate_images_for_book_gemini(
    book_id: str,
    background_tasks: BackgroundTasks,
    overwrite: bool = False,
    start_page: int = 1,
    end_page: int = 10_000,
    model: str = "gemini",
):
    background_tasks.add_task(
        generate_images_task,
        book_id=book_id,
        overwrite=overwrite,
        start_page=start_page,
        end_page=end_page,
        model=model,
    )
    return {
        "status": "started",
        "message": "Image generation started in background.",
        "model": model,
    }

def _maybe_promote_canonical(
    book_id: str, page_no: int, image_path: str,
    book_characters: list, page: dict, score: int,
):
    """Promote this page's image as a canonical frame if it beats the current best."""
    scene_char_names = {c.get("name", "").lower() for c in page.get("characters", [])}
    for char in book_characters:
        if char.get("name", "").lower() not in scene_char_names:
            continue
        char_id = char.get("id", "")
        if not char_id:
            continue
        current = get_canonical_image(char_id)
        current_score = current.get("canonical_score", 0) if current else 0
        if score > current_score:
            set_canonical_image(char_id, image_path, page_no, score)
            logger.info(
                f"[canonical] {char.get('name')} promoted: page {page_no} score {score} "
                f"(was {current_score})"
            )


def generate_images_task(
    book_id: str,
    overwrite: bool = False,
    start_page: int = 1,
    end_page: int = 10_000,
    model: str = "gemini",
):
    try:
        book_dir = Path("data/books") / book_id
        scenes_path = book_dir / "output" / "scenes.json"

        if not scenes_path.exists():
            logger.error(f"scenes.json not found: {scenes_path}")
            return

        with open(scenes_path, "r", encoding="utf-8") as f:
            data = json.load(f)

        book_title = data["book_title"]
        pages = data["pages"]
        total_pages = len(pages)

        images_dir = book_dir / "images" / slugify(book_title)
        images_dir.mkdir(parents=True, exist_ok=True)

        logger.info(f"Starting background image generation for {book_id}, total {total_pages} pages.")

        # Smart regen: only regenerate pages whose scene changed since last generation
        pages_in_range = [p for p in pages if start_page <= int(p["page_number"]) <= end_page]
        if overwrite:
            # Delete existing images first so progress tracking starts from 0
            for existing in images_dir.glob("page_*.png"):
                existing.unlink()
            pages_to_regen = {int(p["page_number"]) for p in pages_in_range}
        else:
            pages_to_regen = set(get_pages_needing_regen(book_id, pages_in_range))

        logger.info(f"Pages needing regeneration: {sorted(pages_to_regen)} (of {len(pages_in_range)} in range)")

        generated_paths = []  # track successfully generated images for feedback references

        # Load all active book characters for injection (pose image used if available, identity text always)
        book_characters = [c for c in get_characters_for_book(book_id) if c.get("active", 1) != 0]
        if book_characters:
            logger.info(f"Loaded {len(book_characters)} character(s) for scene injection ({sum(1 for c in book_characters if c.get('poses_generated'))} with pose images)")

        for page in pages:
            page_no = int(page["page_number"])
            if page_no < start_page or page_no > end_page:
                continue

            out_path = images_dir / f"page_{page_no:03d}.png"

            if page_no not in pages_to_regen:
                if out_path.exists():
                    generated_paths.append(out_path)
                logger.info(f"Skipping page {page_no} — scene unchanged since last generation")
                continue

            try:
                stats.image_requests += 1
                logger.info(f"[page {page_no}] Calling {model.upper()} API (request #{stats.image_requests})...")
                img, validation_info = generate_image_for_page(
                    page=page,
                    prev_page_paths=generated_paths if generated_paths else None,
                    book_characters=book_characters if book_characters else None,
                    book_id=book_id,
                    model=model,
                    validate=True,
                )
                logger.info(f"[page {page_no}] {model.upper()} returned image: type={type(img).__name__}, size={img.size}")
                img = post_process_for_print(img)
                logger.info(f"[page {page_no}] Post-processed to print canvas: size={img.size}")
                img.save(out_path, dpi=(600, 600))
                file_kb = out_path.stat().st_size // 1024
                logger.info(f"[page {page_no}] SAVED → {out_path} ({file_kb} KB)")
                generated_paths.append(out_path)
                mark_image_generated(book_id, page_no, str(out_path), hash_scene(page))

                # Store consistency score
                score = validation_info.get("score")
                issues = validation_info.get("issues", [])
                attempt = validation_info.get("attempt", 0)
                if score is not None:
                    mark_page_validated(book_id, page_no, score, issues, attempt)
                    logger.info(f"[page {page_no}] consistency score={score} passed={validation_info.get('passed')}")
                    # Auto-promote to canonical if score >= 80
                    if score >= 80 and book_characters:
                        _maybe_promote_canonical(book_id, page_no, str(out_path), book_characters, page, score)

            except Exception as e:
                import traceback
                logger.error(f"[page {page_no}] FAILED: {type(e).__name__}: {e}")
                logger.error(traceback.format_exc())
    except Exception as e:
        logger.error(f"Background image generation failed: {str(e)}")


@app.get("/v1/books/{book_id}/images/status")
def get_images_status(book_id: str):
    book_dir = Path("data/books") / book_id
    scenes_path = book_dir / "output" / "scenes.json"

    if not scenes_path.exists():
        raise HTTPException(status_code=404, detail=f"scenes.json not found: {scenes_path}")

    data = _load_scenes_json(scenes_path)
    book_title = data["book_title"]
    pages = data.get("pages", [])

    expected_pages = _expected_page_numbers_from_scenes(pages)
    total_pages = len(expected_pages)

    images_dir = book_dir / "images" / slugify(book_title)
    generated_pages = _list_generated_page_numbers(images_dir)

    expected_set = set(expected_pages)
    generated_set = set(generated_pages)

    missing_pages = sorted(expected_set - generated_set)
    generated_count = len(generated_set)
    skipped_count = max(0, total_pages - generated_count)

    page_timestamps = {}
    for pn in generated_pages:
        img_file = images_dir / f"page_{pn:03d}.png"
        if img_file.exists():
            page_timestamps[str(pn)] = int(img_file.stat().st_mtime)

    return {
        "book_id": book_id,
        "book_title": book_title,
        "scenes_json": str(scenes_path),
        "images_folder": str(images_dir),
        "total_pages": total_pages,
        "generated_count": generated_count,
        "skipped_count": skipped_count,
        "missing_pages": missing_pages,
        "generated_pages": generated_pages,
        "page_timestamps": page_timestamps,
    }


@app.get("/v1/books/{book_id}/images/skipped")
def get_skipped_images(book_id: str):
    book_dir = Path("data/books") / book_id
    scenes_path = book_dir / "output" / "scenes.json"

    if not scenes_path.exists():
        raise HTTPException(status_code=404, detail=f"scenes.json not found: {scenes_path}")

    data = _load_scenes_json(scenes_path)
    book_title = data["book_title"]
    pages = data.get("pages", [])

    expected_pages = _expected_page_numbers_from_scenes(pages)
    images_dir = book_dir / "images" / slugify(book_title)

    generated_pages = _list_generated_page_numbers(images_dir)

    missing_pages = sorted(set(expected_pages) - set(generated_pages))

    missing_files = [
        {
            "page_number": pn,
            "expected_file": str(images_dir / f"page_{pn:03d}.png")
        }
        for pn in missing_pages
    ]

    return {
        "book_id": book_id,
        "book_title": book_title,
        "images_folder": str(images_dir),
        "skipped_count": len(missing_pages),
        "missing_files": missing_files
    }


@app.patch("/v1/books/{book_id}/pages/{page_number}/scene")
def update_page_scene(book_id: str, page_number: int, payload: dict):
    scenes_path = Path("data/books") / book_id / "output" / "scenes.json"
    if not scenes_path.exists():
        raise HTTPException(status_code=404, detail="scenes.json not found")

    with scenes_path.open(encoding="utf-8") as f:
        data = json.load(f)

    matched = False
    for page in data["pages"]:
        if page["page_number"] == page_number:
            page.update(payload)
            matched = True
            break

    if not matched:
        raise HTTPException(status_code=404, detail=f"Page {page_number} not found")

    with scenes_path.open("w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)

    updated_page = next(p for p in data["pages"] if p["page_number"] == page_number)
    upsert_page_scene(book_id, page_number, hash_scene(updated_page))

    return {"status": "success", "page_number": page_number}


@app.get("/v1/brand/characters")
def get_characters():
    chars_path = Path("data/brand/characters.json")
    if not chars_path.exists():
        raise HTTPException(status_code=404, detail="characters.json not found")
    with chars_path.open(encoding="utf-8") as f:
        return json.load(f)


_BRAND_PROTECTED = {"relationship", "style_lock", "no_text_policy"}

@app.get("/v1/brand/references")
def list_brand_refs():
    """List all brand characters with their reference image status."""
    chars_path = Path("data/brand/characters.json")
    ref_dir = Path("data/brand/reference")
    chars = json.loads(chars_path.read_text(encoding="utf-8")) if chars_path.exists() else {}
    result = []
    for key, val in chars.items():
        if key in _BRAND_PROTECTED or not isinstance(val, dict):
            continue
        ref_path = ref_dir / f"{key.lower()}.png"
        result.append({
            "name": key,
            "char_type": val.get("char_type", "character"),
            "description": val.get("description", ""),
            "has_ref": ref_path.exists(),
            "ref_url": f"/media/brand/reference/{key.lower()}.png" if ref_path.exists() else None,
        })
    return result


_brand_ref_generating: set = set()

@app.post("/v1/brand/references/{name}/generate")
def generate_brand_ref(name: str, background_tasks: BackgroundTasks):
    """Generate a reference sheet for a brand character and save to data/brand/reference/."""
    chars_path = Path("data/brand/characters.json")
    if not chars_path.exists():
        raise HTTPException(status_code=404, detail="characters.json not found")
    chars = json.loads(chars_path.read_text(encoding="utf-8"))
    if name not in chars or not isinstance(chars[name], dict):
        raise HTTPException(status_code=404, detail=f"Character '{name}' not found")
    if name in _brand_ref_generating:
        return {"status": "already_running", "name": name}
    char_data = chars[name]

    def _task():
        _brand_ref_generating.add(name)
        try:
            from app.llm.character_sheet_generator import save_brand_character_ref
            save_brand_character_ref(name, char_data)
        finally:
            _brand_ref_generating.discard(name)

    background_tasks.add_task(_task)
    return {"status": "started", "name": name}


@app.get("/v1/brand/references/{name}/status")
def brand_ref_status(name: str):
    ref_path = Path("data/brand/reference") / f"{name.lower()}.png"
    return {
        "name": name,
        "has_ref": ref_path.exists(),
        "generating": name in _brand_ref_generating,
        "ref_url": f"/media/brand/reference/{name.lower()}.png" if ref_path.exists() else None,
    }


@app.patch("/v1/brand/characters")
def update_characters(payload: dict):
    chars_path = Path("data/brand/characters.json")
    if not chars_path.exists():
        raise HTTPException(status_code=404, detail="characters.json not found")
    with chars_path.open(encoding="utf-8") as f:
        data = json.load(f)
    data.update(payload)
    with chars_path.open("w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
    return {"status": "success"}


@app.get("/v1/books/{book_id}/export-pdf")
def export_pdf(book_id: str):
    from fastapi.responses import FileResponse

    book_dir = Path("data/books") / book_id
    scenes_path = book_dir / "output" / "scenes.json"
    if not scenes_path.exists():
        raise HTTPException(status_code=404, detail="scenes.json not found")

    data = _load_scenes_json(scenes_path)
    book_title = data["book_title"]

    # Find the actual images subfolder by scanning — avoids slugify unicode issues
    images_base = book_dir / "images"
    subfolders = [d for d in images_base.iterdir() if d.is_dir()] if images_base.exists() else []
    images_dir = subfolders[0] if subfolders else (images_base / slugify(book_title))

    page_files = sorted(images_dir.glob("page_*.png"), key=lambda p: p.name)
    if not page_files:
        raise HTTPException(status_code=404, detail="No generated images found for this book")

    pdf_path = book_dir / "output" / "storybook.pdf"
    safe_title = slugify(book_title)

    # Serve cached PDF if it's newer than all PNGs
    if pdf_path.exists():
        pdf_mtime = pdf_path.stat().st_mtime
        newest_png_mtime = max(pf.stat().st_mtime for pf in page_files)
        if pdf_mtime >= newest_png_mtime:
            logger.info(f"Serving cached PDF for {book_id}")
            return FileResponse(str(pdf_path), media_type="application/pdf", filename=f"{safe_title}.pdf")

    logger.info(f"Building PDF for {book_id} ({len(page_files)} pages)")
    images = [Image.open(pf).convert("RGB") for pf in page_files]
    images[0].save(str(pdf_path), save_all=True, append_images=images[1:], resolution=300)
    logger.info(f"PDF cached at {pdf_path}")

    return FileResponse(str(pdf_path), media_type="application/pdf", filename=f"{safe_title}.pdf")


@app.get("/v1/books/{book_id}/export-pdf-print")
def export_pdf_print(book_id: str):
    from fastapi.responses import FileResponse
    BLEED_PX = 35   # 3 mm at 300 DPI
    SAFE_PX  = 59   # 5 mm at 300 DPI — inset from trim edge (informational)

    book_dir = Path("data/books") / book_id
    scenes_path = book_dir / "output" / "scenes.json"
    if not scenes_path.exists():
        raise HTTPException(status_code=404, detail="scenes.json not found")

    data = _load_scenes_json(scenes_path)
    book_title = data["book_title"]

    # Find the actual images subfolder by scanning — avoids slugify unicode issues
    images_base = book_dir / "images"
    subfolders = [d for d in images_base.iterdir() if d.is_dir()] if images_base.exists() else []
    images_dir = subfolders[0] if subfolders else (images_base / slugify(book_title))

    page_files = sorted(images_dir.glob("page_*.png"), key=lambda p: p.name)
    if not page_files:
        raise HTTPException(status_code=404, detail="No generated images found")

    pdf_path = book_dir / "output" / "storybook_print.pdf"
    safe_title = slugify(book_title)

    if pdf_path.exists():
        pdf_mtime = pdf_path.stat().st_mtime
        if pdf_mtime >= max(pf.stat().st_mtime for pf in page_files):
            return FileResponse(str(pdf_path), media_type="application/pdf",
                                filename=f"{safe_title}-print.pdf")

    logger.info(f"Building print PDF for {book_id} ({len(page_files)} pages, bleed={BLEED_PX}px, safe={SAFE_PX}px)")
    bleed_images = []
    for pf in page_files:
        img = Image.open(pf).convert("RGB")
        w, h = img.size
        new_w, new_h = w + BLEED_PX * 2, h + BLEED_PX * 2
        full = Image.new("RGB", (new_w, new_h))
        full.paste(img, (BLEED_PX, BLEED_PX))
        full.paste(img.crop((0, 0, w, BLEED_PX)).transpose(Image.FLIP_TOP_BOTTOM), (BLEED_PX, 0))
        full.paste(img.crop((0, h - BLEED_PX, w, h)).transpose(Image.FLIP_TOP_BOTTOM), (BLEED_PX, h + BLEED_PX))
        full.paste(img.crop((0, 0, BLEED_PX, h)).transpose(Image.FLIP_LEFT_RIGHT), (0, BLEED_PX))
        full.paste(img.crop((w - BLEED_PX, 0, w, h)).transpose(Image.FLIP_LEFT_RIGHT), (w + BLEED_PX, BLEED_PX))
        bleed_images.append(full)

    bleed_images[0].save(str(pdf_path), save_all=True, append_images=bleed_images[1:], resolution=300)
    logger.info(f"Print PDF saved: {pdf_path} — {new_w}x{new_h}px @ 300 DPI (trim {w}x{h}, bleed {BLEED_PX}px, safe {SAFE_PX}px)")
    return FileResponse(str(pdf_path), media_type="application/pdf",
                        filename=f"{safe_title}-print.pdf")


@app.post("/v1/books/{book_id}/cleanup")
def cleanup_book_images(book_id: str):
    book_dir = Path("data/books") / book_id
    pdf_path = book_dir / "output" / "storybook.pdf"

    if not pdf_path.exists():
        raise HTTPException(status_code=400, detail="No cached PDF found. Export the PDF first before cleaning up images.")

    scenes_path = book_dir / "output" / "scenes.json"
    if not scenes_path.exists():
        raise HTTPException(status_code=404, detail="Book not found")

    data = _load_scenes_json(scenes_path)
    images_dir = book_dir / "images" / slugify(data["book_title"])

    deleted = []
    if images_dir.exists():
        for png in images_dir.glob("page_*.png"):
            png.unlink()
            deleted.append(png.name)

    logger.info(f"Cleanup: deleted {len(deleted)} PNGs for {book_id}")
    return {"status": "cleaned", "deleted_count": len(deleted), "deleted_files": deleted}


@app.post("/v1/books/{book_id}/scenes")
def update_scenes_json(book_id: str, payload: ScenesUpdateRequest):
    book_dir = Path("data/books") / book_id
    scenes_path = book_dir / "output" / "scenes.json"

    if not scenes_path.exists():
        raise HTTPException(
            status_code=404,
            detail="scenes.json not found for this book"
        )

    # Optional: basic validation
    if not isinstance(payload.pages, list) or len(payload.pages) == 0:
        raise HTTPException(
            status_code=400,
            detail="Pages array is invalid or empty"
        )
    
    # Clear existing images directory and invalidate cached PDF
    images_dir = book_dir / "images"
    if images_dir.exists() and images_dir.is_dir():
        shutil.rmtree(images_dir)
    pdf_path = book_dir / "output" / "storybook.pdf"
    if pdf_path.exists():
        pdf_path.unlink()
        logger.info(f"Invalidated cached PDF for {book_id} (scenes updated)")



    # Overwrite scenes.json
    with scenes_path.open("w", encoding="utf-8") as f:
        json.dump(payload.dict(), f, indent=2, ensure_ascii=False)

    return {
        "status": "success",
        "message": "scenes.json updated successfully",
        "scenes_json": str(scenes_path)
    }


# ── Character World endpoints ─────────────────────────────────────────────────

@app.post("/v1/books/{book_id}/analyze-characters")
def analyze_characters(book_id: str):
    """Analyze the book's text and return a proposed list of characters/props."""
    book_dir = Path("data/books") / book_id
    extracted_path = book_dir / "output" / "extracted_pages.json"
    scenes_path = book_dir / "output" / "scenes.json"

    if not extracted_path.exists():
        raise HTTPException(status_code=404, detail="extracted_pages.json not found")

    with open(extracted_path, "r", encoding="utf-8") as f:
        extracted = json.load(f)

    book_title = extracted.get("book_title", "")
    pages = extracted.get("pages", [])
    all_text = "\n\n".join(
        f"Page {p.get('page_number', '')}:\n{p.get('page_text', '')}" for p in pages
    )

    scenes_data = None
    if scenes_path.exists():
        try:
            with open(scenes_path, "r", encoding="utf-8") as f:
                scenes_data = json.load(f)
        except Exception:
            scenes_data = None

    try:
        result = analyze_book_for_characters(book_title, all_text, scenes_data=scenes_data)
        return {"book_id": book_id, "proposed_characters": result}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Character analysis failed: {str(e)}")


_CHARS_JSON_PROTECTED = {"Bailey", "Beau", "relationship", "style_lock", "no_text_policy"}


def _sync_characters_json(book_id: str):
    """Write active Character World entries for book_id into data/brand/characters.json."""
    try:
        chars_path = Path("data/brand/characters.json")
        try:
            data = json.loads(chars_path.read_text(encoding="utf-8")) if chars_path.exists() else {}
        except Exception:
            data = {}
        # Re-add current active characters for this book
        # A character name may appear in multiple books — _book_ids is a list
        added = 0
        for char in get_characters_for_book(book_id):
            if char.get("active", 1) == 0:
                # Remove this book from the entry's _book_ids if deactivated/deleted
                if char["name"] in data and isinstance(data[char["name"]], dict):
                    existing_ids = data[char["name"]].get("_book_ids", [])
                    if book_id in existing_ids:
                        existing_ids.remove(book_id)
                    if not existing_ids:
                        del data[char["name"]]
                    else:
                        data[char["name"]]["_book_ids"] = existing_ids
                continue
            name = char["name"]
            if name in _CHARS_JSON_PROTECTED:
                continue
            try:
                profile = json.loads(char.get("profile") or "{}")
            except Exception:
                profile = {}
            existing = data.get(name, {}) if isinstance(data.get(name), dict) else {}
            existing_ids = existing.get("_book_ids", [])
            if book_id not in existing_ids:
                existing_ids = existing_ids + [book_id]
            entry = {
                **profile,
                "description": char.get("description", ""),
                "keywords": char.get("keywords", ""),
                "tags": char.get("tags", ""),
                "char_type": char.get("char_type", "character"),
                "_book_ids": existing_ids,
            }
            data[name] = entry
            added += 1
        chars_path.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
        logger.info(f"characters.json synced for book {book_id}: {added} entries updated")
    except Exception as e:
        logger.error(f"characters.json sync failed for book {book_id}: {e}")


@app.post("/v1/books/{book_id}/characters")
def save_character_list(book_id: str, characters: list[CharacterItem]):
    """Save approved character list for this book (replaces existing list)."""
    import uuid
    delete_characters_for_book(book_id)
    saved = []
    for char in characters:
        char_id = str(uuid.uuid4())
        upsert_character(
            book_id=book_id,
            char_id=char_id,
            name=char.name,
            description=char.description,
            keywords=char.keywords,
            char_type=char.char_type,
        )
        update_character(char_id, {"tags": char.tags, "active": char.active, "profile": char.profile})
        saved.append({"id": char_id, "name": char.name})
    _sync_characters_json(book_id)
    return {"status": "success", "saved_count": len(saved), "characters": saved}


@app.get("/v1/books/{book_id}/characters")
def list_characters(book_id: str):
    """List all characters for a book with their pose status."""
    chars = get_characters_for_book(book_id)
    return {"book_id": book_id, "characters": chars}


@app.post("/v1/books/{book_id}/characters/single")
def add_single_character(book_id: str, character: CharacterItem):
    """Add a single character to the book (does not replace existing list)."""
    import uuid as _uuid
    char_id = str(_uuid.uuid4())
    upsert_character(
        book_id=book_id,
        char_id=char_id,
        name=character.name,
        description=character.description,
        keywords=character.keywords,
        char_type=character.char_type,
    )
    update_character(char_id, {"tags": character.tags, "active": character.active, "profile": character.profile})
    _sync_characters_json(book_id)
    char = get_character(char_id)
    return {"status": "added", "character": char}


@app.patch("/v1/books/{book_id}/characters/{char_id}")
def patch_character(book_id: str, char_id: str, payload: CharacterUpdateItem):
    """Update individual fields on a character."""
    char = get_character(char_id)
    if not char:
        raise HTTPException(status_code=404, detail="Character not found")
    if char["book_id"] != book_id:
        raise HTTPException(status_code=403, detail="Character does not belong to this book")
    update_character(char_id, payload.model_dump(exclude_none=True))
    _sync_characters_json(book_id)
    return {"status": "updated", "character": get_character(char_id)}


@app.post("/v1/books/{book_id}/characters/{char_id}/generate-poses")
def generate_poses(book_id: str, char_id: str, background_tasks: BackgroundTasks):
    """Trigger kawaii/chibi pose generation for a character (background task)."""
    char = get_character(char_id)
    if not char:
        raise HTTPException(status_code=404, detail="Character not found")
    if char["book_id"] != book_id:
        raise HTTPException(status_code=403, detail="Character does not belong to this book")

    background_tasks.add_task(_generate_poses_task, book_id, char_id, char)
    return {"status": "started", "char_id": char_id, "name": char["name"]}


def _get_scenes_for_character(book_id: str, char_name: str) -> list:
    """Return all scenes from scenes.json where this character appears."""
    scenes_path = Path("data/books") / book_id / "output" / "scenes.json"
    if not scenes_path.exists():
        return []
    try:
        data = json.loads(scenes_path.read_text(encoding="utf-8"))
        char_name_norm = char_name.lower().replace("_", " ")
        matched = []
        for scene in data.get("pages", {}).values():
            names = [
                c.get("name", "").lower().replace("_", " ")
                for c in scene.get("characters", []) if isinstance(c, dict)
            ]
            if char_name_norm in names:
                matched.append(scene)
        return matched
    except Exception:
        return []


def _generate_poses_task(book_id: str, char_id: str, char: dict):
    try:
        related_scenes = _get_scenes_for_character(book_id, char["name"])
        logger.info(f"Generating poses for character '{char['name']}' ({char_id}) — {len(related_scenes)} related scene(s)")
        paths = save_character_poses(char, book_id, char_id, related_scenes=related_scenes)
        mark_poses_generated(char_id)
        logger.info(f"Poses saved: {paths}")
    except Exception as e:
        import traceback
        logger.error(f"Pose generation failed for {char_id}: {e}")
        logger.error(traceback.format_exc())


@app.get("/v1/books/{book_id}/characters/poses-status")
def get_poses_status(book_id: str):
    """Return overall pose generation progress for all characters in a book."""
    chars = get_characters_for_book(book_id)
    total = len(chars)
    completed = sum(1 for c in chars if c.get("poses_generated"))
    pending = total - completed
    return {
        "book_id": book_id,
        "total": total,
        "completed": completed,
        "pending": pending,
        "characters": chars,
    }


@app.delete("/v1/books/{book_id}/characters/{char_id}")
def remove_character(book_id: str, char_id: str):
    """Delete a character and its pose images."""
    import shutil as _shutil
    char = get_character(char_id)
    if not char:
        raise HTTPException(status_code=404, detail="Character not found")

    # Remove pose images from disk
    poses_dir = Path("data/books") / book_id / "characters" / char_id
    if poses_dir.exists():
        _shutil.rmtree(poses_dir)

    delete_character(char_id)
    _sync_characters_json(book_id)
    return {"status": "deleted", "char_id": char_id}


# ── Consistency / Identity Locking Endpoints ─────────────────────────────────

@app.post("/v1/books/{book_id}/images/{page_number}/validate")
def validate_single_page(book_id: str, page_number: int):
    """
    Validate a single generated page image against character spec.
    Runs Gemini Vision scorer synchronously (~3s). Stores result in DB.
    """
    from app.llm.character_identity_validator import validate_page_image

    book_dir = Path("data/books") / book_id
    scenes_path = book_dir / "output" / "scenes.json"
    if not scenes_path.exists():
        raise HTTPException(status_code=404, detail="scenes.json not found")

    data = _load_scenes_json(scenes_path)
    pages = {int(p["page_number"]): p for p in data.get("pages", [])}
    page = pages.get(page_number)
    if not page:
        raise HTTPException(status_code=404, detail=f"Page {page_number} not found in scenes")

    images_dir = book_dir / "images" / slugify(data["book_title"])
    img_path = images_dir / f"page_{page_number:03d}.png"
    if not img_path.exists():
        raise HTTPException(status_code=404, detail=f"Image for page {page_number} not generated yet")

    from PIL import Image as _PILImage
    img = _PILImage.open(img_path).convert("RGB")

    chars_path = Path("data/brand/characters.json")
    chars_json = json.loads(chars_path.read_text(encoding="utf-8")) if chars_path.exists() else {}

    result = validate_page_image(img, page, chars_json)
    mark_page_validated(book_id, page_number, result.overall_score, result.all_issues, 0)

    return {
        "page_number": page_number,
        "score": result.overall_score,
        "passed": result.passed,
        "issues": result.all_issues,
        "characters": [
            {
                "name": c.name, "score": c.score,
                "gender_correct": c.gender_correct,
                "hair_correct": c.hair_correct,
                "clothing_correct": c.clothing_correct,
                "signature_correct": c.signature_correct,
                "issues": c.issues,
            }
            for c in result.characters
        ],
    }


@app.get("/v1/books/{book_id}/consistency-report")
def book_consistency_report(book_id: str):
    """Full per-page consistency report with aggregate stats."""
    book_dir = Path("data/books") / book_id
    scenes_path = book_dir / "output" / "scenes.json"
    if not scenes_path.exists():
        raise HTTPException(status_code=404, detail="scenes.json not found")

    data = _load_scenes_json(scenes_path)
    book_title = data["book_title"]
    images_dir = book_dir / "images" / slugify(book_title)

    pages = get_consistency_report(book_id)

    # Enrich with image URLs
    for p in pages:
        img_path = images_dir / f"page_{p['page_number']:03d}.png"
        p["image_url"] = (
            f"/media/books/{book_id}/images/{slugify(book_title)}/page_{p['page_number']:03d}.png"
            if img_path.exists() else None
        )

    scored = [p for p in pages if p["score"] is not None]
    passing = [p for p in scored if p.get("passed")]
    failing = [p for p in scored if not p.get("passed")]
    avg = round(sum(p["score"] for p in scored) / len(scored), 1) if scored else None

    return {
        "book_id": book_id,
        "total_generated": sum(1 for p in pages if p["image_generated"]),
        "total_validated": len(scored),
        "average_score": avg,
        "passing_count": len(passing),
        "failing_count": len(failing),
        "pages": pages,
    }


@app.post("/v1/books/{book_id}/characters/{char_id}/set-canonical")
def set_character_canonical(book_id: str, char_id: str, payload: SetCanonicalRequest):
    """Manually mark a generated page's image as the canonical frame for a character."""
    char = get_character(char_id)
    if not char:
        raise HTTPException(status_code=404, detail="Character not found")

    book_dir = Path("data/books") / book_id
    scenes_path = book_dir / "output" / "scenes.json"
    data = _load_scenes_json(scenes_path)
    images_dir = book_dir / "images" / slugify(data["book_title"])
    img_path = images_dir / f"page_{payload.page_number:03d}.png"
    if not img_path.exists():
        raise HTTPException(status_code=404, detail=f"Image for page {payload.page_number} not found")

    set_canonical_image(char_id, str(img_path), payload.page_number, score=99)
    return {
        "status": "canonical_set",
        "char_id": char_id,
        "page_number": payload.page_number,
        "image_path": str(img_path),
    }


@app.post("/v1/books/{book_id}/validate-all")
def validate_all_pages(book_id: str, background_tasks: BackgroundTasks):
    """Background task: validate all generated pages that have no score yet."""
    background_tasks.add_task(_validate_all_task, book_id=book_id)
    return {"status": "started", "message": "Validating all unscored pages in background"}


def _validate_all_task(book_id: str):
    from app.llm.character_identity_validator import validate_page_image
    from PIL import Image as _PILImage

    book_dir = Path("data/books") / book_id
    scenes_path = book_dir / "output" / "scenes.json"
    if not scenes_path.exists():
        return

    data = _load_scenes_json(scenes_path)
    pages_map = {int(p["page_number"]): p for p in data.get("pages", [])}
    images_dir = book_dir / "images" / slugify(data["book_title"])

    chars_path = Path("data/brand/characters.json")
    chars_json = json.loads(chars_path.read_text(encoding="utf-8")) if chars_path.exists() else {}

    unvalidated = get_unvalidated_pages(book_id)
    logger.info(f"[validate_all] {book_id}: {len(unvalidated)} pages to validate")

    for page_no in unvalidated:
        img_path = images_dir / f"page_{page_no:03d}.png"
        if not img_path.exists():
            continue
        page = pages_map.get(page_no, {})
        try:
            img = _PILImage.open(img_path).convert("RGB")
            result = validate_page_image(img, page, chars_json)
            mark_page_validated(book_id, page_no, result.overall_score, result.all_issues, 0)
            logger.info(f"[validate_all] page {page_no}: score={result.overall_score}")
        except Exception as exc:
            logger.error(f"[validate_all] page {page_no} failed: {exc}")


@app.post("/v1/books/{book_id}/fix-failing")
def fix_failing_pages(
    book_id: str,
    background_tasks: BackgroundTasks,
    threshold: int = 75,
    model: str = "gemini",
):
    """Background task: regenerate all pages with consistency score below threshold."""
    failing = get_failing_pages(book_id, threshold)
    background_tasks.add_task(
        _fix_failing_task, book_id=book_id, page_numbers=failing, model=model
    )
    return {
        "status": "started",
        "failing_pages": failing,
        "message": f"Regenerating {len(failing)} failing page(s) in background",
    }


def _fix_failing_task(book_id: str, page_numbers: list, model: str = "gemini"):
    book_dir = Path("data/books") / book_id
    scenes_path = book_dir / "output" / "scenes.json"
    if not scenes_path.exists():
        return

    data = _load_scenes_json(scenes_path)
    pages_map = {int(p["page_number"]): p for p in data.get("pages", [])}
    images_dir = book_dir / "images" / slugify(data["book_title"])
    images_dir.mkdir(parents=True, exist_ok=True)

    book_characters = [c for c in get_characters_for_book(book_id) if c.get("active", 1) != 0]
    generated_paths = sorted(images_dir.glob("page_*.png"))

    for page_no in page_numbers:
        page = pages_map.get(page_no)
        if not page:
            continue
        out_path = images_dir / f"page_{page_no:03d}.png"
        try:
            stats.image_requests += 1
            img, validation_info = generate_image_for_page(
                page=page,
                prev_page_paths=generated_paths if generated_paths else None,
                book_characters=book_characters if book_characters else None,
                book_id=book_id,
                model=model,
                validate=True,
                max_retries=2,
            )
            img = post_process_for_print(img)
            img.save(out_path, dpi=(300, 300))
            mark_image_generated(book_id, page_no, str(out_path), hash_scene(page))
            score = validation_info.get("score")
            if score is not None:
                mark_page_validated(book_id, page_no, score, validation_info.get("issues", []), validation_info.get("attempt", 0))
                if score >= 80 and book_characters:
                    _maybe_promote_canonical(book_id, page_no, str(out_path), book_characters, page, score)
            logger.info(f"[fix_failing] page {page_no}: score={score}")
        except Exception as exc:
            logger.error(f"[fix_failing] page {page_no} failed: {exc}")


@app.post("/v1/brand/references/{name}/generate-identity-pack")
def generate_brand_identity_pack(name: str, background_tasks: BackgroundTasks):
    """Generate the 3-image identity pack (canonical, face_hair, clothing) for a brand character."""
    chars_path = Path("data/brand/characters.json")
    if not chars_path.exists():
        raise HTTPException(status_code=404, detail="characters.json not found")

    chars = json.loads(chars_path.read_text(encoding="utf-8"))
    char_data = chars.get(name)
    if not char_data or not isinstance(char_data, dict):
        raise HTTPException(status_code=404, detail=f"Brand character '{name}' not found")

    background_tasks.add_task(_identity_pack_task, name=name, char_data=char_data)
    return {"status": "started", "name": name, "message": "Generating identity pack in background"}


def _identity_pack_task(name: str, char_data: dict):
    try:
        result = generate_identity_pack(name, char_data)
        logger.info(f"[identity_pack] {name}: generated {list(result.keys())}")
    except Exception as exc:
        logger.error(f"[identity_pack] {name} failed: {exc}")


@app.get("/v1/brand/references/{name}/identity-pack-status")
def brand_identity_pack_status(name: str):
    """Check which identity pack images exist for a brand character."""
    return {"name": name, "status": get_identity_pack_status(name)}
