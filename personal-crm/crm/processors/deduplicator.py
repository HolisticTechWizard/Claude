"""Detect duplicate contacts and merge them."""

import logging
from crm.database import db
from crm.embeddings.embedder import from_bytes, cosine_sim

logger = logging.getLogger(__name__)


def _fuzzy_ratio(a: str, b: str) -> float:
    """Return 0–1 similarity using rapidfuzz if available, otherwise simple fallback."""
    try:
        from rapidfuzz import fuzz
        return fuzz.token_sort_ratio(a.lower(), b.lower()) / 100.0
    except ImportError:
        # Simple character overlap fallback
        a, b = a.lower(), b.lower()
        if not a or not b:
            return 0.0
        common = sum(1 for c in set(a) if c in b)
        return common / max(len(set(a)), len(set(b)))


def find_duplicates(min_score: float = 0.5) -> list[dict]:
    """
    Scan all active contacts for likely duplicates.

    Similarity is based on:
      - Name fuzzy match   (up to 40 pts)
      - Company match      (up to 20 pts)
      - Email local-part   (up to 20 pts)
      - Embedding cosine   (up to 20 pts)

    Returns a list of suggestion dicts; also persists new ones to DB.
    """
    with db() as conn:
        contacts = conn.execute(
            """
            SELECT id, email, name, company
            FROM contacts
            WHERE is_noise = 0 AND merged_into IS NULL
            ORDER BY id
            """
        ).fetchall()

        # Load embeddings
        emb_map: dict[int, "np.ndarray"] = {}
        try:
            import numpy as np  # noqa: F401
            emb_rows = conn.execute(
                "SELECT contact_id, embedding FROM contact_embeddings"
            ).fetchall()
            for r in emb_rows:
                emb_map[r["contact_id"]] = from_bytes(r["embedding"])
        except Exception:
            pass

        contacts_list = [dict(c) for c in contacts]
        suggestions = []

        for i, c1 in enumerate(contacts_list):
            for c2 in contacts_list[i + 1:]:
                # Skip pairs that already have a suggestion
                existing = conn.execute(
                    """
                    SELECT id FROM duplicate_suggestions
                    WHERE (contact_id_a = ? AND contact_id_b = ?)
                       OR (contact_id_a = ? AND contact_id_b = ?)
                    """,
                    (c1["id"], c2["id"], c2["id"], c1["id"]),
                ).fetchone()
                if existing:
                    continue

                score = 0.0
                reasons = []

                # Name similarity
                n1 = c1["name"] or ""
                n2 = c2["name"] or ""
                if n1 and n2:
                    ns = _fuzzy_ratio(n1, n2)
                    if ns >= 0.75:
                        score += ns * 0.40
                        reasons.append(f"Similar names: '{n1}' ≈ '{n2}'")

                # Company match
                co1 = (c1["company"] or "").lower()
                co2 = (c2["company"] or "").lower()
                if co1 and co2:
                    cs = _fuzzy_ratio(co1, co2)
                    if cs >= 0.80:
                        score += cs * 0.20
                        if score > 0.15:
                            reasons.append(f"Same company: {c1['company']}")

                # Email local-part similarity
                local1 = c1["email"].split("@")[0]
                local2 = c2["email"].split("@")[0]
                es = _fuzzy_ratio(local1, local2)
                if es >= 0.70:
                    score += es * 0.20
                    reasons.append("Similar email local parts")

                # Embedding cosine similarity
                if c1["id"] in emb_map and c2["id"] in emb_map:
                    em_sim = cosine_sim(emb_map[c1["id"]], emb_map[c2["id"]])
                    if em_sim >= 0.85:
                        score += (em_sim - 0.85) / 0.15 * 0.20

                if score >= min_score:
                    reason_str = "; ".join(reasons) if reasons else "Similar profiles"
                    conn.execute(
                        """
                        INSERT OR IGNORE INTO duplicate_suggestions
                            (contact_id_a, contact_id_b, similarity_score, reason)
                        VALUES (?, ?, ?, ?)
                        """,
                        (c1["id"], c2["id"], round(score, 2), reason_str),
                    )
                    suggestions.append(
                        {
                            "contact_id_a": c1["id"],
                            "contact_id_b": c2["id"],
                            "similarity_score": round(score, 2),
                            "reason": reason_str,
                            "name_a": n1,
                            "name_b": n2,
                            "email_a": c1["email"],
                            "email_b": c2["email"],
                        }
                    )

    return suggestions


def get_pending_duplicates() -> list:
    """Return all unresolved duplicate suggestions with contact details."""
    with db() as conn:
        return conn.execute(
            """
            SELECT ds.*,
                   ca.name    AS name_a,    ca.email   AS email_a,
                   ca.company AS company_a, ca.role    AS role_a,
                   cb.name    AS name_b,    cb.email   AS email_b,
                   cb.company AS company_b, cb.role    AS role_b
            FROM duplicate_suggestions ds
            JOIN contacts ca ON ca.id = ds.contact_id_a
            JOIN contacts cb ON cb.id = ds.contact_id_b
            WHERE ds.status = 'pending'
            ORDER BY ds.similarity_score DESC
            """
        ).fetchall()


def dismiss_duplicate(suggestion_id: int):
    """Mark a duplicate suggestion as dismissed (not the same person)."""
    with db() as conn:
        conn.execute(
            "UPDATE duplicate_suggestions SET status = 'dismissed' WHERE id = ?",
            (suggestion_id,),
        )


def merge_contacts(primary_id: int, secondary_id: int) -> int:
    """
    Merge secondary contact into primary.

    - Fills blank fields on primary from secondary.
    - Moves all interactions, reminders, and Box documents.
    - Marks secondary as merged.
    - Recalculates primary's aggregate stats.
    Returns primary_id.
    """
    with db() as conn:
        primary = conn.execute(
            "SELECT * FROM contacts WHERE id = ?", (primary_id,)
        ).fetchone()
        secondary = conn.execute(
            "SELECT * FROM contacts WHERE id = ?", (secondary_id,)
        ).fetchone()

        if not primary or not secondary:
            raise ValueError("One or both contact IDs not found")

        # Fill blanks on primary from secondary
        updates, vals = [], []
        for field in ("name", "company", "role", "notes"):
            if not primary[field] and secondary[field]:
                updates.append(f"{field} = ?")
                vals.append(secondary[field])
        if updates:
            vals.append(primary_id)
            conn.execute(
                f"UPDATE contacts SET {', '.join(updates)} WHERE id = ?", vals
            )

        # Reassign interactions
        conn.execute(
            "UPDATE interactions SET contact_id = ? WHERE contact_id = ?",
            (primary_id, secondary_id),
        )

        # Reassign reminders
        conn.execute(
            "UPDATE reminders SET contact_id = ? WHERE contact_id = ?",
            (primary_id, secondary_id),
        )

        # Reassign box documents (avoid unique constraint violations)
        conn.execute(
            """
            UPDATE box_documents
            SET contact_id = ?
            WHERE contact_id = ?
              AND box_file_id NOT IN (
                  SELECT box_file_id FROM box_documents WHERE contact_id = ?
              )
            """,
            (primary_id, secondary_id, primary_id),
        )
        # Delete any remaining duplicates
        conn.execute(
            "DELETE FROM box_documents WHERE contact_id = ?", (secondary_id,)
        )

        # Mark secondary as merged
        conn.execute(
            "UPDATE contacts SET merged_into = ?, updated_at = datetime('now') WHERE id = ?",
            (primary_id, secondary_id),
        )

        # Recalculate aggregate stats
        stats = conn.execute(
            """
            SELECT COUNT(*)                                         AS total,
                   SUM(CASE WHEN type LIKE 'email%' THEN 1 ELSE 0 END) AS emails,
                   SUM(CASE WHEN type = 'meeting'   THEN 1 ELSE 0 END) AS meetings,
                   MAX(date)                                        AS last_date,
                   MIN(date)                                        AS first_date
            FROM interactions
            WHERE contact_id = ?
            """,
            (primary_id,),
        ).fetchone()

        conn.execute(
            """
            UPDATE contacts
            SET interaction_count = ?,
                email_count       = ?,
                meeting_count     = ?,
                last_interaction  = ?,
                first_seen        = COALESCE(?, first_seen),
                updated_at        = datetime('now')
            WHERE id = ?
            """,
            (
                stats["total"] or 0,
                stats["emails"] or 0,
                stats["meetings"] or 0,
                stats["last_date"],
                stats["first_date"],
                primary_id,
            ),
        )

        # Update suggestion status
        conn.execute(
            """
            UPDATE duplicate_suggestions SET status = 'merged'
            WHERE (contact_id_a = ? AND contact_id_b = ?)
               OR (contact_id_a = ? AND contact_id_b = ?)
            """,
            (primary_id, secondary_id, secondary_id, primary_id),
        )

    return primary_id
