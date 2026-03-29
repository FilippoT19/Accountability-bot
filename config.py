import os
from dotenv import load_dotenv

load_dotenv()

TELEGRAM_BOT_TOKEN   = os.getenv("TELEGRAM_BOT_TOKEN", "")
ANTHROPIC_API_KEY    = os.getenv("ANTHROPIC_API_KEY", "")
USER_NAME            = os.getenv("USER_NAME", "User")
GOOGLE_CLIENT_ID     = os.getenv("GOOGLE_CLIENT_ID", "")
GOOGLE_CLIENT_SECRET = os.getenv("GOOGLE_CLIENT_SECRET", "")

TIMEZONE = "Europe/Rome"
DB_PATH  = "data/bot.db"

SCHEDULE = {
    "morning":   {"hour": 8,  "minute": 0},
    "midday":    {"hour": 13, "minute": 0},
    "afternoon": {"hour": 17, "minute": 0},
    "evening":   {"hour": 21, "minute": 0},
    "weekly":    {"day_of_week": "sun", "hour": 20, "minute": 0},
}
