"""
Natural-language query engine.

Strategy:
  1. Rule-based extraction for common patterns (company, staleness, recency, name).
  2. Semantic vector search as catch-all fallback.
  3. Results are deduplicated and sorted.
"""

import re
import logging
import numpy as np
from typing import Any

from crm.database import db
from crm.embeddings.embedder import embed, from_bytes, cosine_sim

logger = logging.getLogger(__name__)


# ── Rule-based patterns ──────────────────────────────────────────────────────

_AT_COMPANY = re.compile(
    r"\b(?:at|from|with|in|work(?:s|ing)?\s+at|employee?\s+of)\s+"
    r"([A-Z][A-Za-z0-9 &,\.\-]{1,50}?)(?:\?|$|[,\n]|\s+(?:who|that|and|or))",
    re.IGNORECASE,
)

_STALE = re.compile(
    r"haven'?t\s+(?:talked|spoken|contacted|emailed|met|heard\s+from)|"
    r"\bstale\b|\bneglect|\blost\s+touch|\bout\s+of\s+touch\b|"
    r"should\s+(?:reach|follow)\s+up|need\s+to\s+(?:reach|follow)\s+up|"
    r"haven'?t\s+been\s+in\s+touch|who\s+(?:should|do)\s+i\s+(?:reach|follow)",
    re.IGNORECASE,
)

_RECENT = re.compile(
    r"\b(?:recent(?:ly)?|lately|just\s+(?:talked|met|saw|emailed)|"
    r"this\s+(?:week|month)|past\s+(?:week|month)|active)\b",
    re.IGNORECASE,
)

_BY_ROLE = re.compile(
    r"\b(?:who\s+(?:is|are)|find|show)\s+(?:the\s+)?([A-Z][a-zA-Z\s]{2,40}?)(?:\?|$|,|\s+at)",
    re.IGNORECASE,
)

_NAME_SEARCH = re.compile(
    r"\b(?:about|find|look\s+up|show(?:\s+me)?|search\s+for)\s+"
    r'"?([A-Z][a-zA-Z]+(?:\s+[A-Z][a-zA-Z]+)?)"?',
    re.IGNORECASE,
)


def search(query: str, top_k: int = 10) -> list[dict[str, Any]]:
    """
    Execute a natural language query and return matching contacts.

    Each result is a dict with all contact columns plus optional
    'days_since_contact' and 'match_score' fields.
    """
    with db() as conn:
        # ── 1. Company filter ────────────────────────────────────────────
        m = _AT_COMPANY.search(query)
        if m:
            company = m.group(1).strip().rstrip(".,")
            rows = conn.execute(
                """
                SELECT c.*,
                       CAST(julianday('now') - julianday(c.last_interaction) AS INTEGER)
                           AS days_since_contact
                FROM contacts c
                WHERE c.is_noise = 0
                  AND c.merged_into IS NULL
                  AND c.company LIKE ?
                ORDER BY c.health_score DESC
                LIMIT ?
                """,
                (f"%{company}%", top_k),
            ).fetchall()
            if rows:
                return _rows_to_dicts(rows)

        # ── 2. Staleness query ───────────────────────────────────────────
        if _STALE.search(query):
            rows = conn.execute(
                """
                SELECT c.*,
                       CAST(julianday('now') - julianday(c.last_interaction) AS INTEGER)
                           AS days_since_contact
                FROM contacts c
                WHERE c.is_noise = 0
                  AND c.merged_into IS NULL
                  AND c.last_interaction IS NOT NULL
                ORDER BY c.last_interaction ASC
                LIMIT ?
                """,
                (top_k,),
            ).fetchall()
            return _rows_to_dicts(rows)

        # ── 3. Recency query ─────────────────────────────────────────────
        if _RECENT.search(query):
            rows = conn.execute(
                """
                SELECT c.*,
                       CAST(julianday('now') - julianday(c.last_interaction) AS INTEGER)
                           AS days_since_contact
                FROM contacts c
                WHERE c.is_noise = 0
                  AND c.merged_into IS NULL
                  AND c.last_interaction IS NOT NULL
                ORDER BY c.last_interaction DESC
                LIMIT ?
                """,
                (top_k,),
            ).fetchall()
            return _rows_to_dicts(rows)

        # ── 4. Name search ───────────────────────────────────────────────
        m = _NAME_SEARCH.search(query)
        if m:
            name_q = m.group(1).strip()
            rows = conn.execute(
                """
                SELECT c.*,
                       CAST(julianday('now') - julianday(c.last_interaction) AS INTEGER)
                           AS days_since_contact
                FROM contacts c
                WHERE c.is_noise = 0
                  AND c.merged_into IS NULL
                  AND c.name LIKE ?
                ORDER BY c.health_score DESC
                LIMIT ?
                """,
                (f"%{name_q}%", top_k),
            ).fetchall()
            if rows:
                return _rows_to_dicts(rows)

        # ── 5. Role search ───────────────────────────────────────────────
        m = _BY_ROLE.search(query)
        if m:
            role_q = m.group(1).strip()
            rows = conn.execute(
                """
                SELECT c.*,
                       CAST(julianday('now') - julianday(c.last_interaction) AS INTEGER)
                           AS days_since_contact
                FROM contacts c
                WHERE c.is_noise = 0
                  AND c.merged_into IS NULL
                  AND c.role LIKE ?
                ORDER BY c.health_score DESC
                LIMIT ?
                """,
                (f"%{role_q}%", top_k),
            ).fetchall()
            if rows:
                return _rows_to_dicts(rows)

        # ── 6. Semantic / embedding search (fallback) ────────────────────
        return _semantic_search(query, conn, top_k)


def _semantic_search(query: str, conn, top_k: int) -> list[dict[str, Any]]:
    """Cosine-similarity search over stored contact embeddings."""
    try:
        q_vec = from_bytes(embed(query))
    except Exception as exc:
        logger.warning("Embedding failed: %s – falling back to name/email keyword search", exc)
        return _keyword_fallback(query, conn, top_k)

    rows = conn.execute(
        """
        SELECT ce.embedding, c.*,
               CAST(julianday('now') - julianday(c.last_interaction) AS INTEGER)
                   AS days_since_contact
        FROM contact_embeddings ce
        JOIN contacts c ON c.id = ce.contact_id
        WHERE c.is_noise = 0 AND c.merged_into IS NULL
        """
    ).fetchall()

    if not rows:
        return _keyword_fallback(query, conn, top_k)

    scored = []
    for row in rows:
        vec = from_bytes(row["embedding"])
        score = cosine_sim(q_vec, vec)
        scored.append((score, dict(row)))

    scored.sort(key=lambda x: x[0], reverse=True)
    results = [r for _, r in scored[:top_k]]
    for i, (score, _) in enumerate(scored[:top_k]):
        results[i]["match_score"] = round(score, 3)
    return results


def _keyword_fallback(query: str, conn, top_k: int) -> list[dict[str, Any]]:
    """Last-resort keyword search across name, company, email, role."""
    words = [w for w in re.findall(r"\b\w{3,}\b", query) if not w.lower() in
             {"who", "what", "when", "where", "how", "the", "and", "not", "for", "you"}]
    if not words:
        rows = conn.execute(
            """
            SELECT c.*,
                   CAST(julianday('now') - julianday(c.last_interaction) AS INTEGER)
                       AS days_since_contact
            FROM contacts c
            WHERE c.is_noise = 0 AND c.merged_into IS NULL
            ORDER BY c.health_score DESC
            LIMIT ?
            """,
            (top_k,),
        ).fetchall()
        return _rows_to_dicts(rows)

    conditions = []
    params = []
    for w in words[:4]:
        conditions.append("(c.name LIKE ? OR c.company LIKE ? OR c.email LIKE ? OR c.role LIKE ?)")
        params.extend([f"%{w}%"] * 4)
    params.append(top_k)

    rows = conn.execute(
        f"""
        SELECT c.*,
               CAST(julianday('now') - julianday(c.last_interaction) AS INTEGER)
                   AS days_since_contact
        FROM contacts c
        WHERE c.is_noise = 0 AND c.merged_into IS NULL
          AND ({' OR '.join(conditions)})
        ORDER BY c.health_score DESC
        LIMIT ?
        """,
        params,
    ).fetchall()
    return _rows_to_dicts(rows)


def _rows_to_dicts(rows) -> list[dict[str, Any]]:
    return [dict(r) for r in rows]
