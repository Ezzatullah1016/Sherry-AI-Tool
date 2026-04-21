import pytest
import json
from pathlib import Path


@pytest.fixture
def tmp_db(tmp_path, monkeypatch):
    """Redirect DB_PATH to a temp file so tests never touch the real database."""
    db_file = tmp_path / "test_books.db"
    import app.db as db_module
    monkeypatch.setattr(db_module, "DB_PATH", db_file)
    db_module.init_db()
    return db_file


@pytest.fixture
def tmp_book_dir(tmp_path):
    """Create a minimal book directory structure for testing."""
    book_id = "test-book-001"
    book_dir = tmp_path / "data" / "books" / book_id
    output_dir = book_dir / "output"
    output_dir.mkdir(parents=True)

    extracted = {
        "book_title": "Test Book",
        "pages": [{"page_number": 1, "page_text": "Bailey went to the park."}]
    }
    (output_dir / "extracted_pages.json").write_text(json.dumps(extracted))
    (output_dir / "scenes.json").write_text(json.dumps({"book_title": "Test Book", "pages": []}))

    brand_dir = tmp_path / "data" / "brand"
    brand_dir.mkdir(parents=True)
    (brand_dir / "characters.json").write_text(json.dumps({"Bailey": {}, "Beau": {}}))

    return tmp_path, book_id
