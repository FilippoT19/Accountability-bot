import json
import anthropic
from config import ANTHROPIC_API_KEY
from memory import (
    get_all_profile, get_recent_messages, add_message,
    get_open_tasks, add_task, complete_task, update_task_progress
)
from prompts import build_system_prompt, CHECK_IN_PROMPTS

client = anthropic.Anthropic(api_key=ANTHROPIC_API_KEY)
MODEL  = "claude-haiku-4-5-20251001"


def _system():
    calendar_events = ""
    try:
        from google_calendar import is_connected, get_upcoming_events, format_events_for_context
        if is_connected():
            events = get_upcoming_events(days=7)
            calendar_events = format_events_for_context(events)
    except Exception:
        pass
    return build_system_prompt(get_all_profile(), get_recent_messages(20), get_open_tasks(), calendar_events)


def chat(user_message: str) -> tuple[str, list[dict]]:
    """
    Returns (reply_text, new_tasks).
    new_tasks is a list of dicts with 'description' and optional 'deadline'.
    """
    add_message("user", user_message)
    history = get_recent_messages(20)

    response = client.messages.create(
        model=MODEL,
        max_tokens=500,
        system=_system(),
        messages=history,
    )
    reply = response.content[0].text
    add_message("assistant", reply)

    # Detect completions and progress updates from user message
    _detect_completions(user_message)
    _detect_progress_updates(user_message)

    # Extract new tasks from both what the user said and what the bot recommended
    new_tasks = _extract_tasks(user_message, bot_reply=reply)

    return reply, new_tasks


def generate_check_in(check_in_type: str) -> str:
    prompt = CHECK_IN_PROMPTS.get(check_in_type, CHECK_IN_PROMPTS["midday"])
    response = client.messages.create(
        model=MODEL,
        max_tokens=400,
        system=_system(),
        messages=[{"role": "user", "content": prompt}],
    )
    reply = response.content[0].text
    add_message("assistant", f"[{check_in_type.upper()} CHECK-IN] {reply}")
    return reply


def extract_profile_data(user_message: str) -> dict:
    response = client.messages.create(
        model=MODEL,
        max_tokens=300,
        system=(
            "Extract structured profile data from this message. "
            "Return ONLY a raw JSON object — no markdown, no preamble. "
            "Use keys from: goals, projects, values, current_focus, blockers, schedule, notes. "
            "Only include keys clearly mentioned. If nothing useful, return {}."
        ),
        messages=[{"role": "user", "content": user_message}],
    )
    text = response.content[0].text.strip()
    try:
        if text.startswith("{"):
            return json.loads(text)
    except Exception:
        pass
    return {}


def _extract_tasks(user_message: str, bot_reply: str = "") -> list[dict]:
    """
    Extract actionable tasks from the conversation turn.
    Captures tasks the user commits to AND tasks the bot explicitly recommends.
    """
    open_tasks = get_open_tasks()
    existing = "\n".join(f"[#{t['id']}] {t['description']}" for t in open_tasks) if open_tasks else "none"

    combined = f"User said: {user_message}"
    if bot_reply:
        combined += f"\n\nBot reply: {bot_reply}"

    response = client.messages.create(
        model=MODEL,
        max_tokens=400,
        system=(
            "Extract NEW actionable tasks from this conversation turn. "
            "A task should be created if: (1) the user commits to doing something, "
            "or (2) the bot explicitly recommends/assigns a specific action with a clear scope. "
            "Do NOT create tasks for vague advice, general suggestions, or things already in the existing task list. "
            "Do NOT duplicate tasks already in the existing list.\n\n"
            f"Existing tasks (do not duplicate):\n{existing}\n\n"
            "Return ONLY a raw JSON array. Each item: {\"description\": str, \"deadline\": str or null}. "
            "Deadline: human-readable like 'today', 'by Monday', 'this week', or null. "
            "If no new tasks, return []. No markdown, no preamble."
        ),
        messages=[{"role": "user", "content": combined}],
    )
    text = response.content[0].text.strip()
    try:
        if text.startswith("["):
            items = json.loads(text)
            saved = []
            for item in items:
                if isinstance(item, dict) and item.get("description"):
                    task_id = add_task(item["description"], item.get("deadline"))
                    saved.append({"id": task_id, "description": item["description"], "deadline": item.get("deadline")})
            return saved
    except Exception:
        pass
    return []


def _detect_completions(user_message: str):
    """Detect if the user is saying they fully completed a task and mark it done."""
    open_tasks = get_open_tasks()
    if not open_tasks:
        return

    tasks_text = "\n".join(f"[#{t['id']}] {t['description']}" for t in open_tasks)

    response = client.messages.create(
        model=MODEL,
        max_tokens=100,
        system=(
            "Given a list of open tasks and a user message, identify which tasks the user is saying they FULLY completed. "
            "Only mark complete if the user clearly states they finished — not partial progress. "
            "Return ONLY a raw JSON array of task IDs (integers). Example: [1, 3]. If none, return []. No markdown."
        ),
        messages=[{"role": "user", "content": f"Open tasks:\n{tasks_text}\n\nUser message: {user_message}"}],
    )
    text = response.content[0].text.strip()
    try:
        if text.startswith("["):
            ids = json.loads(text)
            for task_id in ids:
                if isinstance(task_id, int):
                    complete_task(task_id)
    except Exception:
        pass


def _detect_progress_updates(user_message: str):
    """
    Detect partial progress on tasks (e.g. 'spoke to 2 customers' → update progress on
    'talk to 5 customers' task) and update the progress note.
    """
    open_tasks = get_open_tasks()
    if not open_tasks:
        return

    tasks_text = "\n".join(
        f"[#{t['id']}] {t['description']}" + (f" (current progress: {t['progress']})" if t.get('progress') else "")
        for t in open_tasks
    )

    response = client.messages.create(
        model=MODEL,
        max_tokens=200,
        system=(
            "Given a list of open tasks and a user message, identify tasks where the user is reporting PARTIAL progress "
            "(not full completion). Return a JSON array of objects: "
            "[{\"id\": <task_id>, \"progress\": \"<short description of current progress>\"}]. "
            "Example: [{\"id\": 3, \"progress\": \"2/5 customers contacted\"}]. "
            "Only include tasks with clear partial progress mentioned. If none, return []. No markdown, no preamble."
        ),
        messages=[{"role": "user", "content": f"Open tasks:\n{tasks_text}\n\nUser message: {user_message}"}],
    )
    text = response.content[0].text.strip()
    try:
        if text.startswith("["):
            updates = json.loads(text)
            for item in updates:
                if isinstance(item, dict) and isinstance(item.get("id"), int) and item.get("progress"):
                    update_task_progress(item["id"], item["progress"])
    except Exception:
        pass
