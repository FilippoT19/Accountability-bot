import asyncio
import logging
import pytz
from telegram.ext import ApplicationBuilder
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger

from config import TELEGRAM_BOT_TOKEN, TIMEZONE, SCHEDULE
from memory import init_db, get_setting
from handlers import register_handlers
from claude_client import generate_check_in

logging.basicConfig(
    format="%(asctime)s [%(levelname)s] %(message)s",
    level=logging.INFO
)
logger = logging.getLogger(__name__)
tz = pytz.timezone(TIMEZONE)


async def send_check_in(bot, check_in_type: str):
    chat_id = get_setting("chat_id")
    if not chat_id:
        logger.warning(f"No chat_id — skipping {check_in_type}. Send /start to the bot first.")
        return
    try:
        message = generate_check_in(check_in_type)
        await bot.send_message(chat_id=chat_id, text=message)
        logger.info(f"Sent {check_in_type} check-in.")
    except Exception as e:
        logger.error(f"Failed to send {check_in_type}: {e}")


def setup_scheduler(scheduler, bot):
    for name in ["morning", "midday", "afternoon", "evening"]:
        s = SCHEDULE[name]
        scheduler.add_job(
            send_check_in,
            CronTrigger(hour=s["hour"], minute=s["minute"], timezone=tz),
            args=[bot, name],
            id=name,
            replace_existing=True,
        )
    w = SCHEDULE["weekly"]
    scheduler.add_job(
        send_check_in,
        CronTrigger(day_of_week=w["day_of_week"], hour=w["hour"], minute=w["minute"], timezone=tz),
        args=[bot, "weekly"],
        id="weekly",
        replace_existing=True,
    )
    logger.info("Scheduler ready: 08:00 / 13:00 / 17:00 / 21:00 daily, Sunday 20:00 weekly (CET)")


async def main():
    init_db()

    app = ApplicationBuilder().token(TELEGRAM_BOT_TOKEN).build()
    register_handlers(app)

    scheduler = AsyncIOScheduler()
    setup_scheduler(scheduler, app.bot)
    scheduler.start()

    logger.info("Bot starting...")
    await app.initialize()
    await app.start()
    await app.updater.start_polling(drop_pending_updates=True)

    try:
        await asyncio.Event().wait()
    finally:
        scheduler.shutdown()
        await app.updater.stop()
        await app.stop()
        await app.shutdown()


if __name__ == "__main__":
    asyncio.run(main())
