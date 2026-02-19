"""Fetch Gmail messages (sent + received) for a given day."""
import base64
import email as email_lib
from datetime import datetime, timedelta, timezone
from typing import Any

from googleapiclient.discovery import build

from src.google_auth import get_google_credentials
from src.config import LOOKBACK_DAYS


def _gmail_date_query(days_ago: int = 1) -> tuple[str, str]:
    """Return Gmail 'after:' and 'before:' query date strings (YYYY/MM/DD)."""
    today = datetime.now(tz=timezone.utc).replace(
        hour=0, minute=0, second=0, microsecond=0
    )
    target = today - timedelta(days=days_ago)
    after = target.strftime("%Y/%m/%d")
    before = (target + timedelta(days=1)).strftime("%Y/%m/%d")
    return after, before


def _decode_payload(payload: dict) -> str:
    """Extract plain-text body from a Gmail message payload."""
    mime_type = payload.get("mimeType", "")
    body_data = payload.get("body", {}).get("data", "")

    if mime_type == "text/plain" and body_data:
        return base64.urlsafe_b64decode(body_data).decode("utf-8", errors="replace")

    for part in payload.get("parts", []):
        text = _decode_payload(part)
        if text:
            return text

    return ""


def _extract_header(headers: list[dict], name: str) -> str:
    for h in headers:
        if h["name"].lower() == name.lower():
            return h["value"]
    return ""


def _fetch_messages(service, query: str, max_results: int = 50) -> list[dict[str, Any]]:
    result = service.users().messages().list(
        userId="me", q=query, maxResults=max_results
    ).execute()
    message_refs = result.get("messages", [])
    messages = []
    for ref in message_refs:
        msg = service.users().messages().get(
            userId="me", id=ref["id"], format="full"
        ).execute()
        headers = msg.get("payload", {}).get("headers", [])
        body = _decode_payload(msg.get("payload", {}))
        # Truncate very long bodies
        if len(body) > 1000:
            body = body[:1000] + "… [truncated]"
        messages.append(
            {
                "subject": _extract_header(headers, "Subject"),
                "from": _extract_header(headers, "From"),
                "to": _extract_header(headers, "To"),
                "date": _extract_header(headers, "Date"),
                "snippet": msg.get("snippet", ""),
                "body": body,
            }
        )
    return messages


def fetch_emails(days_ago: int = LOOKBACK_DAYS) -> dict[str, list[dict[str, Any]]]:
    """Return {'received': [...], 'sent': [...]} for the target day."""
    creds = get_google_credentials()
    service = build("gmail", "v1", credentials=creds)

    after, before = _gmail_date_query(days_ago)
    date_filter = f"after:{after} before:{before}"

    received = _fetch_messages(service, f"in:inbox {date_filter}")
    sent = _fetch_messages(service, f"in:sent {date_filter}")

    return {"received": received, "sent": sent}
