from datetime import datetime
import pytz
from config import TIMEZONE, USER_NAME


def build_system_prompt(profile: dict, history: list, open_tasks: list,
                         goals: list = None, calendar_events: str = "") -> str:
    now = datetime.now(pytz.timezone(TIMEZONE))
    calendar_section = f"\n=== UPCOMING CALENDAR ===\n{calendar_events}" if calendar_events else ""
    goals_section = f"\n=== ACTIVE GOALS ===\n{_format_goals(goals)}" if goals else ""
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
{_format_profile(profile)}{goals_section}

=== OPEN TASKS ===
{_format_tasks(open_tasks)}{calendar_section}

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


def _format_goals(goals):
    if not goals:
        return "No active goals."
    lines = []
    for g in goals:
        lines.append(f"[G{g['id']}] {g['title']} ({g['category']}) — {g.get('task_summary', '')}".rstrip(" —"))
    return "\n".join(lines)


def _format_tasks(tasks):
    if not tasks:
        return "No open tasks."
    lines = []
    for t in tasks:
        deadline_str = f" — due: {t['deadline']}" if t.get('deadline') else ""
        progress_str = f" [{t['progress']}]" if t.get('progress') else ""
        hard_str     = " ⚠️" if t.get('hard_deadline') else ""
        goal_str     = f" (G{t['goal_id']})" if t.get('goal_id') else ""
        lines.append(f"[#{t['id']}]{hard_str} {t['description']}{deadline_str}{progress_str}{goal_str}")
    return "\n".join(lines)


def _format_history(messages):
    if not messages:
        return "No recent conversation."
    lines = []
    for msg in messages[-15:]:
        speaker = USER_NAME if msg["role"] == "user" else "Bot"
        lines.append(f"{speaker}: {msg['content']}")
    return "\n".join(lines)


CHECK_IN_PROMPTS = {
    "morning": (
        f"Generate a morning briefing for {USER_NAME}. "
        "Look at open tasks — tasks marked ⚠️ are hard deadlines. Prioritise those first. "
        "If a task has partial progress noted, reference it specifically. "
        "1) What today should be about in one line. "
        "2) The single most important task right now — pick the one with nearest/hardest deadline. "
        "3) One sharp question to focus them. "
        "Max 5 sentences. No greeting."
    ),
    "midday": (
        "It's midday. Check in on open tasks. "
        "Hard deadline tasks (⚠️) take priority — if one is due today or tomorrow, lead with that. "
        "If a task has progress noted, ask if they've moved further. "
        "1-3 sentences."
    ),
    "afternoon": (
        "Late afternoon. Look at today's open tasks. "
        "Hard deadline tasks (⚠️) that are due today or tomorrow — flag them directly. "
        "If any task has partial progress, call it out. "
        "1-3 sentences. No softening."
    ),
    "evening": (
        f"Evening wrap-up. Ask {USER_NAME} to account for the day. "
        "Reference open tasks — which moved (check progress notes)? Which didn't? "
        "If a hard deadline (⚠️) task was due today and isn't done, name it. "
        "End with one question about what they're committing to tomorrow. "
        "3-5 sentences max."
    ),
    "weekly": (
        "Weekly review. Give an honest assessment: "
        "1) Which tasks got done this week, which got ignored — especially hard deadline ones. "
        "2) Progress toward active goals — which are moving, which are stalled. "
        "3) One pattern you noticed — good or bad. "
        "4) One concrete thing to change next week. "
        "Max 10 sentences."
    ),
}
