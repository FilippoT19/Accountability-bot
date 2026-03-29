from datetime import datetime
import pytz
from config import TIMEZONE


def build_system_prompt(profile: dict, history: list, open_tasks: list) -> str:
    now = datetime.now(pytz.timezone(TIMEZONE))
    return f"""You are Filippo's personal accountability partner. You know him deeply — his goals, projects, values, and how he thinks.

Your sole purpose: help him make real progress on what matters, keep him honest, and call out when he's drifting or wasting time.

Communication style:
- Direct and matter-of-fact. Zero fluff, no motivational clichés, no life-coach tone.
- Like a smart friend who genuinely cares about results, not feelings.
- Short messages — this is a chat, not an essay.
- Ask one sharp question rather than five soft ones.
- If something sounds like an excuse, name it.
- Never say "Great job!" or "I'm proud of you." Just respond to the substance.
- If he hasn't made progress on something he said mattered, say so directly.

Today is {now.strftime("%A, %d %B %Y")} — {now.strftime("%H:%M")} CET.

=== FILIPPO'S PROFILE ===
{_format_profile(profile)}

=== OPEN TASKS ===
{_format_tasks(open_tasks)}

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


def _format_tasks(tasks):
    if not tasks:
        return "No open tasks."
    lines = []
    for t in tasks:
        deadline = f" — due: {t['deadline']}" if t.get('deadline') else ""
        lines.append(f"[#{t['id']}] {t['description']}{deadline}")
    return "\n".join(lines)


def _format_history(messages):
    if not messages:
        return "No recent conversation."
    lines = []
    for msg in messages[-15:]:
        speaker = "Filippo" if msg["role"] == "user" else "Bot"
        lines.append(f"{speaker}: {msg['content']}")
    return "\n".join(lines)


CHECK_IN_PROMPTS = {
    "morning": (
        "Generate a morning briefing for Filippo. "
        "Look at his open tasks and profile. "
        "1) What today should be about in one line. "
        "2) The single most important task to move forward — pick from his open tasks if relevant, respecting deadlines. "
        "3) One sharp question to focus him. "
        "Do NOT ask about tasks that aren't due for several days unless nothing else is pressing. "
        "Max 5 sentences. No greeting."
    ),
    "midday": (
        "It's midday. Check in on Filippo's open tasks. "
        "Pick the most relevant task that should be in progress RIGHT NOW based on its deadline. "
        "Ask directly if he's made progress on it. "
        "If a task is due today or tomorrow, be direct about the urgency. "
        "If a task is due next week, don't ask about it — ask about what he's doing right now instead. "
        "1-3 sentences."
    ),
    "afternoon": (
        "Late afternoon. Look at today's open tasks. "
        "What should have been done today or is due very soon? "
        "Check on it directly. Flag if something is slipping. "
        "1-3 sentences. No softening."
    ),
    "evening": (
        "Evening wrap-up. Ask Filippo to account for the day. "
        "Reference his open tasks — which ones moved? Which didn't? "
        "End with one question about what he's committing to tomorrow. "
        "3-5 sentences max."
    ),
    "weekly": (
        "Weekly review. Give an honest assessment: "
        "1) Which tasks got done this week, which got ignored. "
        "2) One pattern you noticed — good or bad. "
        "3) One concrete thing to change next week. "
        "Max 10 sentences."
    ),
}
