"""
Relationship health scoring.

Score is 0–100.  Interpretation:
  80–100  Very active    (recent + frequent contact)
  60–79   Healthy        (regular touch-points)
  40–59   Cooling        (contact is slowing down)
  20–39   Stale          (haven't talked in a while)
   0–19   Dormant        (essentially lost touch)
"""

from datetime import date
from crm.database import db


def compute_health(
    last_interaction: str | None,
    interaction_count: int,
    first_seen: str | None,
) -> float:
    """
    Return a health score between 0.0 and 100.0.

    The score combines:
      - Recency  (70 pts) – decays with days since last contact
      - Frequency (30 pts) – based on monthly interaction rate
    """
    if not last_interaction:
        return 0.0

    today = date.today()

    try:
        last = date.fromisoformat(last_interaction)
    except ValueError:
        return 0.0

    days = max(0, (today - last).days)

    # ── Recency score (0–70 pts) ──────────────────────────────────────────
    if days <= 7:
        recency = 70.0
    elif days <= 30:
        recency = 70.0 - (days - 7) * (10.0 / 23)
    elif days <= 90:
        recency = 60.0 - (days - 30) * (20.0 / 60)
    elif days <= 180:
        recency = 40.0 - (days - 90) * (15.0 / 90)
    elif days <= 365:
        recency = 25.0 - (days - 180) * (20.0 / 185)
    else:
        # Still give a tiny residual score so truly dormant contacts aren't all 0
        recency = max(0.0, 5.0 - (days - 365) * (5.0 / 365))

    recency = max(0.0, recency)

    # ── Frequency score (0–30 pts) ────────────────────────────────────────
    if first_seen:
        try:
            first = date.fromisoformat(first_seen)
            months_known = max(1, (today - first).days / 30.44)
        except ValueError:
            months_known = 1
    else:
        months_known = 1

    monthly_rate = interaction_count / months_known

    if monthly_rate >= 8:
        frequency = 30.0
    elif monthly_rate >= 4:
        frequency = 25.0
    elif monthly_rate >= 2:
        frequency = 20.0
    elif monthly_rate >= 1:
        frequency = 15.0
    elif monthly_rate >= 0.5:
        frequency = 10.0
    elif monthly_rate >= 0.25:
        frequency = 6.0
    else:
        frequency = max(2.0, monthly_rate * 8.0)

    return round(min(100.0, recency + frequency), 1)


def refresh_all_scores() -> int:
    """Recompute health scores for every active contact. Returns count updated."""
    with db() as conn:
        contacts = conn.execute(
            """
            SELECT id, last_interaction, interaction_count, first_seen
            FROM contacts
            WHERE is_noise = 0 AND merged_into IS NULL
            """
        ).fetchall()

        for c in contacts:
            score = compute_health(
                c["last_interaction"],
                c["interaction_count"] or 0,
                c["first_seen"],
            )
            conn.execute(
                "UPDATE contacts SET health_score = ?, updated_at = datetime('now') WHERE id = ?",
                (score, c["id"]),
            )

    return len(contacts)


def get_stale_contacts(threshold: float = 60.0, limit: int = 25) -> list:
    """Return contacts whose health score is below threshold, sorted by staleness."""
    with db() as conn:
        return conn.execute(
            """
            SELECT c.*,
                   CAST(julianday('now') - julianday(c.last_interaction) AS INTEGER)
                       AS days_since_contact
            FROM contacts c
            WHERE c.is_noise = 0
              AND c.merged_into IS NULL
              AND c.health_score < ?
              AND c.last_interaction IS NOT NULL
            ORDER BY c.health_score ASC, c.last_interaction ASC
            LIMIT ?
            """,
            (threshold, limit),
        ).fetchall()


def health_label(score: float) -> tuple[str, str]:
    """Return (label, rich_color) for a health score."""
    if score >= 80:
        return "Very Active", "bright_green"
    elif score >= 60:
        return "Healthy", "green"
    elif score >= 40:
        return "Cooling", "yellow"
    elif score >= 20:
        return "Stale", "dark_orange"
    else:
        return "Dormant", "red"
