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
        "/id — your chat ID"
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
        lines.append(f"#{t['id']} {t['description']}{deadline}")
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


async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not get_setting("chat_id"):
        set_setting("chat_id", str(update.effective_chat.id))

    await context.bot.send_chat_action(chat_id=update.effective_chat.id, action="typing")

    reply, new_tasks = chat(update.message.text)
    await update.message.reply_text(reply)

    # Confirm any tasks that were auto-extracted
    if new_tasks:
        lines = []
        for t in new_tasks:
            deadline_str = f" — *{t['deadline']}*" if t.get("deadline") else ""
            lines.append(f"#{t['id']} {t['description']}{deadline_str}")
        task_msg = "📋 *Tasks saved:*\n" + "\n".join(lines)
        await update.message.reply_text(task_msg, parse_mode="Markdown")

    # Silently extract and store profile data
    try:
        data = extract_profile_data(update.message.text)
        for key, value in data.items():
            if value and isinstance(value, str):
                set_profile(key, value)
    except Exception:
        pass


def register_handlers(app):
    app.add_handler(CommandHandler("start",   cmd_start))
    app.add_handler(CommandHandler("profile", cmd_profile))
    app.add_handler(CommandHandler("set",     cmd_set))
    app.add_handler(CommandHandler("delete",  cmd_delete))
    app.add_handler(CommandHandler("tasks",   cmd_tasks))
    app.add_handler(CommandHandler("task",    cmd_task))
    app.add_handler(CommandHandler("done",    cmd_done))
    app.add_handler(CommandHandler("deltask", cmd_deltask))
    app.add_handler(CommandHandler("checkin", cmd_checkin))
    app.add_handler(CommandHandler("clear",   cmd_clear))
    app.add_handler(CommandHandler("id",      cmd_id))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_message))
