"""Scan Gmail to discover contacts and record interactions."""

import logging
from datetime import datetime, timedelta
from email.utils import parsedate_to_datetime
from typing import Callable, Optional

from crm.auth.google import get_gmail_service, get_my_email
from crm.config import SCAN_DAYS, MAX_EMAILS_PER_SYNC
from crm.database import db
from crm.processors.noise_filter import is_noise_sender, parse_address_header
from crm.processors.contact_extractor import infer_name, extract_signature_info, decode_gmail_body

logger = logging.getLogger(__name__)


def scan_gmail(progress_callback: Optional[Callable[[int], None]] = None) -> int:
    """
    Scan Gmail for emails in the past SCAN_DAYS days.

    Returns number of messages processed.
    """
    service = get_gmail_service()
    my_email = get_my_email(service)

    since = (datetime.now() - timedelta(days=SCAN_DAYS)).strftime("%Y/%m/%d")
    query = f"after:{since}"

    emails_processed = 0
    page_token = None

    while emails_processed < MAX_EMAILS_PER_SYNC:
        kwargs: dict = {
            "userId": "me",
            "q": query,
            "maxResults": min(500, MAX_EMAILS_PER_SYNC - emails_processed),
        }
        if page_token:
            kwargs["pageToken"] = page_token

        try:
            resp = service.users().messages().list(**kwargs).execute()
        except Exception as exc:
            logger.error("Gmail list error: %s", exc)
            break

        messages = resp.get("messages", [])
        if not messages:
            break

        # Batch-fetch full message data
        batch_ids = [m["id"] for m in messages]
        for msg_id in batch_ids:
            if emails_processed >= MAX_EMAILS_PER_SYNC:
                break
            try:
                msg = (
                    service.users()
                    .messages()
                    .get(userId="me", id=msg_id, format="full")
                    .execute()
                )
                _process_message(msg, my_email)
                emails_processed += 1
                if progress_callback:
                    progress_callback(emails_processed)
            except Exception as exc:
                logger.warning("Failed to process message %s: %s", msg_id, exc)

        page_token = resp.get("nextPageToken")
        if not page_token:
            break

    return emails_processed


def _headers_dict(raw_headers: list) -> dict:
    """Flatten Gmail header list to a lowercase-keyed dict."""
    return {h["name"].lower(): h["value"] for h in raw_headers}


def _parse_date(headers: dict, internal_ms: str) -> str:
    """Return ISO date string from message headers or internal timestamp."""
    raw = headers.get("date", "")
    if raw:
        try:
            return parsedate_to_datetime(raw).date().isoformat()
        except Exception:
            pass
    ts = int(internal_ms or "0") / 1000
    return datetime.utcfromtimestamp(ts).date().isoformat()


def _process_message(msg: dict, my_email: str):
    payload = msg.get("payload", {})
    raw_headers = payload.get("headers", [])
    headers = _headers_dict(raw_headers)

    date_str = _parse_date(headers, msg.get("internalDate", "0"))
    thread_id = msg.get("threadId", "")
    subject = headers.get("subject", "(no subject)")[:500]

    from_addr = parse_address_header(headers.get("from", ""))
    to_addr = parse_address_header(headers.get("to", ""))
    cc_addr = parse_address_header(headers.get("cc", ""))

    if not from_addr:
        return

    sender_email = from_addr[0][1]
    is_sent = sender_email == my_email

    # Who are the "other" people in this email?
    if is_sent:
        others = to_addr + cc_addr
        direction = "email_sent"
    else:
        others = from_addr
        direction = "email_received"

    # Extract signature info for received emails (best-effort, limited to avoid latency)
    sig_info: dict = {}
    if not is_sent and not is_noise_sender(sender_email, headers):
        body = decode_gmail_body(payload)
        if body:
            sig_info = extract_signature_info(body)

    with db() as conn:
        for display_name, email in others:
            if email == my_email:
                continue

            if is_noise_sender(email, headers):
                # Record as noise so we never prompt the user about this address
                conn.execute(
                    "INSERT INTO contacts (email, name, is_noise) VALUES (?, ?, 1) "
                    "ON CONFLICT(email) DO UPDATE SET is_noise = 1",
                    (email, display_name or ""),
                )
                continue

            _upsert_contact(conn, email, display_name, sig_info, date_str)
            row = conn.execute(
                "SELECT id FROM contacts WHERE email = ?", (email,)
            ).fetchone()
            if row:
                _record_interaction(
                    conn, row["id"], direction, subject, date_str, thread_id
                )


def _upsert_contact(conn, email: str, display_name: str, sig_info: dict, date_str: str):
    existing = conn.execute(
        "SELECT id, name, company, role, how_known FROM contacts WHERE email = ?",
        (email,),
    ).fetchone()

    if existing:
        # Only fill in blank fields – never overwrite existing data
        sets, vals = [], []
        if not existing["name"] and display_name:
            sets.append("name = ?")
            vals.append(infer_name(email, display_name))
        if not existing["company"] and sig_info.get("company"):
            sets.append("company = ?")
            vals.append(sig_info["company"])
        if not existing["role"] and sig_info.get("role"):
            sets.append("role = ?")
            vals.append(sig_info["role"])

        how = existing["how_known"] or ""
        if "email" not in how:
            new_how = "both" if how else "email"
            sets.append("how_known = ?")
            vals.append(new_how)

        if sets:
            sets.append("updated_at = datetime('now')")
            vals.append(email)
            conn.execute(
                f"UPDATE contacts SET {', '.join(sets)} WHERE email = ?", vals
            )
    else:
        conn.execute(
            """
            INSERT INTO contacts
                (email, name, company, role, how_known, first_seen, is_noise)
            VALUES (?, ?, ?, ?, 'email', ?, 0)
            """,
            (
                email,
                infer_name(email, display_name),
                sig_info.get("company"),
                sig_info.get("role"),
                date_str,
            ),
        )


def _record_interaction(
    conn, contact_id: int, itype: str, subject: str, date: str, thread_id: str
):
    # Deduplicate by thread + direction
    exists = conn.execute(
        "SELECT id FROM interactions WHERE contact_id = ? AND thread_id = ? AND type = ?",
        (contact_id, thread_id, itype),
    ).fetchone()
    if exists:
        return

    conn.execute(
        """
        INSERT INTO interactions (contact_id, type, subject, date, thread_id, direction)
        VALUES (?, ?, ?, ?, ?, ?)
        """,
        (contact_id, itype, subject, date, thread_id, itype),
    )

    conn.execute(
        """
        UPDATE contacts
        SET interaction_count = interaction_count + 1,
            email_count       = email_count + 1,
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
        (date, date, date, date, contact_id),
    )
