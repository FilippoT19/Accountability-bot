# Accountability Bot

A Telegram bot that keeps you accountable through your day — not just reminders, but actual check-ins powered by Claude.

Running 24/7 for personal use at ~€1–3/month.

---

## How it works

The bot checks in 4x/day and runs a weekly review. It knows my goals and active tasks, extracts new tasks from conversation automatically, and adapts its tone based on my profile. Direct, urgent, and near-term focused — not a journaling app.

## Tech stack
- Python + python-telegram-bot
- Claude Haiku (Anthropic API)
- APScheduler for timed check-ins
- SQLite for task and profile storage
- Railway for 24/7 deployment

---

## Commands

| Command | What it does |
|---|---|
| `/start` | Initialize the bot |
| `/profile` | View stored profile |
| `/set <key> <value>` | Set a profile field |
| `/delete <key>` | Remove a profile field |
| `/tasks` | View open tasks |
| `/task <description> \| <deadline>` | Add a task manually |
| `/done <id>` | Mark a task complete |
| `/deltask <id>` | Delete a task |
| `/checkin` | Trigger a manual check-in |
| `/clear` | Clear conversation history |
| `/id` | Show chat ID |

---

## Check-in schedule (CET)

| Time | Type |
|---|---|
| 08:00 daily | Morning briefing |
| 13:00 daily | Midday nudge |
| 17:00 daily | Afternoon check-in |
| 21:00 daily | Evening wrap-up |
| Sunday 20:00 | Weekly review |
