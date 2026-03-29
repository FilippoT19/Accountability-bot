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
        CREATE TABLE IF NOT EXISTS goals (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT NOT NULL,
            category TEXT DEFAULT 'general',
            status TEXT DEFAULT 'active',
            created_at TEXT DEFAULT CURRENT_TIMESTAMP
        )
    """)
    c.execute("""
        CREATE TABLE IF NOT EXISTS tasks (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            description TEXT NOT NULL,
            deadline TEXT,
            status TEXT DEFAULT 'open',
            progress TEXT,
            hard_deadline INTEGER DEFAULT 0,
            goal_id INTEGER REFERENCES goals(id),
            created_at TEXT DEFAULT CURRENT_TIMESTAMP,
            completed_at TEXT
        )
    """)
    # Migrate existing DB: add columns if missing
    for col, definition in [
        ("progress",          "TEXT"),
        ("hard_deadline",     "INTEGER DEFAULT 0"),
        ("goal_id",           "INTEGER"),
        ("calendar_event_id", "TEXT"),
    ]:
        try:
            conn.execute(f"ALTER TABLE tasks ADD COLUMN {col} {definition}")
        except Exception:
            pass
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


# --- Goals ---

def add_goal(title: str, category: str = "general") -> int:
    conn = sqlite3.connect(DB_PATH)
    cur = conn.execute(
        "INSERT INTO goals (title, category) VALUES (?, ?)", (title, category)
    )
    goal_id = cur.lastrowid
    conn.commit()
    conn.close()
    return goal_id


def get_active_goals() -> list[dict]:
    conn = sqlite3.connect(DB_PATH)
    rows = conn.execute(
        "SELECT id, title, category, created_at FROM goals WHERE status = 'active' ORDER BY id ASC"
    ).fetchall()
    conn.close()
    return [{"id": r[0], "title": r[1], "category": r[2], "created_at": r[3]} for r in rows]


def complete_goal(goal_id: int) -> bool:
    conn = sqlite3.connect(DB_PATH)
    cur = conn.execute(
        "UPDATE goals SET status = 'done' WHERE id = ? AND status = 'active'", (goal_id,)
    )
    changed = cur.rowcount > 0
    conn.commit()
    conn.close()
    return changed


def get_goal_task_counts(goal_id: int) -> dict:
    conn = sqlite3.connect(DB_PATH)
    total = conn.execute("SELECT COUNT(*) FROM tasks WHERE goal_id = ?", (goal_id,)).fetchone()[0]
    done  = conn.execute("SELECT COUNT(*) FROM tasks WHERE goal_id = ? AND status = 'done'", (goal_id,)).fetchone()[0]
    conn.close()
    return {"total": total, "done": done}


# --- Tasks ---

def add_task(description: str, deadline: str = None, hard_deadline: bool = False, goal_id: int = None) -> int:
    conn = sqlite3.connect(DB_PATH)
    cur = conn.execute(
        "INSERT INTO tasks (description, deadline, hard_deadline, goal_id) VALUES (?, ?, ?, ?)",
        (description, deadline, 1 if hard_deadline else 0, goal_id)
    )
    task_id = cur.lastrowid
    conn.commit()
    conn.close()
    return task_id


def get_open_tasks() -> list[dict]:
    conn = sqlite3.connect(DB_PATH)
    rows = conn.execute(
        "SELECT id, description, deadline, progress, hard_deadline, goal_id, created_at "
        "FROM tasks WHERE status = 'open' ORDER BY id ASC"
    ).fetchall()
    conn.close()
    return [
        {"id": r[0], "description": r[1], "deadline": r[2], "progress": r[3],
         "hard_deadline": bool(r[4]), "goal_id": r[5], "created_at": r[6]}
        for r in rows
    ]


def get_hard_deadline_tasks_due_today() -> list[dict]:
    """Return hard-deadline tasks whose deadline string matches today."""
    conn = sqlite3.connect(DB_PATH)
    rows = conn.execute(
        "SELECT id, description, deadline FROM tasks "
        "WHERE status = 'open' AND hard_deadline = 1 AND deadline IS NOT NULL"
    ).fetchall()
    conn.close()
    return [{"id": r[0], "description": r[1], "deadline": r[2]} for r in rows]


def get_all_tasks() -> list[dict]:
    conn = sqlite3.connect(DB_PATH)
    rows = conn.execute(
        "SELECT id, description, deadline, status, progress, hard_deadline, goal_id, created_at "
        "FROM tasks ORDER BY id DESC LIMIT 30"
    ).fetchall()
    conn.close()
    return [
        {"id": r[0], "description": r[1], "deadline": r[2], "status": r[3],
         "progress": r[4], "hard_deadline": bool(r[5]), "goal_id": r[6], "created_at": r[7]}
        for r in rows
    ]


def set_task_calendar_event(task_id: int, event_id: str):
    conn = sqlite3.connect(DB_PATH)
    conn.execute("UPDATE tasks SET calendar_event_id = ? WHERE id = ?", (event_id, task_id))
    conn.commit()
    conn.close()


def get_task_calendar_event(task_id: int) -> str | None:
    conn = sqlite3.connect(DB_PATH)
    row = conn.execute("SELECT calendar_event_id FROM tasks WHERE id = ?", (task_id,)).fetchone()
    conn.close()
    return row[0] if row and row[0] else None


def update_task_progress(task_id: int, progress: str) -> bool:
    conn = sqlite3.connect(DB_PATH)
    cur = conn.execute(
        "UPDATE tasks SET progress = ? WHERE id = ? AND status = 'open'",
        (progress, task_id)
    )
    changed = cur.rowcount > 0
    conn.commit()
    conn.close()
    return changed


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


# --- Google Calendar tokens ---

def save_google_token(token_json: str):
    set_setting("google_token", token_json)


def get_google_token() -> str | None:
    return get_setting("google_token")


def save_google_bot_calendar_id(calendar_id: str):
    set_setting("google_bot_calendar_id", calendar_id)


def get_google_bot_calendar_id() -> str | None:
    return get_setting("google_bot_calendar_id")
