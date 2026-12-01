import re
from datetime import date as calendar_date
from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo

ZONE = ZoneInfo("Asia/Jerusalem")
GMAIL = "https://gmail.googleapis.com/gmail/v1/users/me"
CALENDAR = "https://www.googleapis.com/calendar/v3"
WRITE_LABEL_LIMIT = 300
WRITE_TEXT_LIMIT = 16_000


def string(value, limit, *, empty=False):
    if (type(value) is not str or len(value) > limit
            or (not empty and not value.strip()) or "\x00" in value):
        raise ValueError
    value.encode("utf-8")
    return value


def integer(value, low, high):
    if type(value) is not int or not low <= value <= high:
        raise ValueError
    return value


def local_datetime(value):
    value = string(value, 40)
    if not re.fullmatch(
        r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:Z|[+-]\d{2}:\d{2})", value
    ):
        raise ValueError
    parsed = datetime.fromisoformat(value)
    local = parsed.astimezone(ZONE)
    if local.replace(tzinfo=None) != parsed.replace(tzinfo=None):
        raise ValueError
    return local


def midnight(day):
    return datetime.combine(day, time.min, ZONE)


def search_emails(query, max_results):
    return "GET", GMAIL + "/messages", {
        "q": string(query, 1000), "maxResults": integer(max_results, 1, 100),
        "fields": "messages(id),nextPageToken",
    }


def read_email(message_id):
    if not re.fullmatch(r"[A-Za-z0-9_-]+", string(message_id, 128)):
        raise ValueError
    return "GET", GMAIL + "/messages/" + message_id, {
        "format": "full", "fields": "id,payload",
    }


def create_draft(to, subject, body):
    if not re.fullmatch(
        r"[A-Za-z0-9.!#$%&'*+/=?^_`{|}~-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+",
        string(to, 254),
    ):
        raise ValueError
    subject = string(subject, WRITE_LABEL_LIMIT)
    if any(ord(char) < 32 or ord(char) == 127 for char in subject):
        raise ValueError
    return "POST", GMAIL + "/drafts?fields=id", {
        "to": to, "subject": subject, "body": string(body, WRITE_TEXT_LIMIT, empty=True),
    }


def list_events(days_ahead):
    return list_events_at(days_ahead, datetime.now(ZONE).replace(microsecond=0))


def list_events_at(days_ahead, now):
    days = integer(days_ahead, 1, 31)
    return "GET", CALENDAR + "/calendars/primary/events", {
        "timeMin": now.isoformat(), "timeMax": (now + timedelta(days=days)).isoformat(),
        "timeZone": ZONE.key, "singleEvents": "true", "orderBy": "startTime",
        "maxResults": 100, "fields": "nextPageToken,items(summary,start,end)",
    }


def find_free_slots(date, duration_minutes):
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", string(date, 10)):
        raise ValueError
    day = calendar_date.fromisoformat(date)
    return "POST", CALENDAR + "/freeBusy", {
        "timeMin": midnight(day).isoformat(),
        "timeMax": midnight(day + timedelta(days=1)).isoformat(),
        "timeZone": ZONE.key, "items": [{"id": "primary"}],
        "durationMinutes": integer(duration_minutes, 1, 1440),
    }


def create_event(title, start, end, description):
    begins, ends = local_datetime(start), local_datetime(end)
    if ends.timestamp() <= begins.timestamp():
        raise ValueError
    return "POST", CALENDAR + "/calendars/primary/events?sendUpdates=none&fields=id", {
        "summary": string(title, WRITE_LABEL_LIMIT),
        "start": {"dateTime": begins.isoformat(), "timeZone": ZONE.key},
        "end": {"dateTime": ends.isoformat(), "timeZone": ZONE.key},
        "description": string(description, WRITE_TEXT_LIMIT, empty=True),
    }


BUILDERS = {func.__name__: func for func in (
    search_emails, read_email, create_draft, list_events, find_free_slots, create_event,
)}
