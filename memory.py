import sqlite3
import os
from config import DB_PATH


def init_db():
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("""
        CREATE TABLE IF NOT EXISTS profile (
            key TEXT PRIMARY KEY,
            value TEXT,
            updated_at TEXT DEFAULT CURRENT_TIMESTAMP
        )
    """)
    c.execute("""
        CREATE TABLE IF NOT EXISTS messages (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            role TEXT NOT NULL,
            content TEXT NOT NULL,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP
        )
    """)
    c.execute("""
        CREATE TABLE IF NOT EXISTS settings (
            key TEXT PRIMARY KEY,
            value TEXT
        )
    """)
    c.execute("""
        CREATE TABLE IF NOT EXISTS tasks (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            description TEXT NOT NULL,
            deadline TEXT,
            status TEXT DEFAULT 'open',
            created_at TEXT DEFAULT CURRENT_TIMESTAMP,
            completed_at TEXT
        )
    """)
    conn.commit()
    conn.close()


# --- Settings ---

def set_setting(key, value):
    conn = sqlite3.connect(DB_PATH)
    conn.execute("INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)", (key, value))
    conn.commit()
    conn.close()


def get_setting(key):
    conn = sqlite3.connect(DB_PATH)
    row = conn.execute("SELECT value FROM settings WHERE key = ?", (key,)).fetchone()
    conn.close()
    return row[0] if row else None


# --- Profile ---

def set_profile(key, value):
    conn = sqlite3.connect(DB_PATH)
    conn.execute(
        "INSERT OR REPLACE INTO profile (key, value, updated_at) VALUES (?, ?, datetime('now'))",
        (key, value)
    )
    conn.commit()
    conn.close()


def get_all_profile():
    conn = sqlite3.connect(DB_PATH)
    rows = conn.execute("SELECT key, value FROM profile").fetchall()
    conn.close()
    return {r[0]: r[1] for r in rows}


def delete_profile_key(key):
    conn = sqlite3.connect(DB_PATH)
    conn.execute("DELETE FROM profile WHERE key = ?", (key,))
    conn.commit()
    conn.close()


# --- Messages ---

def add_message(role, content):
    conn = sqlite3.connect(DB_PATH)
    conn.execute("INSERT INTO messages (role, content) VALUES (?, ?)", (role, content))
    conn.execute("""
        DELETE FROM messages WHERE id NOT IN (
            SELECT id FROM messages ORDER BY id DESC LIMIT 60
        )
    """)
    conn.commit()
    conn.close()


def get_recent_messages(limit=20):
    conn = sqlite3.connect(DB_PATH)
    rows = conn.execute(
        "SELECT role, content FROM messages ORDER BY id DESC LIMIT ?", (limit,)
    ).fetchall()
    conn.close()
    return [{"role": r[0], "content": r[1]} for r in reversed(rows)]


def clear_messages():
    conn = sqlite3.connect(DB_PATH)
    conn.execute("DELETE FROM messages")
    conn.commit()
    conn.close()


# --- Tasks ---

def add_task(description: str, deadline: str = None) -> int:
    conn = sqlite3.connect(DB_PATH)
    cur = conn.execute(
        "INSERT INTO tasks (description, deadline) VALUES (?, ?)",
        (description, deadline)
    )
    task_id = cur.lastrowid
    conn.commit()
    conn.close()
    return task_id


def get_open_tasks() -> list[dict]:
    conn = sqlite3.connect(DB_PATH)
    rows = conn.execute(
        "SELECT id, description, deadline, created_at FROM tasks WHERE status = 'open' ORDER BY id ASC"
    ).fetchall()
    conn.close()
    return [{"id": r[0], "description": r[1], "deadline": r[2], "created_at": r[3]} for r in rows]


def get_all_tasks() -> list[dict]:
    conn = sqlite3.connect(DB_PATH)
    rows = conn.execute(
        "SELECT id, description, deadline, status, created_at FROM tasks ORDER BY id DESC LIMIT 30"
    ).fetchall()
    conn.close()
    return [{"id": r[0], "description": r[1], "deadline": r[2], "status": r[3], "created_at": r[4]} for r in rows]


def complete_task(task_id: int) -> bool:
    conn = sqlite3.connect(DB_PATH)
    cur = conn.execute(
        "UPDATE tasks SET status = 'done', completed_at = datetime('now') WHERE id = ? AND status = 'open'",
        (task_id,)
    )
    changed = cur.rowcount > 0
    conn.commit()
    conn.close()
    return changed


def delete_task(task_id: int) -> bool:
    conn = sqlite3.connect(DB_PATH)
    cur = conn.execute("DELETE FROM tasks WHERE id = ?", (task_id,))
    changed = cur.rowcount > 0
    conn.commit()
    conn.close()
    return changed


def complete_task_by_description(keyword: str) -> list[int]:
    """Mark done any open tasks whose description contains the keyword. Returns list of completed IDs."""
    conn = sqlite3.connect(DB_PATH)
    rows = conn.execute(
        "SELECT id FROM tasks WHERE status = 'open' AND LOWER(description) LIKE ?",
        (f"%{keyword.lower()}%",)
    ).fetchall()
    ids = [r[0] for r in rows]
    if ids:
        conn.execute(
            f"UPDATE tasks SET status = 'done', completed_at = datetime('now') WHERE id IN ({','.join('?'*len(ids))})",
            ids
        )
        conn.commit()
    conn.close()
    return ids
