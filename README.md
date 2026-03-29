# Accountability Bot

A Telegram bot powered by Claude that proactively keeps you accountable to your goals.
Checks in 4x/day + weekly review. Learns your profile and tracks tasks through conversation.

Free to run: ~€1–3/month on Railway + Claude API.

---

## Setup

### 1. Create your Telegram bot
- Message `@BotFather` on Telegram
- Send `/newbot` → follow prompts → copy the token

### 2. Get your Anthropic API key
- Go to console.anthropic.com → API Keys → Create key
- Buy at least $5 in credits on the Billing page

### 3. Configure environment variables

```bash
cp .env.example .env
```

Open `.env` and fill in your values:

```
TELEGRAM_BOT_TOKEN=your_token_here
ANTHROPIC_API_KEY=sk-ant-your_key_here
USER_NAME=YourName
```

> ⚠️ Never commit `.env` to Git. It's already in `.gitignore`.

### 4. Run locally

```bash
python3 -m venv venv
source venv/bin/activate        # Mac/Linux
pip install -r requirements.txt
python main.py
```

Message your bot `/start` on Telegram to register your chat ID.

### 5. Deploy to Railway (runs 24/7, free tier)

```bash
git init && git add . && git commit -m "init"
# push to your GitHub repo, then:
```

1. Go to railway.app → New Project → Deploy from GitHub
2. Add environment variables in the Railway dashboard (Variables tab):
   - `TELEGRAM_BOT_TOKEN`
   - `ANTHROPIC_API_KEY`
   - `USER_NAME`
3. Deploy — message `/start` to your bot once to register your chat ID

---

## Commands

| Command | What it does |
|---|---|
| `/start` | Initialize the bot |
| `/profile` | View your stored profile |
| `/set <key> <value>` | Set a profile field |
| `/delete <key>` | Remove a profile field |
| `/tasks` | View open tasks |
| `/task <description> \| <deadline>` | Add a task manually |
| `/done <id>` | Mark a task complete |
| `/deltask <id>` | Delete a task |
| `/checkin` | Trigger a check-in now |
| `/clear` | Clear conversation history |
| `/id` | Show your chat ID |

---

## Check-in schedule (CET)

| Time | Type |
|---|---|
| 08:00 daily | Morning briefing |
| 13:00 daily | Midday nudge |
| 17:00 daily | Afternoon check-in |
| 21:00 daily | Evening wrap-up |
| Sunday 20:00 | Weekly review |

---

## Security note

Your `.env` file contains secret keys and is excluded from Git via `.gitignore`.
Never paste your actual keys anywhere in the codebase.
On Railway, add keys through the Variables dashboard — they're stored encrypted.
