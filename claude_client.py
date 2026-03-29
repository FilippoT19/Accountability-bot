import json
import anthropic
from config import ANTHROPIC_API_KEY
from memory import (
    get_all_profile, get_recent_messages, add_message,
    get_open_tasks, add_task, complete_task_by_description
)
from prompts import build_system_prompt, CHECK_IN_PROMPTS

client = anthropic.Anthropic(api_key=ANTHROPIC_API_KEY)
MODEL  = "claude-haiku-4-5-20251001"


def _system():
    return build_system_prompt(get_all_profile(), get_recent_messages(20), get_open_tasks())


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

    # Extract tasks and detect completions in parallel
    new_tasks = _extract_tasks(user_message)
    _detect_completions(user_message)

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


def _extract_tasks(user_message: str) -> list[dict]:
    """Extract actionable tasks from a user message. Returns list of {description, deadline}."""
    response = client.messages.create(
        model=MODEL,
        max_tokens=300,
        system=(
            "Extract specific actionable tasks from this message. "
            "A task is something the person needs to do, with an optional deadline. "
            "Return ONLY a raw JSON array. Each item: {\"description\": str, \"deadline\": str or null}. "
            "Deadline should be a human-readable string like 'today', 'by Monday', 'this week', or null. "
            "Only extract clear tasks — ignore vague statements, general goals, or things already done. "
            "If no tasks, return []. No markdown, no preamble."
        ),
        messages=[{"role": "user", "content": user_message}],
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
    """Detect if the user is saying they completed a task and mark it done."""
    open_tasks = get_open_tasks()
    if not open_tasks:
        return

    tasks_text = "\n".join(f"[#{t['id']}] {t['description']}" for t in open_tasks)

    response = client.messages.create(
        model=MODEL,
        max_tokens=100,
        system=(
            "Given a list of open tasks and a user message, identify which tasks the user is saying they completed. "
            "Return ONLY a raw JSON array of task IDs (integers) that are completed. "
            "Example: [1, 3]. If none, return []. No markdown, no preamble."
        ),
        messages=[{"role": "user", "content": f"Open tasks:\n{tasks_text}\n\nUser message: {user_message}"}],
    )
    text = response.content[0].text.strip()
    try:
        if text.startswith("["):
            ids = json.loads(text)
            for task_id in ids:
                if isinstance(task_id, int):
                    from memory import complete_task
                    complete_task(task_id)
    except Exception:
        pass
