# Baily and Co — Storybook AI

An AI-powered children's storybook generator. Upload a manuscript (DOCX), generate scene descriptions with GPT, illustrate each page with Gemini, and export a print-ready PDF.

---

## Architecture

```
Upload DOCX
    │
    ▼
document_parser.py       ← extracts page text from DOCX page markers
    │
    ▼
scenes.json (canonical)  ← stored at data/books/{book_id}/output/scenes.json
    │
    ▼
scene_generator.py       ← OpenAI GPT-4.1-mini, produces scene metadata per page
    │
    ▼
image_generator.py       ← Google Gemini, renders one PNG per page (300 DPI, 2625x3375px)
    │
    ▼
export-pdf endpoint      ← Pillow merges PNGs into storybook.pdf (cached on disk)
```

**Data directory layout:**

```
data/
├── books.db                              ← SQLite (books + pages tables)
├── brand/
│   ├── characters.json                   ← Character prompts and appearance specs
│   └── reference/bailey.png, beau.png   ← Reference images passed to Gemini
└── books/{book_id}/
    ├── input/original.docx
    ├── output/
    │   ├── extracted_pages.json          ← Raw text extraction
    │   ├── scenes.json                   ← Canonical source of truth
    │   └── storybook.pdf                 ← Cached PDF export
    └── images/{slugified_title}/
        ├── page_001.png                  ← 2625x3375px at 300 DPI with 0.125in bleed
        └── page_030.png
```

---

## Providers

| Provider | Package | Purpose |
|---|---|---|
| OpenAI | `openai` | Scene generation — GPT-4.1-mini reads page text, outputs structured scene JSON |
| Google Gemini | `google-genai` | Image generation — renders one illustration per page using brand reference images |

---

## Setup

### Backend (Python / FastAPI)

```bash
cd storybook-ai
python -m venv venv
source venv/bin/activate        # Windows: venv\Scripts\activate
pip install -r ../requirements.txt

cp .env.example .env
# Edit .env — fill in OPENAI_API_KEY, GEMINI_API_KEY, and ALLOWED_ORIGINS

uvicorn app.main:app --host 0.0.0.0 --port 8001 --reload
```

### Frontend (React / Vite)

```bash
cd storybook-ui
npm install
# Edit src/api/backend.js — set API_BASE to your server address
npm run dev
```

---

## Environment Variables

Copy `storybook-ai/.env.example` to `storybook-ai/.env` and fill in:

| Variable | Required | Description |
|---|---|---|
| `OPENAI_API_KEY` | Yes | OpenAI API key for scene generation |
| `OPENAI_MODEL` | No | Default: `gpt-4.1-mini` |
| `GEMINI_API_KEY` | Yes | Google Gemini API key for image generation |
| `GEMINI_IMAGE_MODEL` | No | Default: `gemini-3-pro-image-preview` |
| `ALLOWED_ORIGINS` | No | Comma-separated CORS origins, e.g. `http://myserver.com:3000` |

---

## Running Tests

```bash
cd storybook-ai
pytest tests/ -v
```

All 22 tests are unit-level — no real API calls are made. LLM clients are mocked.

| File | Coverage |
|---|---|
| `test_db.py` | DB upsert, delete, scene hashing, smart regen logic |
| `test_document_parser.py` | DOCX parsing with page markers and fallback |
| `test_api.py` | FastAPI endpoints via TestClient |

---

## Deployment

Deployment uses SSH and a tarball via `deploy.py` (kept locally — not committed to git).

The script excludes `venv/`, `node_modules/`, `data/`, and `__pycache__/` from the upload.

```bash
python deploy.py
```

Set `ALLOWED_ORIGINS` in the server `.env` to match your frontend URL:

```
ALLOWED_ORIGINS=http://187.77.129.112:3000
```

---

## Key API Endpoints

| Method | Path | Description |
|---|---|---|
| `POST` | `/v1/upload-docx` | Upload manuscript DOCX, initialize book |
| `GET` | `/v1/books` | List all books |
| `GET` | `/v1/books/{id}` | Get book status and scenes |
| `DELETE` | `/v1/books/{id}` | Delete book (files + DB) |
| `POST` | `/v1/books/{id}/pages/{n}/generate` | Generate scene for one page |
| `POST` | `/v1/books/{id}/generate-images-gemini` | Start background image generation |
| `GET` | `/v1/books/{id}/images/status` | Poll image generation progress |
| `GET` | `/v1/books/{id}/export-pdf` | Download print-ready PDF (cached) |
| `POST` | `/v1/books/{id}/cleanup` | Delete PNGs after PDF is confirmed saved |
| `PATCH` | `/v1/books/{id}/pages/{n}/scene` | Edit a single scene field |
| `GET` | `/v1/brand/characters` | Get character definitions |
| `PATCH` | `/v1/brand/characters` | Update character definitions |

---

## Print Specifications

| Spec | Value |
|---|---|
| Resolution | 300 DPI |
| Canvas size | 2625 x 3375 px (8.75 x 11.25 inches) |
| Bleed | 0.125 inches each side |
| Safe margin | 0.5 inches each side |
| Text-safe zone | Top 25% reserved (no characters placed there) |
| Background | Warm cream |
