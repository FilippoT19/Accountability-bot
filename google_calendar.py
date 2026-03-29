"""
Google Calendar integration.

Permissions:
- READ:  all calendars (personal + bot)
- WRITE/DELETE: bot calendar only

OAuth flow (one-time setup):
1. User sends /connectcalendar
2. Bot sends an auth URL
3. User opens URL, authorises, gets redirected to http://localhost/?code=XXX (page won't load — that's fine)
4. User copies the full redirect URL (or just the code part) and sends it back as /authcalendar <code>
5. Bot stores tokens in the DB — done
"""

import json
from datetime import datetime, timedelta
import pytz

from google.oauth2.credentials import Credentials
from google.auth.transport.requests import Request
from google_auth_oauthlib.flow import Flow
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError

from config import GOOGLE_CLIENT_ID, GOOGLE_CLIENT_SECRET, TIMEZONE
from memory import save_google_token, get_google_token, save_google_bot_calendar_id, get_google_bot_calendar_id

SCOPES = [
    "https://www.googleapis.com/auth/calendar",
]

REDIRECT_URI = "http://localhost"

_pending_flow = None  # holds the Flow object between /connectcalendar and /authcalendar


def _client_config():
    return {
        "installed": {
            "client_id": GOOGLE_CLIENT_ID,
            "client_secret": GOOGLE_CLIENT_SECRET,
            "redirect_uris": [REDIRECT_URI],
            "auth_uri": "https://accounts.google.com/o/oauth2/auth",
            "token_uri": "https://oauth2.googleapis.com/token",
        }
    }


def get_auth_url() -> str:
    global _pending_flow
    _pending_flow = Flow.from_client_config(
        _client_config(),
        scopes=SCOPES,
        redirect_uri=REDIRECT_URI,
    )
    auth_url, _ = _pending_flow.authorization_url(
        prompt="consent",
        access_type="offline",
    )
    return auth_url


def exchange_code(code_or_url: str) -> bool:
    """Exchange the auth code (or full redirect URL) for tokens. Returns True on success."""
    global _pending_flow
    if not _pending_flow:
        return False

    # Accept either the full redirect URL or just the code
    code = code_or_url.strip()
    if code.startswith("http"):
        from urllib.parse import urlparse, parse_qs
        parsed = urlparse(code)
        params = parse_qs(parsed.query)
        code = params.get("code", [None])[0]
        if not code:
            return False

    try:
        _pending_flow.fetch_token(code=code)
        creds = _pending_flow.credentials
        save_google_token(creds.to_json())
        _pending_flow = None
        return True
    except Exception:
        return False


def _get_credentials() -> Credentials | None:
    token_json = get_google_token()
    if not token_json:
        return None
    creds = Credentials.from_authorized_user_info(json.loads(token_json), SCOPES)
    if creds.expired and creds.refresh_token:
        try:
            creds.refresh(Request())
            save_google_token(creds.to_json())
        except Exception:
            return None
    return creds if creds.valid else None


def is_connected() -> bool:
    return _get_credentials() is not None


def _service():
    creds = _get_credentials()
    if not creds:
        raise RuntimeError("Google Calendar not connected. Use /connectcalendar first.")
    return build("calendar", "v3", credentials=creds)


# --- Calendar setup ---

def setup_bot_calendar(name: str = "Accountability Bot") -> str:
    """Create the bot's dedicated calendar. Returns calendar ID."""
    svc = _service()
    existing_id = get_google_bot_calendar_id()
    if existing_id:
        # Verify it still exists
        try:
            svc.calendars().get(calendarId=existing_id).execute()
            return existing_id
        except HttpError:
            pass  # Calendar was deleted — recreate

    calendar = svc.calendars().insert(body={"summary": name, "timeZone": TIMEZONE}).execute()
    cal_id = calendar["id"]
    save_google_bot_calendar_id(cal_id)
    return cal_id


# --- Reading calendars ---

def get_todays_events() -> list[dict]:
    """Read events from ALL calendars for today."""
    svc = _service()
    tz = pytz.timezone(TIMEZONE)
    now = datetime.now(tz)
    start = now.replace(hour=0, minute=0, second=0, microsecond=0).isoformat()
    end   = now.replace(hour=23, minute=59, second=59, microsecond=0).isoformat()

    try:
        calendars = svc.calendarList().list().execute().get("items", [])
    except HttpError:
        return []

    events = []
    for cal in calendars:
        try:
            result = svc.events().list(
                calendarId=cal["id"],
                timeMin=start,
                timeMax=end,
                singleEvents=True,
                orderBy="startTime",
            ).execute()
            for e in result.get("items", []):
                start_time = e.get("start", {}).get("dateTime") or e.get("start", {}).get("date", "")
                end_time   = e.get("end",   {}).get("dateTime") or e.get("end",   {}).get("date", "")
                events.append({
                    "title":    e.get("summary", "(no title)"),
                    "start":    start_time,
                    "end":      end_time,
                    "calendar": cal.get("summary", ""),
                    "calendar_id": cal["id"],
                    "event_id": e["id"],
                    "is_bot_cal": cal["id"] == get_google_bot_calendar_id(),
                })
        except HttpError:
            continue

    events.sort(key=lambda x: x["start"])
    return events


def get_upcoming_events(days: int = 7) -> list[dict]:
    """Read events from ALL calendars for the next N days."""
    svc = _service()
    tz = pytz.timezone(TIMEZONE)
    now = datetime.now(tz)
    end = now + timedelta(days=days)

    try:
        calendars = svc.calendarList().list().execute().get("items", [])
    except HttpError:
        return []

    events = []
    for cal in calendars:
        try:
            result = svc.events().list(
                calendarId=cal["id"],
                timeMin=now.isoformat(),
                timeMax=end.isoformat(),
                singleEvents=True,
                orderBy="startTime",
            ).execute()
            for e in result.get("items", []):
                start_time = e.get("start", {}).get("dateTime") or e.get("start", {}).get("date", "")
                end_time   = e.get("end",   {}).get("dateTime") or e.get("end",   {}).get("date", "")
                events.append({
                    "title":    e.get("summary", "(no title)"),
                    "start":    start_time,
                    "end":      end_time,
                    "calendar": cal.get("summary", ""),
                    "calendar_id": cal["id"],
                    "event_id": e["id"],
                    "is_bot_cal": cal["id"] == get_google_bot_calendar_id(),
                })
        except HttpError:
            continue

    events.sort(key=lambda x: x["start"])
    return events


# --- Writing to bot calendar only ---

def create_event(title: str, start: str, end: str = None, description: str = "") -> dict | None:
    """
    Create an event in the bot's calendar.
    start/end: ISO 8601 string or 'YYYY-MM-DD' for all-day events.
    If end is None, defaults to 1 hour after start (or same day for all-day).
    """
    bot_cal_id = get_google_bot_calendar_id()
    if not bot_cal_id:
        raise RuntimeError("Bot calendar not set up. Use /setupcalendar first.")

    svc = _service()

    # Detect all-day vs timed event
    is_all_day = len(start) == 10  # 'YYYY-MM-DD'
    if is_all_day:
        if not end:
            end = start
        body = {
            "summary": title,
            "description": description,
            "start": {"date": start},
            "end":   {"date": end},
        }
    else:
        if not end:
            # Default: 1 hour after start
            dt = datetime.fromisoformat(start)
            end = (dt + timedelta(hours=1)).isoformat()
        body = {
            "summary": title,
            "description": description,
            "start": {"dateTime": start, "timeZone": TIMEZONE},
            "end":   {"dateTime": end,   "timeZone": TIMEZONE},
        }

    try:
        event = svc.events().insert(calendarId=bot_cal_id, body=body).execute()
        return {"id": event["id"], "title": title, "start": start, "end": end}
    except HttpError:
        return None


def delete_event(event_id: str) -> bool:
    """Delete an event from the bot's calendar only."""
    bot_cal_id = get_google_bot_calendar_id()
    if not bot_cal_id:
        return False
    svc = _service()
    try:
        svc.events().delete(calendarId=bot_cal_id, eventId=event_id).execute()
        return True
    except HttpError:
        return False


def format_events_for_display(events: list[dict]) -> str:
    """Format event list for Telegram message."""
    if not events:
        return "No events."
    lines = []
    for e in events:
        start = e["start"]
        # Format time nicely
        if "T" in start:
            try:
                dt = datetime.fromisoformat(start)
                time_str = dt.strftime("%H:%M")
            except Exception:
                time_str = start
        else:
            time_str = "all day"
        bot_marker = " 🤖" if e.get("is_bot_cal") else ""
        lines.append(f"{time_str} — {e['title']}{bot_marker} ({e['calendar']})")
    return "\n".join(lines)


def format_events_for_context(events: list[dict]) -> str:
    """Format event list for Claude system prompt context."""
    if not events:
        return "No upcoming events."
    lines = []
    for e in events:
        start = e["start"]
        if "T" in start:
            try:
                dt = datetime.fromisoformat(start)
                time_str = dt.strftime("%a %d %b %H:%M")
            except Exception:
                time_str = start
        else:
            time_str = start
        lines.append(f"- {time_str}: {e['title']} [{e['calendar']}]")
    return "\n".join(lines)


def add_task_to_calendar(task_id: int, description: str, deadline: str) -> dict | None:
    """
    Smartly add a task to the bot calendar based on the deadline string.
    - Deadline with time (e.g. '2025-04-07 14:00' or 'Monday 2pm') → timed event
    - Deadline with date only → all-day event on that date
    - Vague deadline ('this week', 'by Monday') → try to resolve to a date via Claude, else skip
    Returns the created event dict or None if not added.
    """
    if not is_connected() or not get_google_bot_calendar_id():
        return None

    import json
    import anthropic
    from config import ANTHROPIC_API_KEY, TIMEZONE as TZ

    now = datetime.now(pytz.timezone(TZ))
    today = now.strftime("%Y-%m-%d")

    # Ask Claude to parse the deadline into a structured date/time
    _client = anthropic.Anthropic(api_key=ANTHROPIC_API_KEY)
    response = _client.messages.create(
        model="claude-haiku-4-5-20251001",
        max_tokens=100,
        system=(
            f"Today is {today}. Parse the deadline string into a structured date. "
            "Return ONLY raw JSON: {\"date\": \"YYYY-MM-DD\", \"time\": \"HH:MM\" or null, \"skip\": false}. "
            "If the deadline is too vague to pin to a specific date, return {\"skip\": true}. "
            "No markdown, no preamble."
        ),
        messages=[{"role": "user", "content": f"Deadline: {deadline}"}],
    )
    text = response.content[0].text.strip()
    try:
        parsed = json.loads(text)
        if parsed.get("skip"):
            return None
        date = parsed.get("date")
        time = parsed.get("time")
        if not date:
            return None
        if time:
            start = f"{date}T{time}:00"
        else:
            start = date
        return create_event(
            title=description,
            start=start,
            description=f"Task #{task_id} — added by accountability bot",
        )
    except Exception:
        return None
