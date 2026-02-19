"""Fetch Google Calendar events for a given day."""
from datetime import datetime, timedelta, timezone
from typing import Any

from googleapiclient.discovery import build

from src.google_auth import get_google_credentials
from src.config import LOOKBACK_DAYS


def _day_bounds(days_ago: int = 1) -> tuple[str, str]:
    """Return RFC3339 start/end strings for midnight-to-midnight of N days ago."""
    today = datetime.now(tz=timezone.utc).replace(
        hour=0, minute=0, second=0, microsecond=0
    )
    target = today - timedelta(days=days_ago)
    start = target.isoformat()
    end = (target + timedelta(days=1)).isoformat()
    return start, end


def fetch_calendar_events(days_ago: int = LOOKBACK_DAYS) -> list[dict[str, Any]]:
    """Return a list of calendar event dicts for the target day."""
    creds = get_google_credentials()
    service = build("calendar", "v3", credentials=creds)

    time_min, time_max = _day_bounds(days_ago)

    calendars_result = service.calendarList().list().execute()
    calendar_ids = [
        cal["id"] for cal in calendars_result.get("items", [])
        if cal.get("selected", True)
    ]

    events: list[dict[str, Any]] = []
    for cal_id in calendar_ids:
        result = (
            service.events()
            .list(
                calendarId=cal_id,
                timeMin=time_min,
                timeMax=time_max,
                singleEvents=True,
                orderBy="startTime",
            )
            .execute()
        )
        for item in result.get("items", []):
            start_raw = item.get("start", {})
            end_raw = item.get("end", {})
            events.append(
                {
                    "title": item.get("summary", "(No title)"),
                    "start": start_raw.get("dateTime") or start_raw.get("date", ""),
                    "end": end_raw.get("dateTime") or end_raw.get("date", ""),
                    "description": item.get("description", ""),
                    "attendees": [
                        a.get("email", "") for a in item.get("attendees", [])
                    ],
                    "location": item.get("location", ""),
                    "status": item.get("status", ""),
                }
            )

    events.sort(key=lambda e: e["start"])
    return events
