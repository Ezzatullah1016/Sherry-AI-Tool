import pytest
from app.db import (
    upsert_book, delete_book, hash_scene,
    get_pages_needing_regen, list_books, mark_image_generated
)


def test_upsert_book_creates_record(tmp_db):
    upsert_book("book-001", "My Story", 10)
    books = list_books()
    assert len(books) == 1
    assert books[0]["id"] == "book-001"
    assert books[0]["title"] == "My Story"
    assert books[0]["page_count"] == 10
    assert books[0]["status"] == "uploaded"


def test_upsert_book_replaces_on_conflict(tmp_db):
    upsert_book("book-001", "My Story", 10)
    upsert_book("book-001", "My Story Updated", 12)
    books = list_books()
    assert len(books) == 1
    assert books[0]["title"] == "My Story Updated"


def test_delete_book_removes_record(tmp_db):
    upsert_book("book-del", "Delete Me", 5)
    delete_book("book-del")
    books = list_books()
    assert all(b["id"] != "book-del" for b in books)


def test_delete_book_nonexistent_is_safe(tmp_db):
    delete_book("nonexistent-id")  # should not raise


def test_hash_scene_is_deterministic():
    page = {
        "page_number": 1,
        "setting": "a park",
        "mood": "happy",
        "time_of_day": "morning",
        "composition_notes": "wide shot",
        "props": ["ball"],
        "characters": [{"name": "Bailey"}]
    }
    assert hash_scene(page) == hash_scene(page)


def test_hash_scene_changes_with_content():
    base = {"setting": "park", "mood": "happy", "time_of_day": "morning",
            "composition_notes": "", "props": [], "characters": []}
    changed = {**base, "setting": "forest"}
    assert hash_scene(base) != hash_scene(changed)


def test_hash_scene_ignores_non_visual_fields():
    base = {"page_number": 1, "page_text": "text A", "setting": "park",
            "mood": "happy", "time_of_day": "morning",
            "composition_notes": "", "props": [], "characters": []}
    other = {**base, "page_number": 99, "page_text": "text B"}
    assert hash_scene(base) == hash_scene(other)


def test_get_pages_needing_regen_all_new(tmp_db):
    upsert_book("book-regen", "Regen Book", 1)
    page = {"page_number": 1, "setting": "park", "mood": "happy",
            "time_of_day": "morning", "composition_notes": "", "props": [], "characters": []}
    result = get_pages_needing_regen("book-regen", [page])
    assert result == [1]


def test_get_pages_needing_regen_skips_unchanged(tmp_db):
    upsert_book("book-skip", "Skip Book", 1)
    page = {"page_number": 1, "setting": "park", "mood": "happy",
            "time_of_day": "morning", "composition_notes": "", "props": [], "characters": []}
    mark_image_generated("book-skip", 1, "/path/page_001.png", hash_scene(page))
    assert get_pages_needing_regen("book-skip", [page]) == []


def test_get_pages_needing_regen_detects_change(tmp_db):
    upsert_book("book-change", "Changed Book", 1)
    page_v1 = {"page_number": 1, "setting": "park", "mood": "happy",
               "time_of_day": "morning", "composition_notes": "", "props": [], "characters": []}
    mark_image_generated("book-change", 1, "/path/page_001.png", hash_scene(page_v1))
    page_v2 = {**page_v1, "setting": "forest"}
    assert get_pages_needing_regen("book-change", [page_v2]) == [1]
