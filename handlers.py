import logging
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import ContextTypes, CommandHandler, MessageHandler, CallbackQueryHandler, filters
from memory import (
    set_setting, get_setting, set_profile, get_all_profile,
    delete_profile_key, clear_messages,
    add_task, get_open_tasks, get_all_tasks, complete_task, delete_task,
    add_goal, get_active_goals, complete_goal, get_goal_task_counts,
    get_recent_messages,
    set_task_calendar_event, get_task_calendar_event,
)
from claude_client import chat, generate_check_in, extract_profile_data, generate_goal_plan

logger = logging.getLogger(__name__)


def _try_add_to_calendar(task_id: int, description: str, deadline: str = None) -> str | None:
    """Add a task to the bot calendar. Returns event_id or None."""
    try:
        from google_calendar import is_connected, add_task_to_calendar, get_google_bot_calendar_id
        if not is_connected() or not get_google_bot_calendar_id():
            return None
        event = add_task_to_calendar(task_id, description, deadline)
        if event and event.get("id"):
            set_task_calendar_event(task_id, event["id"])
            return event["id"]
    except Exception:
        pass
    return None


def _remove_calendar_keyboard(tasks: list[dict]) -> InlineKeyboardMarkup | None:
    """Build an inline keyboard with one 'Remove from calendar' button per task that has a calendar event."""
    buttons = []
    for t in tasks:
        if t.get("cal_event_id"):
            label = t["description"][:35] + "…" if len(t["description"]) > 35 else t["description"]
            buttons.append([InlineKeyboardButton(
                f"🗑 Remove from calendar: {label}",
                callback_data=f"rmcal_{t['id']}"
            )])
    return InlineKeyboardMarkup(buttons) if buttons else None


async def handle_remove_calendar(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Callback: remove a task's calendar event when the user taps the inline button."""
    query = update.callback_query
    await query.answer()
    try:
        task_id = int(query.data.split("_")[1])
        event_id = get_task_calendar_event(task_id)
        if event_id:
            from google_calendar import delete_event
            deleted = delete_event(event_id)
            set_task_calendar_event(task_id, "")
            if deleted:
                await query.edit_message_reply_markup(reply_markup=None)
                await query.message.reply_text("✓ Removed from calendar.")
            else:
                await query.message.reply_text("Event not found in bot calendar (may already be removed).")
        else:
            await query.message.reply_text("No calendar event linked to this task.")
    except Exception as e:
        await query.message.reply_text(f"Error: {e}")


async def cmd_start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    set_setting("chat_id", str(update.effective_chat.id))
    await update.message.reply_text(
        "Running.\n\n"
        "Check-ins: 08:00, 13:00, 17:00, 21:00 daily — Sunday 20:00 weekly review.\n\n"
        "Talk to me normally. I track tasks, progress, and goals automatically.\n\n"
        "Tasks:\n"
        "/tasks — open tasks\n"
        "/task <desc> | <deadline> — add manually\n"
        "/done <id> — mark complete\n"
        "/deltask <id> — delete\n"
        "/remind <id> — set hard deadline reminder\n\n"
        "Goals:\n"
        "/goal <title> — create a goal + auto-generate first tasks\n"
        "/goals — see active goals and progress\n"
        "/goalsdone <id> — mark a goal complete\n\n"
        "Profile:\n"
        "/profile — your profile\n"
        "/set <key> <value> — set a field\n"
        "/delete <key> — remove a field\n\n"
        "Other:\n"
        "/checkin — trigger check-in now\n"
        "/export — dump everything (profile, goals, tasks, recent chat)\n"
        "/clear — wipe conversation history\n"
        "/id — your chat ID\n\n"
        "Google Calendar:\n"
        "/connectcalendar — connect Google Calendar\n"
        "/setupcalendar — create bot's dedicated calendar\n"
        "/calendar — today's events\n"
        "/addevent <title> | <date> | <time> — add event\n"
        "/delevent <event_id> — delete event from bot calendar"
    )


async def cmd_profile(update: Update, context: ContextTypes.DEFAULT_TYPE):
    profile = get_all_profile()
    if not profile:
        await update.message.reply_text("No profile yet. Tell me your goals and what you're working on.")
        return
    lines = [f"*{k.upper().replace('_',' ')}*\n{v}" for k, v in profile.items()]
    await update.message.reply_text("\n\n".join(lines), parse_mode="Markdown")


async def cmd_set(update: Update, context: ContextTypes.DEFAULT_TYPE):
    args = context.args
    if len(args) < 2:
        await update.message.reply_text("Usage: /set <key> <value>")
        return
    key = args[0].lower().replace(" ", "_")
    value = " ".join(args[1:])
    set_profile(key, value)
    await update.message.reply_text(f"✓ {key} saved.")


async def cmd_delete(update: Update, context: ContextTypes.DEFAULT_TYPE):
    args = context.args
    if not args:
        await update.message.reply_text("Usage: /delete <key>")
        return
    delete_profile_key(args[0].lower())
    await update.message.reply_text(f"✓ {args[0]} removed.")


async def cmd_tasks(update: Update, context: ContextTypes.DEFAULT_TYPE):
    tasks = get_open_tasks()
    if not tasks:
        await update.message.reply_text("No open tasks.")
        return
    lines = []
    for t in tasks:
        deadline = f" — *{t['deadline']}*" if t.get("deadline") else ""
        progress = f" `{t['progress']}`" if t.get("progress") else ""
        hard     = " ⚠️" if t.get("hard_deadline") else ""
        goal     = f" (G{t['goal_id']})" if t.get("goal_id") else ""
        lines.append(f"#{t['id']}{hard} {t['description']}{deadline}{progress}{goal}")
    await update.message.reply_text("*Open tasks:*\n" + "\n".join(lines), parse_mode="Markdown")


async def cmd_task(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not context.args:
        await update.message.reply_text("Usage: /task <description> | <deadline>")
        return
    raw = " ".join(context.args)
    if "|" in raw:
        parts = raw.split("|", 1)
        description, deadline = parts[0].strip(), parts[1].strip()
    else:
        description, deadline = raw.strip(), None
    task_id = add_task(description, deadline)
    deadline_str = f" — due *{deadline}*" if deadline else ""

    cal_event_id = _try_add_to_calendar(task_id, description, deadline)
    cal_note = " 📅 Added to calendar." if cal_event_id else ""

    tasks_with_cal = [{"id": task_id, "description": description, "cal_event_id": cal_event_id}]
    keyboard = _remove_calendar_keyboard(tasks_with_cal)

    await update.message.reply_text(
        f"✓ Task #{task_id} added: {description}{deadline_str}{cal_note}",
        parse_mode="Markdown",
        reply_markup=keyboard,
    )


async def cmd_done(update: Update, context: ContextTypes.DEFAULT_TYPE):
    args = context.args
    if not args or not args[0].isdigit():
        await update.message.reply_text("Usage: /done <task id>")
        return
    task_id = int(args[0])
    if complete_task(task_id):
        await update.message.reply_text(f"✓ Task #{task_id} marked complete.")
    else:
        await update.message.reply_text(f"Task #{task_id} not found or already done.")


async def cmd_deltask(update: Update, context: ContextTypes.DEFAULT_TYPE):
    args = context.args
    if not args or not args[0].isdigit():
        await update.message.reply_text("Usage: /deltask <task id>")
        return
    task_id = int(args[0])
    if delete_task(task_id):
        await update.message.reply_text(f"✓ Task #{task_id} deleted.")
    else:
        await update.message.reply_text(f"Task #{task_id} not found.")


async def cmd_remind(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Mark a task as hard deadline so the morning reminder job picks it up."""
    args = context.args
    if not args or not args[0].isdigit():
        await update.message.reply_text("Usage: /remind <task id>")
        return
    task_id = int(args[0])
    import sqlite3
    from config import DB_PATH
    conn = sqlite3.connect(DB_PATH)
    cur = conn.execute(
        "UPDATE tasks SET hard_deadline = 1 WHERE id = ? AND status = 'open'", (task_id,)
    )
    changed = cur.rowcount > 0
    conn.commit()
    conn.close()
    if changed:
        await update.message.reply_text(
            f"⚠️ Task #{task_id} flagged as hard deadline. "
            "I'll remind you on the morning it's due."
        )
    else:
        await update.message.reply_text(f"Task #{task_id} not found or already done.")


# --- Goals ---

async def cmd_goal(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not context.args:
        await update.message.reply_text("Usage: /goal <title>\nExample: /goal Launch SaaS MVP by July")
        return
    title = " ".join(context.args)
    await context.bot.send_chat_action(chat_id=update.effective_chat.id, action="typing")

    goal_id = add_goal(title)
    tasks = generate_goal_plan(title, goal_id)

    lines = [f"*Goal G{goal_id}:* {title}\n\n*First tasks:*"]
    for t in tasks:
        deadline_str = f" — *{t['deadline']}*" if t.get("deadline") else ""
        hard_str     = " ⚠️" if t.get("hard_deadline") else ""
        lines.append(f"#{t['id']}{hard_str} {t['description']}{deadline_str}")

    if not tasks:
        lines.append("(Could not generate tasks — tell me more and I'll add them manually.)")

    tasks_with_cal = []
    for t in tasks:
        cal_event_id = _try_add_to_calendar(t["id"], t["description"], t.get("deadline"))
        tasks_with_cal.append({**t, "cal_event_id": cal_event_id})

    cal_count = sum(1 for t in tasks_with_cal if t.get("cal_event_id"))
    if cal_count:
        lines.append(f"\n📅 {cal_count} task(s) added to calendar.")

    keyboard = _remove_calendar_keyboard(tasks_with_cal)
    await update.message.reply_text("\n".join(lines), parse_mode="Markdown", reply_markup=keyboard)


async def cmd_goals(update: Update, context: ContextTypes.DEFAULT_TYPE):
    goals = get_active_goals()
    if not goals:
        await update.message.reply_text("No active goals. Use /goal <title> to create one.")
        return
    lines = ["*Active goals:*"]
    for g in goals:
        counts = get_goal_task_counts(g["id"])
        total, done = counts["total"], counts["done"]
        progress_str = f" — {done}/{total} tasks done" if total > 0 else " — no tasks yet"
        lines.append(f"G{g['id']} *{g['title']}*{progress_str} ({g['category']})")
    await update.message.reply_text("\n".join(lines), parse_mode="Markdown")


async def cmd_goal_done(update: Update, context: ContextTypes.DEFAULT_TYPE):
    args = context.args
    if not args or not args[0].isdigit():
        await update.message.reply_text("Usage: /goaldone <goal id>")
        return
    goal_id = int(args[0])
    if complete_goal(goal_id):
        await update.message.reply_text(f"✓ Goal G{goal_id} marked complete.")
    else:
        await update.message.reply_text(f"Goal G{goal_id} not found or already done.")


# --- Export ---

async def cmd_export(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Dump profile + goals + tasks + recent conversation for external review."""
    profile = get_all_profile()
    goals   = get_active_goals()
    tasks   = get_open_tasks()
    messages = get_recent_messages(20)

    lines = ["*=== EXPORT ===*\n"]

    lines.append("*PROFILE*")
    if profile:
        for k, v in profile.items():
            lines.append(f"{k}: {v}")
    else:
        lines.append("(empty)")

    lines.append("\n*GOALS*")
    if goals:
        for g in goals:
            counts = get_goal_task_counts(g["id"])
            lines.append(f"G{g['id']} {g['title']} ({g['category']}) — {counts['done']}/{counts['total']} tasks")
    else:
        lines.append("(none)")

    lines.append("\n*OPEN TASKS*")
    if tasks:
        for t in tasks:
            deadline = f" | due: {t['deadline']}" if t.get("deadline") else ""
            progress = f" | {t['progress']}" if t.get("progress") else ""
            hard     = " ⚠️" if t.get("hard_deadline") else ""
            goal     = f" | G{t['goal_id']}" if t.get("goal_id") else ""
            lines.append(f"#{t['id']}{hard} {t['description']}{deadline}{progress}{goal}")
    else:
        lines.append("(none)")

    lines.append("\n*RECENT CONVERSATION (last 20)*")
    for msg in messages:
        speaker = "You" if msg["role"] == "user" else "Bot"
        content = msg["content"][:200] + "…" if len(msg["content"]) > 200 else msg["content"]
        lines.append(f"{speaker}: {content}")

    text = "\n".join(lines)
    # Telegram max message length is 4096 — split if needed
    for i in range(0, len(text), 4000):
        await update.message.reply_text(text[i:i+4000], parse_mode="Markdown")


# --- Check-in / util ---

async def cmd_checkin(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await context.bot.send_chat_action(chat_id=update.effective_chat.id, action="typing")
    reply = generate_check_in("midday")
    await update.message.reply_text(reply)


async def cmd_clear(update: Update, context: ContextTypes.DEFAULT_TYPE):
    clear_messages()
    await update.message.reply_text("Conversation history cleared.")


async def cmd_id(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        f"Your chat ID: `{update.effective_chat.id}`", parse_mode="Markdown"
    )


# --- Google Calendar ---

async def cmd_connect_calendar(update: Update, context: ContextTypes.DEFAULT_TYPE):
    from config import GOOGLE_CLIENT_ID, GOOGLE_CLIENT_SECRET
    if not GOOGLE_CLIENT_ID or not GOOGLE_CLIENT_SECRET:
        await update.message.reply_text(
            "Google credentials not configured. Add GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET to Railway Variables."
        )
        return
    try:
        from google_calendar import get_auth_url
        url = get_auth_url()
        await update.message.reply_text(
            "Open this URL in your browser and authorise access:\n\n"
            f"{url}\n\n"
            "After authorising, you'll be redirected to a page that won't load. "
            "Copy the full URL from the address bar and send it as:\n"
            "/authcalendar <paste full URL>"
        )
    except Exception as e:
        await update.message.reply_text(f"Error: {e}")


async def cmd_auth_calendar(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not context.args:
        await update.message.reply_text("Usage: /authcalendar <code or full redirect URL>")
        return
    code_or_url = " ".join(context.args)
    try:
        from google_calendar import exchange_code
        success = exchange_code(code_or_url)
        if success:
            await update.message.reply_text(
                "Google Calendar connected.\n\nRun /setupcalendar to create the bot's dedicated calendar."
            )
        else:
            await update.message.reply_text(
                "Failed. Try /connectcalendar again — the code expires quickly."
            )
    except Exception as e:
        await update.message.reply_text(f"Error: {e}")


async def cmd_setup_calendar(update: Update, context: ContextTypes.DEFAULT_TYPE):
    try:
        from google_calendar import setup_bot_calendar, is_connected
        if not is_connected():
            await update.message.reply_text("Not connected. Run /connectcalendar first.")
            return
        setup_bot_calendar()
        await update.message.reply_text(
            "Bot calendar ready. I'll create events there and can read all your other calendars.\n"
            "I will never delete events from your personal calendars."
        )
    except Exception as e:
        await update.message.reply_text(f"Error: {e}")


async def cmd_calendar(update: Update, context: ContextTypes.DEFAULT_TYPE):
    try:
        from google_calendar import is_connected, get_todays_events, format_events_for_display
        if not is_connected():
            await update.message.reply_text("Not connected. Run /connectcalendar first.")
            return
        await context.bot.send_chat_action(chat_id=update.effective_chat.id, action="typing")
        events = get_todays_events()
        text = format_events_for_display(events)
        await update.message.reply_text(f"*Today's events:*\n{text}", parse_mode="Markdown")
    except Exception as e:
        await update.message.reply_text(f"Error: {e}")


async def cmd_add_event(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Usage: /addevent <title> | <date> | <time>"""
    if not context.args:
        await update.message.reply_text(
            "Usage: /addevent <title> | <date> | <time>\n"
            "Example: /addevent Call with investor | 2025-04-05 | 14:00\n"
            "Time is optional (omit for all-day event)."
        )
        return
    raw = " ".join(context.args)
    parts = [p.strip() for p in raw.split("|")]
    if len(parts) < 2:
        await update.message.reply_text("Include at least a title and date separated by |")
        return
    title, date = parts[0], parts[1]
    start = f"{date}T{parts[2]}:00" if len(parts) >= 3 else date
    try:
        from google_calendar import create_event, is_connected, get_google_bot_calendar_id
        if not is_connected():
            await update.message.reply_text("Not connected. Run /connectcalendar first.")
            return
        if not get_google_bot_calendar_id():
            await update.message.reply_text("Run /setupcalendar first.")
            return
        event = create_event(title, start)
        if event:
            await update.message.reply_text(f"✓ Event added: *{title}* on {date}", parse_mode="Markdown")
        else:
            await update.message.reply_text("Failed to create event. Check the date format (YYYY-MM-DD).")
    except Exception as e:
        await update.message.reply_text(f"Error: {e}")


async def cmd_del_event(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not context.args:
        await update.message.reply_text("Usage: /delevent <event_id>")
        return
    event_id = context.args[0]
    try:
        from google_calendar import delete_event, is_connected
        if not is_connected():
            await update.message.reply_text("Not connected. Run /connectcalendar first.")
            return
        if delete_event(event_id):
            await update.message.reply_text("✓ Event deleted from bot calendar.")
        else:
            await update.message.reply_text("Event not found or not in bot calendar.")
    except Exception as e:
        await update.message.reply_text(f"Error: {e}")


async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not get_setting("chat_id"):
        set_setting("chat_id", str(update.effective_chat.id))

    await context.bot.send_chat_action(chat_id=update.effective_chat.id, action="typing")

    reply, new_tasks = chat(update.message.text)
    await update.message.reply_text(reply)

    if new_tasks:
        lines = []
        tasks_with_cal = []
        for t in new_tasks:
            deadline_str = f" — *{t['deadline']}*" if t.get("deadline") else ""
            hard_str     = " ⚠️" if t.get("hard_deadline") else ""
            lines.append(f"#{t['id']}{hard_str} {t['description']}{deadline_str}")
            # Auto-add every task to calendar
            cal_event_id = _try_add_to_calendar(t["id"], t["description"], t.get("deadline"))
            tasks_with_cal.append({**t, "cal_event_id": cal_event_id})

        cal_count = sum(1 for t in tasks_with_cal if t.get("cal_event_id"))
        cal_note  = f"\n📅 {cal_count} task(s) added to calendar." if cal_count else ""
        msg = "📋 *Tasks saved:*\n" + "\n".join(lines) + cal_note
        keyboard = _remove_calendar_keyboard(tasks_with_cal)
        await update.message.reply_text(msg, parse_mode="Markdown", reply_markup=keyboard)

    # Silently extract and store profile data
    try:
        data = extract_profile_data(update.message.text)
        for key, value in data.items():
            if value and isinstance(value, str):
                set_profile(key, value)
    except Exception:
        pass


def register_handlers(app):
    app.add_handler(CommandHandler("start",           cmd_start))
    app.add_handler(CommandHandler("profile",         cmd_profile))
    app.add_handler(CommandHandler("set",             cmd_set))
    app.add_handler(CommandHandler("delete",          cmd_delete))
    app.add_handler(CommandHandler("tasks",           cmd_tasks))
    app.add_handler(CommandHandler("task",            cmd_task))
    app.add_handler(CommandHandler("done",            cmd_done))
    app.add_handler(CommandHandler("deltask",         cmd_deltask))
    app.add_handler(CommandHandler("remind",          cmd_remind))
    app.add_handler(CommandHandler("goal",            cmd_goal))
    app.add_handler(CommandHandler("goals",           cmd_goals))
    app.add_handler(CommandHandler("goaldone",        cmd_goal_done))
    app.add_handler(CommandHandler("export",          cmd_export))
    app.add_handler(CommandHandler("checkin",         cmd_checkin))
    app.add_handler(CommandHandler("clear",           cmd_clear))
    app.add_handler(CommandHandler("id",              cmd_id))
    app.add_handler(CommandHandler("connectcalendar", cmd_connect_calendar))
    app.add_handler(CommandHandler("authcalendar",    cmd_auth_calendar))
    app.add_handler(CommandHandler("setupcalendar",   cmd_setup_calendar))
    app.add_handler(CommandHandler("calendar",        cmd_calendar))
    app.add_handler(CommandHandler("addevent",        cmd_add_event))
    app.add_handler(CommandHandler("delevent",        cmd_del_event))
    app.add_handler(CallbackQueryHandler(handle_remove_calendar, pattern=r"^rmcal_\d+$"))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_message))
