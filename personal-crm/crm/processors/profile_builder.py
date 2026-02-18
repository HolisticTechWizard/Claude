"""Aggregate interaction data to build a rich contact profile."""

from crm.database import db


def build_profile(contact_id: int) -> dict:
    """
    Return a fully-populated contact profile dict including
    interaction history, reminders, and Box documents.
    """
    with db() as conn:
        contact = conn.execute(
            "SELECT * FROM contacts WHERE id = ?", (contact_id,)
        ).fetchone()

        if not contact:
            return {}

        interactions = conn.execute(
            """
            SELECT type, subject, date, direction
            FROM interactions
            WHERE contact_id = ?
            ORDER BY date DESC
            LIMIT 50
            """,
            (contact_id,),
        ).fetchall()

        reminders = conn.execute(
            """
            SELECT id, title, due_date, status, snoozed_until
            FROM reminders
            WHERE contact_id = ? AND status != 'done'
            ORDER BY due_date ASC NULLS LAST
            """,
            (contact_id,),
        ).fetchall()

        documents = conn.execute(
            """
            SELECT name, url, file_type, relevance_score
            FROM box_documents
            WHERE contact_id = ?
            ORDER BY relevance_score DESC
            LIMIT 10
            """,
            (contact_id,),
        ).fetchall()

        # Compute a brief interaction summary
        email_subjects = [
            i["subject"]
            for i in interactions
            if i["type"] in ("email_sent", "email_received") and i["subject"]
        ][:5]

        meeting_subjects = [
            i["subject"] for i in interactions if i["type"] == "meeting" and i["subject"]
        ][:5]

        return {
            "contact": dict(contact),
            "interactions": [dict(i) for i in interactions],
            "recent_emails": email_subjects,
            "recent_meetings": meeting_subjects,
            "reminders": [dict(r) for r in reminders],
            "documents": [dict(d) for d in documents],
        }


def get_interaction_summary(contact_id: int, limit: int = 5) -> list[str]:
    """Return the most recent interaction subjects for a contact."""
    with db() as conn:
        rows = conn.execute(
            """
            SELECT subject, date, type
            FROM interactions
            WHERE contact_id = ?
            ORDER BY date DESC
            LIMIT ?
            """,
            (contact_id, limit),
        ).fetchall()
        return [f"[{r['date']}] {r['subject'] or r['type']}" for r in rows]
