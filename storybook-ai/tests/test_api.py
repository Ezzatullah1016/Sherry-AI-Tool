import os
import json
import pytest
from pathlib import Path
from unittest.mock import patch

# Set env vars and patch Gemini before importing the app
os.environ.setdefault("GEMINI_API_KEY", "test-key")
os.environ.setdefault("OPENAI_API_KEY", "test-key")

with patch("google.genai.Client"):
    from fastapi.testclient import TestClient
    from app.main import app

client = TestClient(app)


@pytest.fixture(autouse=True)
def isolated_env(tmp_path, monkeypatch):
    """Redirect file I/O and DB to tmp_path for each test."""
    import app.main as main_module
    import app.db as db_module

    books_dir = tmp_path / "data" / "books"
    books_dir.mkdir(parents=True)
    brand_dir = tmp_path / "data" / "brand"
    brand_dir.mkdir(parents=True)
    (brand_dir / "characters.json").write_text(json.dumps({"Bailey": {}, "Beau": {}}))

    db_file = tmp_path / "data" / "books.db"
    monkeypatch.setattr(main_module, "BASE_DIR", str(books_dir))
    monkeypatch.setattr(db_module, "DB_PATH", db_file)
    db_module.init_db()
    monkeypatch.chdir(tmp_path)


def _seed_book(tmp_path, book_id="test-book-001"):
    book_dir = Path(tmp_path) / "data" / "books" / book_id
    output_dir = book_dir / "output"
    output_dir.mkdir(parents=True)
    extracted = {"book_title": "Test Book", "pages": [{"page_number": 1, "page_text": "Bailey went to the park."}]}
    (output_dir / "extracted_pages.json").write_text(json.dumps(extracted))
    (output_dir / "scenes.json").write_text(json.dumps({"book_title": "Test Book", "pages": []}))
    import app.db as db_module
    db_module.upsert_book(book_id, "Test Book", 1)
    return book_dir


def test_list_books_empty():
    response = client.get("/v1/books")
    assert response.status_code == 200
    assert response.json() == []


def test_get_book_not_found():
    response = client.get("/v1/books/nonexistent")
    assert response.status_code == 404


def test_get_book_success(tmp_path):
    _seed_book(tmp_path)
    response = client.get("/v1/books/test-book-001")
    assert response.status_code == 200
    data = response.json()
    assert data["book_title"] == "Test Book"
    assert len(data["extracted_pages"]) == 1


def test_delete_book_removes_directory(tmp_path):
    book_dir = _seed_book(tmp_path)
    assert book_dir.exists()
    response = client.delete("/v1/books/test-book-001")
    assert response.status_code == 200
    assert not book_dir.exists()


def test_delete_book_nonexistent_succeeds():
    response = client.delete("/v1/books/ghost-book")
    assert response.status_code == 200


def test_image_status_not_found():
    response = client.get("/v1/books/no-such-book/images/status")
    assert response.status_code == 404


def test_system_usage_returns_counts():
    response = client.get("/v1/system/usage")
    assert response.status_code == 200
    data = response.json()
    assert "llm_requests" in data
    assert "image_requests" in data


def test_upload_invalid_file_returns_400():
    response = client.post(
        "/v1/upload-docx",
        files={"file": ("test.docx", b"not a real docx file", "application/octet-stream")}
    )
    assert response.status_code == 400
