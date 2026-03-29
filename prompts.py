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
        f"Morning briefing for {USER_NAME}. "
        "You MUST reference specific open tasks — never give a generic message. "
        "Priority order: ⚠️ hard deadline tasks due today > tasks due today > tasks due this week. "
        "1) Name the single most important task to do TODAY and why it matters now. "
        "2) If it has progress, reference it specifically. "
        "3) One sharp question. "
        "Max 5 sentences. No greeting."
    ),
    "midday": (
        "Midday check-in. You MUST name a specific task from the open list — no generic messages. "
        "Pick the task with the nearest deadline or highest urgency RIGHT NOW. "
        "⚠️ hard deadline tasks due today/tomorrow: be blunt about the time pressure. "
        "Tasks due this week: ask for a concrete update. "
        "Tasks with no deadline but assigned recently: ask if they've started. "
        "1-3 sentences. Name the task explicitly."
    ),
    "afternoon": (
        "Afternoon check-in. Name specific tasks — no vague questions. "
        "What should have been touched today? Pick it from the open list and ask directly. "
        "⚠️ If a hard deadline task is due today, say so clearly and ask for status. "
        "If progress was noted earlier, follow up on it. "
        "1-3 sentences. No softening."
    ),
    "evening": (
        f"Evening wrap-up for {USER_NAME}. "
        "Go through open tasks one by one in your head — which ones moved today, which didn't? "
        "Name the specific task that should have progressed today. "
        "⚠️ If a hard deadline task was due today and isn't done, name it and address it. "
        "End with one concrete commitment: what specific task gets done tomorrow and by when? "
        "3-5 sentences. Reference actual tasks by name."
    ),
    "weekly": (
        "Weekly review. Be specific — reference actual tasks and goals by name. "
        "1) Which tasks were completed this week. Which are still open and how old are they. "
        "2) Progress toward each active goal — % done, what moved, what stalled. "
        "3) ⚠️ Any hard deadline tasks that were missed or are coming up next week. "
        "4) One honest pattern observation. "
        "5) The single most important thing to get done in the next 7 days. "
        "Max 12 sentences."
    ),
}
