import json
import anthropic
from config import ANTHROPIC_API_KEY
from memory import (
    get_all_profile, get_recent_messages, add_message,
    get_open_tasks, get_active_goals,
    add_task, complete_task, update_task_progress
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
    return build_system_prompt(
        get_all_profile(),
        get_recent_messages(20),
        get_open_tasks(),
        get_active_goals(),
        calendar_events,
    )


def chat(user_message: str) -> tuple[str, list[dict]]:
    """Returns (reply_text, new_tasks)."""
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

    _detect_completions(user_message)
    _detect_progress_updates(user_message)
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


def generate_goal_plan(goal_title: str, goal_id: int) -> list[dict]:
    """
    Given a goal, have Claude generate 3-6 concrete first tasks to get started.
    Returns list of saved task dicts.
    """
    response = client.messages.create(
        model=MODEL,
        max_tokens=600,
        system=(
            "You are a practical planning assistant. Given a goal, generate 3-6 concrete, "
            "actionable first tasks that will create real momentum toward it. "
            "Tasks should be specific and doable within 1-2 weeks. "
            "For each task, decide if it has a hard deadline (exam, interview, fixed event = true; "
            "self-imposed soft targets = false). "
            "Return ONLY a raw JSON array. Each item: "
            "{\"description\": str, \"deadline\": str or null, \"hard_deadline\": bool}. "
            "No markdown, no preamble."
        ),
        messages=[{"role": "user", "content": f"Goal: {goal_title}"}],
    )
    text = response.content[0].text.strip()
    saved = []
    try:
        if text.startswith("["):
            items = json.loads(text)
            for item in items:
                if isinstance(item, dict) and item.get("description"):
                    task_id = add_task(
                        item["description"],
                        item.get("deadline"),
                        hard_deadline=item.get("hard_deadline", False),
                        goal_id=goal_id,
                    )
                    saved.append({
                        "id": task_id,
                        "description": item["description"],
                        "deadline": item.get("deadline"),
                        "hard_deadline": item.get("hard_deadline", False),
                    })
    except Exception:
        pass
    return saved


def _extract_tasks(user_message: str, bot_reply: str = "") -> list[dict]:
    """
    Extract new actionable tasks from the conversation turn.
    Also detects whether each task is a hard deadline.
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
            "You are a task extraction engine. Extract ALL actionable tasks from this conversation turn.\n\n"
            "ALWAYS create a task when:\n"
            "- The bot assigns or recommends a specific action with a deadline or timeframe\n"
            "- The bot sets a concrete deliverable (e.g. 'build X by Wednesday', 'talk to 2 people by Friday')\n"
            "- The user commits to doing something specific\n\n"
            "Be aggressive: if the bot told the user to do something concrete, that is a task. "
            "Do not wait for the user to agree. Do not skip tasks because they seem implicit.\n\n"
            "Do NOT create tasks for: vague advice, general principles, or things already in the existing list.\n\n"
            "hard_deadline=true only for external fixed events (exam, interview, client meeting). "
            "Bot-assigned deadlines are hard_deadline=false.\n\n"
            f"Existing tasks (do not duplicate):\n{existing}\n\n"
            "Return ONLY a raw JSON array. Each item: "
            "{\"description\": str, \"deadline\": str or null, \"hard_deadline\": bool}. "
            "If genuinely no tasks, return []. No markdown, no preamble."
        ),
        messages=[{"role": "user", "content": combined}],
    )
    text = response.content[0].text.strip()
    saved = []
    try:
        if text.startswith("["):
            items = json.loads(text)
            for item in items:
                if isinstance(item, dict) and item.get("description"):
                    task_id = add_task(
                        item["description"],
                        item.get("deadline"),
                        hard_deadline=item.get("hard_deadline", False),
                    )
                    saved.append({
                        "id": task_id,
                        "description": item["description"],
                        "deadline": item.get("deadline"),
                        "hard_deadline": item.get("hard_deadline", False),
                    })
    except Exception:
        pass
    return saved


def _detect_completions(user_message: str):
    open_tasks = get_open_tasks()
    if not open_tasks:
        return
    tasks_text = "\n".join(f"[#{t['id']}] {t['description']}" for t in open_tasks)
    response = client.messages.create(
        model=MODEL,
        max_tokens=100,
        system=(
            "Given open tasks and a user message, identify tasks the user says they FULLY completed. "
            "Return ONLY a raw JSON array of task IDs (integers). Example: [1, 3]. If none, return []."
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
    open_tasks = get_open_tasks()
    if not open_tasks:
        return
    tasks_text = "\n".join(
        f"[#{t['id']}] {t['description']}" + (f" (progress: {t['progress']})" if t.get('progress') else "")
        for t in open_tasks
    )
    response = client.messages.create(
        model=MODEL,
        max_tokens=200,
        system=(
            "Given open tasks and a user message, identify tasks where the user reports PARTIAL progress. "
            "Return a JSON array: [{\"id\": <task_id>, \"progress\": \"<short progress note>\"}]. "
            "Only include tasks with clear partial progress. If none, return []."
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


def check_hard_deadlines_today() -> list[dict]:
    """
    Called by the morning reminder job. Returns hard-deadline tasks that are due today
    based on Claude's interpretation of the deadline string.
    """
    from memory import get_hard_deadline_tasks_due_today
    from datetime import datetime
    import pytz
    from config import TIMEZONE

    candidates = get_hard_deadline_tasks_due_today()
    if not candidates:
        return []

    now = datetime.now(pytz.timezone(TIMEZONE))
    today_str = now.strftime("%A, %d %B %Y")
    tasks_text = "\n".join(f"[#{t['id']}] {t['description']} — deadline: {t['deadline']}" for t in candidates)

    response = client.messages.create(
        model=MODEL,
        max_tokens=100,
        system=(
            f"Today is {today_str}. Given tasks with deadline strings, return IDs of tasks due TODAY or OVERDUE. "
            "Return ONLY a raw JSON array of task IDs. Example: [2, 5]. If none, return []."
        ),
        messages=[{"role": "user", "content": tasks_text}],
    )
    text = response.content[0].text.strip()
    try:
        if text.startswith("["):
            due_ids = set(json.loads(text))
            return [t for t in candidates if t["id"] in due_ids]
    except Exception:
        pass
    return []
