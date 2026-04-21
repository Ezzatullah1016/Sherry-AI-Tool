import os
import tempfile
import pytest
from docx import Document
from app.ingest.document_parser import parse_docx


def _make_docx(paragraphs: list) -> str:
    doc = Document()
    for p in paragraphs:
        doc.add_paragraph(p)
    tmp = tempfile.NamedTemporaryFile(delete=False, suffix=".docx")
    tmp.close()
    doc.save(tmp.name)
    return tmp.name


def test_parse_basic_with_page_markers():
    path = _make_docx([
        "The Adventure of Bailey",
        "Page 1",
        "Bailey woke up early.",
        "Page 2",
        "Beau was already outside.",
    ])
    try:
        result = parse_docx(path)
        assert result["book_title"] == "The Adventure of Bailey"
        assert len(result["pages"]) == 2
        assert result["pages"][0]["page_number"] == 1
        assert "Bailey" in result["pages"][0]["page_text"]
        assert result["pages"][1]["page_number"] == 2
    finally:
        os.unlink(path)


def test_parse_single_page_no_marker():
    path = _make_docx([
        "A Simple Story",
        "Once upon a time there was a child.",
    ])
    try:
        result = parse_docx(path)
        assert result["book_title"] == "A Simple Story"
        assert len(result["pages"]) == 1
        assert result["pages"][0]["page_number"] == 1
    finally:
        os.unlink(path)


def test_parse_multi_paragraph_per_page():
    path = _make_docx([
        "The Long Book",
        "Page 1",
        "First sentence.",
        "Second sentence.",
        "Page 2",
        "Third sentence.",
    ])
    try:
        result = parse_docx(path)
        page1_text = result["pages"][0]["page_text"]
        assert "First sentence" in page1_text
        assert "Second sentence" in page1_text
    finally:
        os.unlink(path)


def test_parse_case_insensitive_page_markers():
    path = _make_docx([
        "Bailey's Big Day",
        "page 1",
        "She ran outside.",
        "PAGE 2",
        "Beau followed.",
    ])
    try:
        result = parse_docx(path)
        assert len(result["pages"]) == 2
    finally:
        os.unlink(path)
