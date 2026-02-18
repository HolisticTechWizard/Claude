"""Vector embeddings for contacts using sentence-transformers."""

import numpy as np
import logging
from typing import Optional

from crm.database import db

logger = logging.getLogger(__name__)

_MODEL = None
_MODEL_NAME = "all-MiniLM-L6-v2"   # 384-dim, ~80 MB, very fast


def _get_model():
    global _MODEL
    if _MODEL is None:
        try:
            from sentence_transformers import SentenceTransformer
            logger.info("Loading embedding model '%s'…", _MODEL_NAME)
            _MODEL = SentenceTransformer(_MODEL_NAME)
        except ImportError:
            raise ImportError(
                "sentence-transformers is required for NLQ. "
                "Install with: pip install sentence-transformers"
            )
    return _MODEL


def embed(text: str) -> bytes:
    """Return L2-normalised float32 embedding as raw bytes."""
    model = _get_model()
    vec = model.encode(text, normalize_embeddings=True)
    return vec.astype(np.float32).tobytes()


def from_bytes(b: bytes) -> np.ndarray:
    """Deserialise embedding bytes back to a numpy float32 array."""
    return np.frombuffer(b, dtype=np.float32)


def cosine_sim(a: np.ndarray, b: np.ndarray) -> float:
    """Dot product of two L2-normalised vectors == cosine similarity."""
    return float(np.dot(a, b))


def _contact_to_text(c) -> str:
    """
    Build a rich text description of a contact for embedding.
    Packs as much useful signal as possible for semantic search.
    """
    parts: list[str] = []

    if c["name"]:
        parts.append(c["name"])

    if c["role"] and c["company"]:
        parts.append(f"{c['role']} at {c['company']}")
    elif c["company"]:
        parts.append(f"works at {c['company']}")
    elif c["role"]:
        parts.append(c["role"])

    parts.append(c["email"])

    if c["how_known"]:
        parts.append(f"known via {c['how_known']}")

    if c["interaction_count"]:
        parts.append(f"{c['interaction_count']} interactions")

    if c["last_interaction"]:
        parts.append(f"last contact {c['last_interaction']}")

    if c["notes"]:
        parts.append(c["notes"])

    return ". ".join(parts)


def rebuild_embeddings(contact_ids: Optional[list[int]] = None) -> int:
    """
    Compute and store embeddings for contacts.

    If contact_ids is None, processes every non-noise, non-merged contact.
    Returns the number of embeddings written.
    """
    with db() as conn:
        if contact_ids:
            placeholders = ",".join("?" * len(contact_ids))
            contacts = conn.execute(
                f"SELECT * FROM contacts WHERE id IN ({placeholders}) AND is_noise = 0",
                contact_ids,
            ).fetchall()
        else:
            contacts = conn.execute(
                "SELECT * FROM contacts WHERE is_noise = 0 AND merged_into IS NULL"
            ).fetchall()

        count = 0
        for contact in contacts:
            text = _contact_to_text(contact)
            try:
                vec = embed(text)
            except Exception as exc:
                logger.warning("Embedding failed for contact %d: %s", contact["id"], exc)
                continue

            conn.execute(
                """
                INSERT INTO contact_embeddings (contact_id, embedding_text, embedding, updated_at)
                VALUES (?, ?, ?, datetime('now'))
                ON CONFLICT(contact_id) DO UPDATE SET
                    embedding_text = excluded.embedding_text,
                    embedding      = excluded.embedding,
                    updated_at     = excluded.updated_at
                """,
                (contact["id"], text, vec),
            )
            count += 1

    return count
