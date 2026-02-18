"""Extract structured contact information from email content and signatures."""

import re
import base64
from typing import Optional


# Regex patterns to pull role/title from email signatures
_TITLE_PATTERNS = [
    re.compile(
        r"(?:^|\n)\s*"
        r"(?:Title|Position|Role|Job Title|Designation)[\s:]+([^\n\r|<]{3,60})",
        re.IGNORECASE,
    ),
    re.compile(
        r"(?:^|\n)\s*"
        r"((?:Senior|Junior|Lead|Principal|Staff|Associate|Chief|VP|SVP|EVP|Head of|Director of|"
        r"Manager of|Partner|Founder|Co-Founder|President|CEO|CTO|CFO|COO|CRO|CMO|CPO|CISO|"
        r"General Counsel)\s+[A-Za-z\s&,]+)",
        re.MULTILINE,
    ),
    re.compile(
        r"(?:^|\n)\s*"
        r"([A-Z][a-zA-Z\s]+"
        r"(?:Manager|Director|Engineer|Developer|Designer|Analyst|Consultant|"
        r"Architect|Scientist|Researcher|Strategist|Advisor|Specialist|"
        r"Executive|Officer|Partner|Associate|Coordinator|Representative)[^\n\r|<]{0,40})",
        re.MULTILINE,
    ),
]

# Regex patterns to pull company name from email signatures
_COMPANY_PATTERNS = [
    re.compile(
        r"(?:^|\n)\s*(?:Company|Organization|Org|Employer)[\s:]+([^\n\r|<]{2,60})",
        re.IGNORECASE,
    ),
    re.compile(
        r"\bat\s+([A-Z][A-Za-z0-9\s&,\.\-]+?)"
        r"(?:\s*[|\n]|\s*$|\s*\||\s*,\s*(?:Inc|LLC|Ltd|Corp|Co\b))",
        re.MULTILINE,
    ),
]

# Common signature separators
_SIG_SEPARATORS = [
    "\n-- \n",
    "\n--\n",
    "\n---\n",
    "\n____",
    "\nBest regards,\n",
    "\nBest,\n",
    "\nKind regards,\n",
    "\nRegards,\n",
    "\nThanks,\n",
    "\nThank you,\n",
    "\nCheers,\n",
    "\nSincerely,\n",
    "\nWarm regards,\n",
    "\nWith regards,\n",
]


def _extract_signature(body: str) -> str:
    """Attempt to isolate the email signature block."""
    for sep in _SIG_SEPARATORS:
        idx = body.find(sep)
        if 0 < idx < len(body) - len(sep):
            return body[idx:]
    # Fallback: last 20 lines
    lines = body.strip().splitlines()
    return "\n".join(lines[-20:]) if len(lines) > 20 else body


def extract_signature_info(body: str) -> dict:
    """
    Return a dict with optional keys 'role' and/or 'company' extracted
    from an email signature.
    """
    if not body:
        return {}

    sig = _extract_signature(body)
    result = {}

    for pattern in _TITLE_PATTERNS:
        m = pattern.search(sig)
        if m:
            candidate = m.group(1).strip().rstrip(",|")
            if 3 < len(candidate) < 80:
                result["role"] = candidate
                break

    for pattern in _COMPANY_PATTERNS:
        m = pattern.search(sig)
        if m:
            candidate = m.group(1).strip().rstrip(",.|")
            if 2 < len(candidate) < 80:
                result["company"] = candidate
                break

    # Fallback: look for "Role | Company" pattern on a single line
    if not result.get("role") or not result.get("company"):
        for line in sig.splitlines():
            line = line.strip()
            if "|" in line and 5 < len(line) < 100:
                parts = [p.strip() for p in line.split("|")]
                if len(parts) == 2 and all(p for p in parts):
                    if not result.get("role"):
                        result["role"] = parts[0].rstrip(",")
                    if not result.get("company"):
                        result["company"] = parts[1].rstrip(",")
                    break

    return result


def infer_name(email: str, display_name: str = "") -> str:
    """
    Best-effort name from display name or email local part.
    Returns title-cased name or falls back to the local part.
    """
    if display_name:
        name = display_name.strip().strip('"').strip("'")
        # Reject obvious non-names
        junk = {"noreply", "no-reply", "donotreply", "admin", "system",
                "support", "team", "hello", "notification", "alert"}
        if len(name) > 1 and name.lower() not in junk:
            return name

    local = email.split("@")[0] if "@" in email else email

    # first.last → First Last
    if "." in local and all(p.replace("-", "").isalpha() for p in local.split(".")[:2]):
        return " ".join(p.capitalize() for p in local.split(".")[:2])

    # first_last → First Last
    if "_" in local and all(p.replace("-", "").isalpha() for p in local.split("_")[:2]):
        return " ".join(p.capitalize() for p in local.split("_")[:2])

    # firstlast (all lowercase alpha, reasonable length) → keep as-is
    if local.isalpha() and 3 < len(local) < 20:
        return local.capitalize()

    return local


def decode_gmail_body(payload: dict) -> str:
    """
    Recursively decode a Gmail message payload into plain-text.
    Prefers text/plain; falls back to stripped text/html.
    """
    # Direct body data
    body_data = payload.get("body", {}).get("data", "")
    mime = payload.get("mimeType", "")

    if body_data:
        decoded = base64.urlsafe_b64decode(body_data + "==").decode("utf-8", errors="ignore")
        if "html" in mime:
            return _html_to_text(decoded)
        return decoded

    # Multipart: recurse
    plain_text = ""
    html_text = ""
    for part in payload.get("parts", []):
        part_mime = part.get("mimeType", "")
        part_data = part.get("body", {}).get("data", "")
        if part_data:
            text = base64.urlsafe_b64decode(part_data + "==").decode("utf-8", errors="ignore")
            if part_mime == "text/plain":
                plain_text = text
            elif "html" in part_mime and not plain_text:
                html_text = _html_to_text(text)
        # Recurse into nested multipart
        elif part.get("parts"):
            nested = decode_gmail_body(part)
            if nested:
                plain_text = nested
                break

    return plain_text or html_text


def _html_to_text(html: str) -> str:
    """Strip HTML tags and decode entities to plain text."""
    try:
        from bs4 import BeautifulSoup
        return BeautifulSoup(html, "lxml").get_text(separator="\n")
    except Exception:
        return re.sub(r"<[^>]+>", " ", html)
