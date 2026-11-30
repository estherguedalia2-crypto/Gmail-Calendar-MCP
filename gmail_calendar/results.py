import base64
import binascii
from datetime import datetime, timedelta, timezone
import json

from .requests import ZONE


def bounded_text(value, limit):
    if type(value) is not str:
        raise ValueError("Expected a text field")
    return value[:limit]


def plain_text(payload, depth=0):
    if depth > 12 or payload.get("filename"):
        return ""
    if any(header.get("name", "").lower() == "content-disposition"
           and header.get("value", "").split(";", 1)[0].strip().lower() == "attachment"
           for header in payload.get("headers", [])):
        return ""
    if payload.get("mimeType") == "text/plain":
        encoded = payload.get("body", {}).get("data", "")
        try:
            return base64.b64decode(
                encoded + "=" * (-len(encoded) % 4), altchars=b"-_", validate=True,
            ).decode("utf-8", errors="replace")
        except (ValueError, binascii.Error):
            return ""
    if payload.get("mimeType", "").startswith("multipart/"):
        parts = (plain_text(part, depth + 1) for part in payload.get("parts", []))
        return "\n".join(filter(None, parts))
    return ""


def instant(value):
    parsed = datetime.fromisoformat(value)
    if parsed.tzinfo is None:
        raise ValueError
    return parsed.astimezone(timezone.utc)


def free_slots(action, result):
    params = json.loads(action["body"])
    start, end = instant(params["timeMin"]), instant(params["timeMax"])
    calendars = result["calendars"]
    if len(calendars) != 1:
        raise ValueError
    calendar = next(iter(calendars.values()))
    if calendar.get("errors"):
        raise ValueError
    busy = []
    for entry in calendar["busy"]:
        begins, ends = instant(entry["start"]), instant(entry["end"])
        if ends < begins:
            raise ValueError
        if begins < end and ends > start:
            busy.append((max(begins, start), min(ends, end)))
    minimum = timedelta(minutes=action["context"]["durationMinutes"])
    windows = []
    cursor = start
    for begins, ends in sorted(busy) + [(end, end)]:
        if begins - cursor >= minimum:
            windows.append({
                "start": cursor.astimezone(ZONE).isoformat(),
                "end": begins.astimezone(ZONE).isoformat(),
            })
        cursor = max(cursor, ends)
    return {"free_windows": windows}


def private_result(action, result):
    tool = action["tool"]
    if tool == "read_email":
        payload = result["payload"]
        headers = [
            {"name": item["name"], "value": bounded_text(item["value"], 2048)}
            for item in payload.get("headers", [])
            if item.get("name", "").lower() in {"from", "to", "subject", "date"}
        ][:20]
        return {"headers": headers, "plain_text": plain_text(payload)[:32000]}
    if tool == "search_emails":
        limit = action["context"]["maxResults"]
        message_ids = [item["id"] for item in result.get("messages", [])[:limit]]
        if any(type(value) is not str or not 1 <= len(value) <= 128 for value in message_ids):
            raise ValueError("Invalid message ID")
        return {"message_ids": message_ids,
                "more_results": bool(result.get("nextPageToken"))}
    if tool == "list_events":
        events = []
        for item in result.get("items", [])[:100]:
            event = {}
            if "summary" in item:
                event["summary"] = bounded_text(item["summary"], 300)
            for field in ("start", "end"):
                if field in item:
                    event[field] = {
                        key: bounded_text(item[field][key], 128)
                        for key in ("date", "dateTime", "timeZone") if key in item[field]
                    }
            events.append(event)
        return {"events": events,
                "more_results": bool(result.get("nextPageToken"))}
    if tool == "find_free_slots":
        return free_slots(action, result)
    if not isinstance(result.get("id"), str) or not result["id"]:
        raise ValueError
    return None
