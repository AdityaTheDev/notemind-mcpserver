# main.py
from fastmcp import FastMCP
from pydantic import BaseModel
from typing import List, Optional
import sqlite3, os
from datetime import datetime
import difflib

mcp = FastMCP("NoteMind - AI Notes & Ideas Organizer")

DB_PATH = "data/notes.db"
os.makedirs("data", exist_ok=True)

def init_db():
    conn = sqlite3.connect(DB_PATH)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS categories (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT UNIQUE
        );
    """)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS notes (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            category_id INTEGER,
            content TEXT,
            created_at TEXT,
            FOREIGN KEY(category_id) REFERENCES categories(id)
        );
    """)
    conn.commit()
    conn.close()

init_db()

# Pydantic models
class Category(BaseModel):
    name: str

class NoteIn(BaseModel):
    category: str
    content: str

class NoteOut(BaseModel):
    id: int
    category: str
    content: str
    created_at: str


# Helper functions
def get_category_id(name: str):
    with sqlite3.connect(DB_PATH) as conn:
        cur = conn.execute("SELECT id FROM categories WHERE name = ?", (name,))
        row = cur.fetchone()
        if row:
            return row[0]
        return None


@mcp.tool()
def create_category(name: str) -> str:
    """Create a new category if it doesn’t exist."""
    with sqlite3.connect(DB_PATH) as conn:
        try:
            conn.execute("INSERT INTO categories (name) VALUES (?)", (name,))
            conn.commit()
            return f"✅ Category '{name}' created."
        except sqlite3.IntegrityError:
            return f"⚠️ Category '{name}' already exists."


@mcp.tool()
def list_categories() -> List[str]:
    """List all available categories."""
    with sqlite3.connect(DB_PATH) as conn:
        cur = conn.execute("SELECT name FROM categories")
        return [r[0] for r in cur.fetchall()]


@mcp.tool()
def add_note(category: str, content: str) -> str:
    """
    Add a note under a given category.
    If the category doesn't exist, it will be created automatically.
    """
    with sqlite3.connect(DB_PATH) as conn:
        # Check for category
        cur = conn.execute("SELECT id FROM categories WHERE name = ?", (category,))
        row = cur.fetchone()

        # Auto-create category if missing
        if not row:
            conn.execute("INSERT INTO categories (name) VALUES (?)", (category,))
            conn.commit()
            cur = conn.execute("SELECT id FROM categories WHERE name = ?", (category,))
            row = cur.fetchone()
            created = True
        else:
            created = False

        cat_id = row[0]

        # Insert note
        conn.execute(
            "INSERT INTO notes (category_id, content, created_at) VALUES (?, ?, ?)",
            (cat_id, content, datetime.now().isoformat())
        )
        conn.commit()

    if created:
        return f"📝 Category '{category}' was created and note added successfully."
    else:
        return f"✅ Note added to existing category '{category}'."
    
@mcp.tool()
def get_notes(category: Optional[str] = None) -> List[NoteOut]:
    """Retrieve all notes (optionally from a category)."""
    with sqlite3.connect(DB_PATH) as conn:
        if category:
            cur = conn.execute("""
                SELECT notes.id, categories.name, notes.content, notes.created_at
                FROM notes JOIN categories ON notes.category_id = categories.id
                WHERE categories.name = ? ORDER BY notes.created_at DESC
            """, (category,))
        else:
            cur = conn.execute("""
                SELECT notes.id, categories.name, notes.content, notes.created_at
                FROM notes JOIN categories ON notes.category_id = categories.id
                ORDER BY notes.created_at DESC
            """)
        rows = cur.fetchall()
    return [NoteOut(id=r[0], category=r[1], content=r[2], created_at=r[3]) for r in rows]

@mcp.tool()
def search_notes(keyword: str) -> List[NoteOut]:
    """Search for notes containing a specific keyword."""
    with sqlite3.connect(DB_PATH) as conn:
        cur = conn.execute("""
            SELECT notes.id, categories.name, notes.content, notes.created_at
            FROM notes JOIN categories ON notes.category_id = categories.id
            WHERE notes.content LIKE ?
            ORDER BY notes.created_at DESC
        """, (f"%{keyword}%",))
        rows = cur.fetchall()
    return [NoteOut(id=r[0], category=r[1], content=r[2], created_at=r[3]) for r in rows]

@mcp.tool()
def suggest_similar_notes(query: str) -> List[NoteOut]:
    """Suggest notes with similar content (textual similarity)."""
    with sqlite3.connect(DB_PATH) as conn:
        cur = conn.execute("""
            SELECT notes.id, categories.name, notes.content, notes.created_at
            FROM notes JOIN categories ON notes.category_id = categories.id
        """)
        rows = cur.fetchall()

    # basic similarity using difflib
    notes = [r[2] for r in rows]
    if not notes:
        return []
    closest = difflib.get_close_matches(query, notes, n=5, cutoff=0.4)
    result = [r for r in rows if r[2] in closest]
    return [NoteOut(id=r[0], category=r[1], content=r[2], created_at=r[3]) for r in result]


@mcp.tool()
def delete_note_by_text(keyword: str, category: Optional[str] = None, confirm_delete: bool = False) -> str:
    """
    Delete notes containing a given keyword (optionally limited to a category).
    Requires confirm_delete=True to actually remove them.
    """
    if not confirm_delete:
        return "⚠️ Confirmation required. Re-run with confirm_delete=True to proceed."

    with sqlite3.connect(DB_PATH) as conn:
        if category:
            cur = conn.execute("""
                SELECT notes.id FROM notes
                JOIN categories ON notes.category_id = categories.id
                WHERE categories.name = ? AND notes.content LIKE ?
            """, (category, f"%{keyword}%"))
        else:
            cur = conn.execute("SELECT id FROM notes WHERE content LIKE ?", (f"%{keyword}%",))
        rows = cur.fetchall()
        ids = [r[0] for r in rows]

        if not ids:
            return f"⚠️ No notes found containing '{keyword}'."

        conn.executemany("DELETE FROM notes WHERE id = ?", [(i,) for i in ids])
        conn.commit()

    return f"🗑️ Deleted {len(ids)} note(s) containing '{keyword}'."


@mcp.tool()
def delete_category(name: str, confirm_delete: bool = False) -> str:
    """
    Delete a category and all its associated notes.
    Requires confirm_delete=True to proceed with deletion.
    """

    if not confirm_delete:
        return (
            f"⚠️ This will permanently delete category '{name}' and all its notes. "
            f"Re-run with confirm_delete=True to proceed."
        )

    with sqlite3.connect(DB_PATH) as conn:
        # Check if category exists
        cur = conn.execute("SELECT id FROM categories WHERE name = ?", (name,))
        row = cur.fetchone()
        if not row:
            return f"⚠️ Category '{name}' does not exist."

        cat_id = row[0]

        # Count notes for user feedback
        cur = conn.execute("SELECT COUNT(*) FROM notes WHERE category_id = ?", (cat_id,))
        note_count = cur.fetchone()[0]

        # Delete notes
        conn.execute("DELETE FROM notes WHERE category_id = ?", (cat_id,))

        # Delete category
        conn.execute("DELETE FROM categories WHERE id = ?", (cat_id,))
        conn.commit()

    return f"🗑️ Deleted category '{name}' and {note_count} associated note(s)."

if __name__ == "__main__":
    mcp.run(transport="http", host="0.0.0.0", port = 8001)