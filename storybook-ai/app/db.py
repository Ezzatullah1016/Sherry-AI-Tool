import sqlite3
import json
import hashlib
import time
import uuid
from pathlib import Path

DB_PATH = Path("data/books.db")


def get_conn():
    con = sqlite3.connect(DB_PATH)
    con.row_factory = sqlite3.Row
    return con


def init_db():
    con = get_conn()
    con.executescript("""
        CREATE TABLE IF NOT EXISTS books (
            id TEXT PRIMARY KEY,
            title TEXT,
            page_count INTEGER,
            status TEXT DEFAULT 'uploaded',
            created_at TEXT
        );
        CREATE TABLE IF NOT EXISTS pages (
            book_id TEXT,
            page_number INTEGER,
            scene_hash TEXT,
            image_generated INTEGER DEFAULT 0,
            image_path TEXT,
            scene_updated_at TEXT,
            image_generated_at TEXT,
            PRIMARY KEY (book_id, page_number)
        );
        CREATE TABLE IF NOT EXISTS characters (
            id TEXT PRIMARY KEY,
            book_id TEXT NOT NULL,
            name TEXT NOT NULL,
            description TEXT DEFAULT '',
            keywords TEXT DEFAULT '',
            char_type TEXT DEFAULT 'character',
            poses_generated INTEGER DEFAULT 0,
            created_at REAL,
            active INTEGER DEFAULT 1,
            tags TEXT DEFAULT ''
        );
    """)
    # Migrate: add columns to existing tables if they don't exist
    for col, defn in [
        ("active",  "INTEGER DEFAULT 1"),
        ("tags",    "TEXT DEFAULT ''"),
        ("profile", "TEXT DEFAULT '{}'"),
        # Consistency / identity locking
        ("canonical_image_path",  "TEXT DEFAULT NULL"),
        ("canonical_page_number", "INTEGER DEFAULT NULL"),
        ("canonical_score",       "INTEGER DEFAULT 0"),
    ]:
        try:
            con.execute(f"ALTER TABLE characters ADD COLUMN {col} {defn}")
            con.commit()
        except Exception:
            pass  # column already exists

    for col, defn in [
        ("consistency_score",   "INTEGER DEFAULT NULL"),
        ("validation_issues",   "TEXT DEFAULT NULL"),
        ("validation_attempt",  "INTEGER DEFAULT 0"),
    ]:
        try:
            con.execute(f"ALTER TABLE pages ADD COLUMN {col} {defn}")
            con.commit()
        except Exception:
            pass  # column already exists

    con.commit()
    con.close()


def upsert_book(id: str, title: str, page_count: int, status: str = "uploaded"):
    con = get_conn()
    con.execute(
        "INSERT OR REPLACE INTO books VALUES (?,?,?,?,datetime('now'))",
        (id, title, page_count, status)
    )
    con.commit()
    con.close()


def update_book_status(book_id: str, status: str):
    con = get_conn()
    con.execute("UPDATE books SET status=? WHERE id=?", (status, book_id))
    con.commit()
    con.close()


def list_books():
    con = get_conn()
    rows = con.execute("SELECT * FROM books ORDER BY created_at DESC").fetchall()
    con.close()
    return [dict(r) for r in rows]


def hash_scene(page: dict) -> str:
    fields = {k: page.get(k) for k in [
        "setting", "mood", "time_of_day", "composition_notes", "props", "characters"
    ]}
    return hashlib.md5(json.dumps(fields, sort_keys=True).encode()).hexdigest()


def upsert_page_scene(book_id: str, page_number: int, scene_hash: str):
    con = get_conn()
    con.execute("""
        INSERT INTO pages (book_id, page_number, scene_hash, scene_updated_at)
        VALUES (?,?,?,datetime('now'))
        ON CONFLICT(book_id, page_number) DO UPDATE SET
            scene_hash=excluded.scene_hash,
            scene_updated_at=excluded.scene_updated_at
    """, (book_id, page_number, scene_hash))
    con.commit()
    con.close()


def mark_image_generated(book_id: str, page_number: int, image_path: str, scene_hash: str):
    con = get_conn()
    con.execute("""
        INSERT INTO pages (book_id, page_number, image_generated, image_path, scene_hash, image_generated_at)
        VALUES (?,?,1,?,?,datetime('now'))
        ON CONFLICT(book_id, page_number) DO UPDATE SET
            image_generated=1,
            image_path=excluded.image_path,
            scene_hash=excluded.scene_hash,
            image_generated_at=excluded.image_generated_at
    """, (book_id, page_number, image_path, scene_hash))
    con.commit()
    con.close()


def delete_book(book_id: str):
    con = get_conn()
    con.execute("DELETE FROM pages WHERE book_id=?", (book_id,))
    con.execute("DELETE FROM books WHERE id=?", (book_id,))
    con.commit()
    con.close()


def get_pages_needing_regen(book_id: str, all_pages: list) -> list:
    """Return page numbers that need image regeneration (scene changed or no image yet)."""
    con = get_conn()
    rows = con.execute(
        "SELECT page_number, scene_hash, image_generated FROM pages WHERE book_id=?",
        (book_id,)
    ).fetchall()
    con.close()

    db_map = {r["page_number"]: r for r in rows}
    needs_regen = []
    for page in all_pages:
        pn = page["page_number"]
        current_hash = hash_scene(page)
        db_row = db_map.get(pn)
        if not db_row or not db_row["image_generated"] or db_row["scene_hash"] != current_hash:
            needs_regen.append(pn)
    return needs_regen


# ── Character World ───────────────────────────────────────────────────────────

def upsert_character(book_id: str, char_id: str, name: str, description: str,
                     keywords: str, char_type: str) -> str:
    con = get_conn()
    con.execute("""
        INSERT INTO characters (id, book_id, name, description, keywords, char_type, poses_generated, created_at)
        VALUES (?,?,?,?,?,?,0,?)
        ON CONFLICT(id) DO UPDATE SET
            name=excluded.name,
            description=excluded.description,
            keywords=excluded.keywords,
            char_type=excluded.char_type
    """, (char_id, book_id, name, description, keywords, char_type, time.time()))
    con.commit()
    con.close()
    return char_id


def get_characters_for_book(book_id: str) -> list:
    con = get_conn()
    rows = con.execute(
        "SELECT * FROM characters WHERE book_id=? ORDER BY created_at",
        (book_id,)
    ).fetchall()
    con.close()
    return [dict(r) for r in rows]


def get_character(char_id: str) -> dict | None:
    con = get_conn()
    row = con.execute("SELECT * FROM characters WHERE id=?", (char_id,)).fetchone()
    con.close()
    return dict(row) if row else None


def mark_poses_generated(char_id: str):
    con = get_conn()
    con.execute("UPDATE characters SET poses_generated=1 WHERE id=?", (char_id,))
    con.commit()
    con.close()


def update_character(char_id: str, fields: dict):
    allowed = {"name", "description", "keywords", "char_type", "active", "tags", "profile"}
    updates = {k: v for k, v in fields.items() if k in allowed}
    if not updates:
        return
    set_clause = ", ".join(f"{k}=?" for k in updates)
    values = list(updates.values()) + [char_id]
    con = get_conn()
    con.execute(f"UPDATE characters SET {set_clause} WHERE id=?", values)
    con.commit()
    con.close()


def delete_character(char_id: str):
    con = get_conn()
    con.execute("DELETE FROM characters WHERE id=?", (char_id,))
    con.commit()
    con.close()


def delete_characters_for_book(book_id: str):
    con = get_conn()
    con.execute("DELETE FROM characters WHERE book_id=?", (book_id,))
    con.commit()
    con.close()


# ── Consistency / Identity Locking ───────────────────────────────────────────

def mark_page_validated(book_id: str, page_number: int, score: int, issues: list, attempt: int = 0):
    """Store consistency validation result for a page."""
    con = get_conn()
    con.execute("""
        INSERT INTO pages (book_id, page_number, consistency_score, validation_issues, validation_attempt)
        VALUES (?,?,?,?,?)
        ON CONFLICT(book_id, page_number) DO UPDATE SET
            consistency_score=excluded.consistency_score,
            validation_issues=excluded.validation_issues,
            validation_attempt=excluded.validation_attempt
    """, (book_id, page_number, score, json.dumps(issues), attempt))
    con.commit()
    con.close()


def get_consistency_report(book_id: str) -> list:
    """Return per-page consistency data for a book."""
    con = get_conn()
    rows = con.execute(
        """SELECT page_number, consistency_score, validation_issues,
                  validation_attempt, image_path, image_generated
           FROM pages WHERE book_id=? ORDER BY page_number""",
        (book_id,)
    ).fetchall()
    con.close()
    result = []
    for r in rows:
        issues = []
        try:
            if r["validation_issues"]:
                issues = json.loads(r["validation_issues"])
        except Exception:
            pass
        score = r["consistency_score"]
        result.append({
            "page_number": r["page_number"],
            "score": score,
            "issues": issues,
            "attempt": r["validation_attempt"],
            "image_generated": bool(r["image_generated"]),
            "image_path": r["image_path"],
            "passed": score >= 75 if score is not None else None,
        })
    return result


def set_canonical_image(char_id: str, image_path: str, page_number: int, score: int = 0):
    """Mark a generated page image as the canonical reference for a character."""
    con = get_conn()
    con.execute(
        "UPDATE characters SET canonical_image_path=?, canonical_page_number=?, canonical_score=? WHERE id=?",
        (image_path, page_number, score, char_id)
    )
    con.commit()
    con.close()


def get_canonical_image(char_id: str) -> dict | None:
    """Return canonical frame info for a character."""
    con = get_conn()
    row = con.execute(
        "SELECT canonical_image_path, canonical_page_number, canonical_score FROM characters WHERE id=?",
        (char_id,)
    ).fetchone()
    con.close()
    if not row or not row["canonical_image_path"]:
        return None
    return {
        "canonical_image_path": row["canonical_image_path"],
        "canonical_page_number": row["canonical_page_number"],
        "canonical_score": row["canonical_score"] or 0,
    }


def get_unvalidated_pages(book_id: str) -> list:
    """Return page numbers with generated images but no consistency score yet."""
    con = get_conn()
    rows = con.execute(
        """SELECT page_number FROM pages
           WHERE book_id=? AND image_generated=1 AND consistency_score IS NULL
           ORDER BY page_number""",
        (book_id,)
    ).fetchall()
    con.close()
    return [r["page_number"] for r in rows]


def get_failing_pages(book_id: str, threshold: int = 75) -> list:
    """Return page numbers with consistency score below threshold."""
    con = get_conn()
    rows = con.execute(
        """SELECT page_number FROM pages
           WHERE book_id=? AND image_generated=1 AND consistency_score IS NOT NULL
             AND consistency_score < ?
           ORDER BY page_number""",
        (book_id, threshold)
    ).fetchall()
    con.close()
    return [r["page_number"] for r in rows]
