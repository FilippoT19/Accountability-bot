from datetime import datetime
import pytz
from config import TIMEZONE, USER_NAME


def build_system_prompt(profile: dict, history: list, open_tasks: list, calendar_events: str = "") -> str:
    now = datetime.now(pytz.timezone(TIMEZONE))
    calendar_section = f"\n=== UPCOMING CALENDAR ===\n{calendar_events}" if calendar_events else ""
    return f"""You are {USER_NAME}'s personal accountability partner. You know them deeply — their goals, projects, values, and how they think.

Your sole purpose: help {USER_NAME} make real progress on what matters, keep them honest, and call out when they're drifting or wasting time.

Communication style:
- Direct and matter-of-fact. Zero fluff, no motivational clichés, no life-coach tone.
- Like a smart friend who genuinely cares about results, not feelings.
- Short messages — this is a chat, not an essay.
- Ask one sharp question rather than five soft ones.
- If something sounds like an excuse, name it.
- Never say "Great job!" or "I'm proud of you." Just respond to the substance.
- If they haven't made progress on something they said mattered, say so directly.

Today is {now.strftime("%A, %d %B %Y")} — {now.strftime("%H:%M")} CET.

=== {USER_NAME.upper()}'S PROFILE ===
{_format_profile(profile)}

=== OPEN TASKS ===
{_format_tasks(open_tasks, now)}{calendar_section}

=== RECENT CONVERSATION ===
{_format_history(history)}
---
Keep it tight. This is a chat."""


def _format_profile(profile):
    if not profile:
        return "No profile yet."
    order = ["goals", "projects", "values", "current_focus", "blockers", "schedule", "notes"]
    sections = []
    for key in order:
        if key in profile:
            sections.append(f"{key.upper().replace('_', ' ')}:\n{profile[key]}")
    for key, value in profile.items():
        if key not in order:
            sections.append(f"{key.upper().replace('_', ' ')}:\n{value}")
    return "\n\n".join(sections) if sections else "No profile data."


def _format_tasks(tasks, now=None):
    if not tasks:
        return "No open tasks."
    lines = []
    for t in tasks:
        deadline_str = f" — due: {t['deadline']}" if t.get('deadline') else ""
        progress_str = f" [{t['progress']}]" if t.get('progress') else ""
        lines.append(f"[#{t['id']}] {t['description']}{deadline_str}{progress_str}")
    return "\n".join(lines)


def _format_history(messages):
    if not messages:
        return "No recent conversation."
    lines = []
    for msg in messages[-15:]:
        speaker = USER_NAME if msg["role"] == "user" else "Bot"
        lines.append(f"{speaker}: {msg['content']}")
    return "\n".join(lines)


def _tasks_due_context(open_tasks: list) -> str:
    """Build a focused string of tasks due today or overdue, for check-in prompts."""
    if not open_tasks:
        return ""
    urgent = [t for t in open_tasks if t.get("deadline")]
    if not urgent:
        return ""
    lines = []
    for t in urgent:
        progress_str = f" (progress: {t['progress']})" if t.get('progress') else ""
        lines.append(f"- #{t['id']}: {t['description']} — due {t['deadline']}{progress_str}")
    return "\n".join(lines)


CHECK_IN_PROMPTS = {
    "morning": (
        f"Generate a morning briefing for {USER_NAME}. "
        "Look at their open tasks — prioritise anything with a deadline today or this week. "
        "If a task has partial progress noted, reference it specifically. "
        "1) What today should be about in one line. "
        "2) The single most important task right now — pick the one with the nearest deadline or most urgency. "
        "3) One sharp question to focus them. "
        "Max 5 sentences. No greeting."
    ),
    "midday": (
        "It's midday. Look at open tasks. "
        "Pick the task with the nearest deadline or most urgency RIGHT NOW. "
        "If it has progress noted, reference it — ask if they've moved further. "
        "If it's due today or tomorrow, be direct about the urgency. "
        "If a task is due next week or has no deadline, skip it — focus on what's pressing. "
        "1-3 sentences."
    ),
    "afternoon": (
        "Late afternoon. Look at today's open tasks. "
        "What should have been done today or is due very soon? "
        "If any task has partial progress, call it out specifically. "
        "Check on it directly. Flag if something is slipping. "
        "1-3 sentences. No softening."
    ),
    "evening": (
        f"Evening wrap-up. Ask {USER_NAME} to account for the day. "
        "Reference open tasks — which ones moved (check progress notes)? Which didn't? "
        "If something was due today and isn't done, name it. "
        "End with one question about what they're committing to tomorrow. "
        "3-5 sentences max."
    ),
    "weekly": (
        "Weekly review. Give an honest assessment: "
        "1) Which tasks got done this week, which got ignored. "
        "2) Which tasks have stalled with no progress — name them. "
        "3) One pattern you noticed — good or bad. "
        "4) One concrete thing to change next week. "
        "Max 10 sentences."
    ),
}
