"""Detect and filter marketing emails, newsletters, and automated senders."""

import re
from crm.config import NOISE_DOMAINS, NOISE_ADDRESS_PATTERNS

_COMPILED_PATTERNS = [re.compile(p, re.IGNORECASE) for p in NOISE_ADDRESS_PATTERNS]

# Headers that reliably indicate bulk/automated mail
_BULK_HEADERS = {
    "list-unsubscribe",
    "list-id",
    "list-post",
    "list-archive",
    "list-help",
    "x-mailchimp-id",
    "x-sg-eid",
    "x-campaign-id",
    "x-hubspot-id",
    "x-marketo-id",
    "x-pardot-id",
    "x-mailer-recency",
    "x-feedback-id",
    "x-batch-id",
    "x-autoreply",
    "x-autorespond",
    "auto-submitted",
}


def is_noise_sender(email: str, headers: dict = None) -> bool:
    """
    Return True if the sender looks like marketing, newsletter, or automated mail.

    Args:
        email: Lowercase email address.
        headers: Dict of lowercased email headers (optional but improves accuracy).
    """
    if not email or "@" not in email:
        return True

    email = email.lower().strip()

    # ── Header-based checks ──────────────────────────────────────────────────
    if headers:
        precedence = headers.get("precedence", "").lower()
        if precedence in ("bulk", "list", "junk"):
            return True

        if any(h in headers for h in _BULK_HEADERS):
            return True

        # Auto-submitted header (vacation replies etc.)
        auto_submitted = headers.get("auto-submitted", "").lower()
        if auto_submitted and auto_submitted != "no":
            return True

    # ── Domain-based checks ──────────────────────────────────────────────────
    domain = email.split("@", 1)[1]
    if domain in NOISE_DOMAINS:
        return True

    # Sub-domains of known bulk senders (e.g., em.mailchimp.com)
    if any(domain.endswith("." + nd) for nd in NOISE_DOMAINS):
        return True

    # ── Address pattern checks ───────────────────────────────────────────────
    for pattern in _COMPILED_PATTERNS:
        if pattern.match(email):
            return True

    return False


def extract_email_parts(raw: str) -> tuple[str, str]:
    """
    Parse 'Display Name <user@example.com>' or plain 'user@example.com'.

    Returns (display_name, email_address).  Both may be empty strings.
    """
    raw = raw.strip()
    m = re.match(r'^"?([^"<]*)"?\s*<([^>]+)>', raw)
    if m:
        name = m.group(1).strip().strip('"').strip("'")
        addr = m.group(2).strip().lower()
        return name, addr

    if "@" in raw:
        return "", raw.lower()

    return "", ""


def parse_address_header(header_value: str) -> list[tuple[str, str]]:
    """
    Split a comma-delimited address header (To, CC, From, …) into
    a list of (display_name, email) tuples, skipping malformed entries.
    """
    if not header_value:
        return []

    # Split on commas that are NOT inside angle brackets
    parts = re.split(r",(?![^<]*>)", header_value)
    results = []
    for part in parts:
        name, addr = extract_email_parts(part.strip())
        if addr and "@" in addr:
            results.append((name, addr))
    return results
