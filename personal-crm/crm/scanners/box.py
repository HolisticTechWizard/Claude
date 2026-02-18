"""Link Box documents to contacts via name/company search."""

import logging
from typing import Callable, Optional

from crm.database import db

logger = logging.getLogger(__name__)


def scan_box(progress_callback: Optional[Callable[[int, int], None]] = None) -> int:
    """
    Search Box for documents related to each contact and store links.

    Returns total number of document links created.
    """
    try:
        from crm.auth.box import get_box_client
        client = get_box_client()
    except FileNotFoundError as exc:
        logger.warning("Box not authenticated – skipping: %s", exc)
        return 0
    except ImportError:
        logger.warning("boxsdk not installed – skipping Box scan")
        return 0

    with db() as conn:
        contacts = conn.execute(
            """
            SELECT id, name, email, company
            FROM contacts
            WHERE is_noise = 0
              AND merged_into IS NULL
              AND (name IS NOT NULL OR company IS NOT NULL)
            """
        ).fetchall()

    linked = 0

    for i, contact in enumerate(contacts):
        if progress_callback:
            progress_callback(i, len(contacts))

        search_terms: list[str] = []
        if contact["name"] and len(contact["name"]) > 2:
            search_terms.append(contact["name"])
        if contact["company"] and len(contact["company"]) > 2:
            search_terms.append(contact["company"])

        seen_file_ids: set = set()

        for term in search_terms:
            try:
                results = client.search().query(
                    term,
                    result_type="file",
                    limit=10,
                )
                for item in results:
                    if item.id in seen_file_ids:
                        continue
                    seen_file_ids.add(item.id)

                    try:
                        shared = item.get_shared_link()
                        url = shared if shared else f"https://app.box.com/file/{item.id}"
                    except Exception:
                        url = f"https://app.box.com/file/{item.id}"

                    ext = item.name.rsplit(".", 1)[-1].lower() if "." in item.name else "unknown"

                    with db() as conn:
                        conn.execute(
                            """
                            INSERT OR IGNORE INTO box_documents
                                (contact_id, box_file_id, name, url, file_type, relevance_score)
                            VALUES (?, ?, ?, ?, ?, 0.8)
                            """,
                            (contact["id"], item.id, item.name, url, ext),
                        )
                    linked += 1

            except Exception as exc:
                logger.warning("Box search failed for '%s': %s", term, exc)

    return linked
