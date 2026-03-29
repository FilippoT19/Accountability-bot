import logging
from telegram import Update
from telegram.ext import ContextTypes, CommandHandler, MessageHandler, filters
from memory import (
    set_setting, get_setting, set_profile, get_all_profile,
    delete_profile_key, clear_messages,
    add_task, get_open_tasks, get_all_tasks, complete_task, delete_task
)
from claude_client import chat, generate_check_in, extract_profile_data

logger = logging.getLogger(__name__)


async def cmd_start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    set_setting("chat_id", str(update.effective_chat.id))
    await update.message.reply_text(
        "Running.\n\n"
        "I check in at 08:00, 13:00, 17:00, 21:00 daily and Sunday 20:00 for the weekly review.\n\n"
        "Tell me about yourself — goals, projects, what you're working on. "
        "I'll remember it and track tasks automatically.\n\n"
        "Commands:\n"
        "/profile — your profile\n"
        "/set <key> <value> — set a profile field\n"
        "/delete <key> — remove a profile field\n"
        "/tasks — see open tasks\n"
        "/task <description> | <deadline> — add a task manually\n"
        "/done <id> — mark a task complete\n"
        "/deltask <id> — delete a task\n"
        "/checkin — trigger a check-in now\n"
        "/clear — wipe conversation history\n"
        "/id — your chat ID\n\n"
        "Google Calendar:\n"
        "/connectcalendar — connect your Google Calendar\n"
        "/setupcalendar — create the bot's dedicated calendar\n"
        "/calendar — see today's events\n"
        "/addevent <title> | <date> | <time> — add event to bot calendar\n"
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
        await update.message.reply_text("Usage: /set <key> <value>\nExample: /set goals Ship MVP by April")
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
        await update.message.reply_text("No open tasks. Tell me what you need to do.")
        return
    lines = []
    for t in tasks:
        deadline = f" — *{t['deadline']}*" if t.get("deadline") else ""
        progress = f" `{t['progress']}`" if t.get("progress") else ""
        lines.append(f"#{t['id']} {t['description']}{deadline}{progress}")
    await update.message.reply_text("*Open tasks:*\n" + "\n".join(lines), parse_mode="Markdown")


async def cmd_task(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Usage: /task Talk to 5 customers | by Monday"""
    if not context.args:
        await update.message.reply_text(
            "Usage: /task <description>\n"
            "Or with deadline: /task Talk to 5 customers | by Monday"
        )
        return
    raw = " ".join(context.args)
    if "|" in raw:
        parts = raw.split("|", 1)
        description = parts[0].strip()
        deadline = parts[1].strip()
    else:
        description = raw.strip()
        deadline = None

    task_id = add_task(description, deadline)
    deadline_str = f" — due *{deadline}*" if deadline else ""
    await update.message.reply_text(
        f"✓ Task #{task_id} added: {description}{deadline_str}", parse_mode="Markdown"
    )


async def cmd_done(update: Update, context: ContextTypes.DEFAULT_TYPE):
    args = context.args
    if not args or not args[0].isdigit():
        await update.message.reply_text("Usage: /done <task id>\nExample: /done 3")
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


# --- Google Calendar commands ---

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
            "Copy the full URL from your browser's address bar and send it here as:\n"
            "/authcalendar <paste the full URL>"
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
                "Google Calendar connected.\n\n"
                "Now run /setupcalendar to create the bot's dedicated calendar."
            )
        else:
            await update.message.reply_text(
                "Failed to exchange code. Try /connectcalendar again — the code expires quickly."
            )
    except Exception as e:
        await update.message.reply_text(f"Error: {e}")


async def cmd_setup_calendar(update: Update, context: ContextTypes.DEFAULT_TYPE):
    try:
        from google_calendar import setup_bot_calendar, is_connected
        if not is_connected():
            await update.message.reply_text("Not connected. Run /connectcalendar first.")
            return
        cal_id = setup_bot_calendar()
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
        await update.message.reply_text(f"Error reading calendar: {e}")


async def cmd_add_event(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """
    Usage: /addevent <title> | <date> | <time>
    Examples:
      /addevent Call with investor | 2025-04-05 | 14:00
      /addevent Review week | 2025-04-06
    """
    if not context.args:
        await update.message.reply_text(
            "Usage: /addevent <title> | <date> | <time>\n"
            "Example: /addevent Call with investor | 2025-04-05 | 14:00\n"
            "Date format: YYYY-MM-DD. Time is optional (creates all-day event if omitted)."
        )
        return
    raw = " ".join(context.args)
    parts = [p.strip() for p in raw.split("|")]

    if len(parts) < 2:
        await update.message.reply_text("Please include at least a title and a date separated by |")
        return

    title = parts[0]
    date  = parts[1]

    if len(parts) >= 3:
        time_str = parts[2]
        start = f"{date}T{time_str}:00"
    else:
        start = date  # all-day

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
            await update.message.reply_text("Failed to create event. Check the date format.")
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
        for t in new_tasks:
            deadline_str = f" — *{t['deadline']}*" if t.get("deadline") else ""
            lines.append(f"#{t['id']} {t['description']}{deadline_str}")
        await update.message.reply_text("📋 *Tasks saved:*\n" + "\n".join(lines), parse_mode="Markdown")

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
    app.add_handler(CommandHandler("checkin",         cmd_checkin))
    app.add_handler(CommandHandler("clear",           cmd_clear))
    app.add_handler(CommandHandler("id",              cmd_id))
    app.add_handler(CommandHandler("connectcalendar", cmd_connect_calendar))
    app.add_handler(CommandHandler("authcalendar",    cmd_auth_calendar))
    app.add_handler(CommandHandler("setupcalendar",   cmd_setup_calendar))
    app.add_handler(CommandHandler("calendar",        cmd_calendar))
    app.add_handler(CommandHandler("addevent",        cmd_add_event))
    app.add_handler(CommandHandler("delevent",        cmd_del_event))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_message))
