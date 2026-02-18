"""Create, snooze, complete, and query follow-up reminders."""

from datetime import date, timedelta
from crm.database import db


def add(contact_id: int, title: str, due_date: str | None = None) -> int:
    """Create a new pending reminder. Returns the new reminder id."""
    with db() as conn:
        cur = conn.execute(
            """
            INSERT INTO reminders (contact_id, title, due_date, status)
            VALUES (?, ?, ?, 'pending')
            """,
            (contact_id, title, due_date),
        )
        return cur.lastrowid


def snooze(reminder_id: int, days: int = 7):
    """Push a reminder's due date forward by `days` days."""
    until = (date.today() + timedelta(days=days)).isoformat()
    with db() as conn:
        conn.execute(
            """
            UPDATE reminders
            SET status = 'snoozed',
                snoozed_until = ?,
                updated_at = datetime('now')
            WHERE id = ?
            """,
            (until, reminder_id),
        )


def complete(reminder_id: int):
    """Mark a reminder as done."""
    with db() as conn:
        conn.execute(
            """
            UPDATE reminders
            SET status = 'done',
                updated_at = datetime('now')
            WHERE id = ?
            """,
            (reminder_id,),
        )


def reopen(reminder_id: int):
    """Re-open a completed or snoozed reminder."""
    with db() as conn:
        conn.execute(
            """
            UPDATE reminders
            SET status = 'pending',
                snoozed_until = NULL,
                updated_at = datetime('now')
            WHERE id = ?
            """,
            (reminder_id,),
        )


def delete(reminder_id: int):
    """Permanently delete a reminder."""
    with db() as conn:
        conn.execute("DELETE FROM reminders WHERE id = ?", (reminder_id,))


def get_due(include_snoozed_today: bool = True) -> list:
    """
    Return all pending reminders and any snoozed reminders whose
    snoozed_until date has arrived.
    """
    today = date.today().isoformat()
    with db() as conn:
        return conn.execute(
            """
            SELECT r.*,
                   c.name    AS contact_name,
                   c.email   AS contact_email,
                   c.company AS contact_company
            FROM reminders r
            JOIN contacts c ON c.id = r.contact_id
            WHERE r.status = 'pending'
               OR (r.status = 'snoozed' AND r.snoozed_until <= ?)
            ORDER BY
                r.due_date ASC,
                r.created_at ASC
            """,
            (today,),
        ).fetchall()


def get_all(include_done: bool = False) -> list:
    """Return all reminders (optionally including completed ones)."""
    with db() as conn:
        status_filter = "" if include_done else "WHERE r.status != 'done'"
        return conn.execute(
            f"""
            SELECT r.*,
                   c.name    AS contact_name,
                   c.email   AS contact_email,
                   c.company AS contact_company
            FROM reminders r
            JOIN contacts c ON c.id = r.contact_id
            {status_filter}
            ORDER BY
                CASE r.status
                    WHEN 'pending'  THEN 0
                    WHEN 'snoozed'  THEN 1
                    ELSE 2
                END,
                r.due_date ASC,
                r.created_at ASC
            """
        ).fetchall()


def get_for_contact(contact_id: int, include_done: bool = False) -> list:
    """Return reminders for a specific contact."""
    with db() as conn:
        status_filter = "" if include_done else "AND r.status != 'done'"
        return conn.execute(
            f"""
            SELECT r.*,
                   c.name    AS contact_name,
                   c.email   AS contact_email,
                   c.company AS contact_company
            FROM reminders r
            JOIN contacts c ON c.id = r.contact_id
            WHERE r.contact_id = ? {status_filter}
            ORDER BY r.due_date ASC, r.created_at ASC
            """,
            (contact_id,),
        ).fetchall()
