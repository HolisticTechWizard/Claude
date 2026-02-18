"""Scan Google Calendar for meeting attendees and record interactions."""

import logging
from datetime import datetime, timedelta, timezone
from typing import Callable, Optional

from crm.auth.google import get_calendar_service
from crm.config import SCAN_DAYS
from crm.database import db
from crm.processors.noise_filter import is_noise_sender
from crm.processors.contact_extractor import infer_name

logger = logging.getLogger(__name__)


def scan_calendar(progress_callback: Optional[Callable[[int], None]] = None) -> int:
    """
    Scan Google Calendar for events in the past SCAN_DAYS days.

    Returns number of events processed.
    """
    service = get_calendar_service()

    now = datetime.now(timezone.utc)
    time_min = (now - timedelta(days=SCAN_DAYS)).isoformat()
    time_max = now.isoformat()

    events_processed = 0
    page_token = None

    while True:
        kwargs: dict = {
            "calendarId": "primary",
            "timeMin": time_min,
            "timeMax": time_max,
            "singleEvents": True,
            "orderBy": "startTime",
            "maxResults": 250,
        }
        if page_token:
            kwargs["pageToken"] = page_token

        try:
            resp = service.events().list(**kwargs).execute()
        except Exception as exc:
            logger.error("Calendar API error: %s", exc)
            break

        for event in resp.get("items", []):
            _process_event(event)
            events_processed += 1
            if progress_callback:
                progress_callback(events_processed)

        page_token = resp.get("nextPageToken")
        if not page_token:
            break

    return events_processed


def _event_date(event: dict) -> Optional[str]:
    """Return ISO date string for an event (all-day or timed)."""
    start = event.get("start", {})
    dt = start.get("dateTime") or start.get("date")
    if not dt:
        return None
    return dt[:10]  # strip time portion if present


def _process_event(event: dict):
    attendees = event.get("attendees", [])
    if not attendees:
        return

    summary = (event.get("summary") or "(untitled meeting)")[:500]
    event_id = event.get("id", "")
    date_str = _event_date(event)
    if not date_str:
        return

    with db() as conn:
        for attendee in attendees:
            # Skip the calendar owner's own entry
            if attendee.get("self", False):
                continue

            # Skip room/resource bookings
            if attendee.get("resource", False):
                continue

            email = (attendee.get("email") or "").lower().strip()
            if not email or "@" not in email:
                continue

            if is_noise_sender(email):
                continue

            display_name = attendee.get("displayName", "")
            name = infer_name(email, display_name)

            # Upsert contact
            existing = conn.execute(
                "SELECT id, how_known FROM contacts WHERE email = ?", (email,)
            ).fetchone()

            if existing:
                contact_id = existing["id"]
                how = existing["how_known"] or ""
                if "meeting" not in how:
                    conn.execute(
                        "UPDATE contacts SET how_known = ?, updated_at = datetime('now') WHERE id = ?",
                        ("both" if how else "meeting", contact_id),
                    )
            else:
                conn.execute(
                    """
                    INSERT INTO contacts (email, name, how_known, first_seen, is_noise)
                    VALUES (?, ?, 'meeting', ?, 0)
                    """,
                    (email, name, date_str),
                )
                contact_id = conn.execute(
                    "SELECT id FROM contacts WHERE email = ?", (email,)
                ).fetchone()["id"]

            # Deduplicate by event_id
            exists = conn.execute(
                "SELECT id FROM interactions WHERE contact_id = ? AND event_id = ?",
                (contact_id, event_id),
            ).fetchone()
            if exists:
                continue

            conn.execute(
                """
                INSERT INTO interactions (contact_id, type, subject, date, event_id, direction)
                VALUES (?, 'meeting', ?, ?, ?, 'meeting')
                """,
                (contact_id, summary, date_str, event_id),
            )

            conn.execute(
                """
                UPDATE contacts
                SET interaction_count = interaction_count + 1,
                    meeting_count     = meeting_count + 1,
                    last_interaction  = CASE
                        WHEN last_interaction IS NULL OR last_interaction < ? THEN ?
                        ELSE last_interaction
                    END,
                    first_seen = CASE
                        WHEN first_seen IS NULL OR first_seen > ? THEN ?
                        ELSE first_seen
                    END,
                    updated_at = datetime('now')
                WHERE id = ?
                """,
                (date_str, date_str, date_str, date_str, contact_id),
            )
