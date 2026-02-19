"""
Use Claude AI (via Anthropic API) to synthesise a narrative daily debrief
from calendar events, emails, and conversation history.
"""
import json
from datetime import datetime, timedelta, timezone
from typing import Any

import anthropic

from src.config import ANTHROPIC_API_KEY, LOOKBACK_DAYS

_CLIENT = anthropic.Anthropic(api_key=ANTHROPIC_API_KEY)


def _format_events(events: list[dict[str, Any]]) -> str:
    if not events:
        return "No calendar events."
    lines = []
    for ev in events:
        start = ev["start"][:16].replace("T", " ") if "T" in ev["start"] else ev["start"]
        end = ev["end"][:16].replace("T", " ") if "T" in ev["end"] else ev["end"]
        line = f"- {start} – {end}: {ev['title']}"
        if ev.get("attendees"):
            line += f" (with {', '.join(ev['attendees'][:5])})"
        if ev.get("description"):
            line += f"\n  Description: {ev['description'][:200]}"
        lines.append(line)
    return "\n".join(lines)


def _format_emails(emails: dict[str, list[dict[str, Any]]]) -> str:
    parts = []
    received = emails.get("received", [])
    sent = emails.get("sent", [])

    if received:
        parts.append("RECEIVED:")
        for msg in received[:15]:
            parts.append(
                f"  From: {msg['from']}\n"
                f"  Subject: {msg['subject'] or '(no subject)'}\n"
                f"  Snippet: {msg['snippet'][:300]}"
            )

    if sent:
        parts.append("SENT:")
        for msg in sent[:15]:
            parts.append(
                f"  To: {msg['to']}\n"
                f"  Subject: {msg['subject'] or '(no subject)'}\n"
                f"  Snippet: {msg['snippet'][:300]}"
            )

    return "\n".join(parts) if parts else "No emails."


def _format_conversations(conversations: list[dict[str, Any]]) -> str:
    if not conversations:
        return "No Claude conversations found."
    parts = []
    for conv in conversations:
        parts.append(f"Project: {conv['project']} ({conv['message_count']} messages)")
        for msg in conv["messages"][:8]:
            role_label = "You" if msg["role"] == "user" else "Claude"
            parts.append(f"  [{role_label}]: {msg['text'][:400]}")
    return "\n".join(parts)


def generate_debrief(
    events: list[dict[str, Any]],
    emails: dict[str, list[dict[str, Any]]],
    conversations: list[dict[str, Any]],
    days_ago: int = LOOKBACK_DAYS,
) -> str:
    """
    Call Claude to produce a concise, narrative daily debrief.
    Returns the debrief as a plain-text string.
    """
    target_date = (
        datetime.now(tz=timezone.utc) - timedelta(days=days_ago)
    ).strftime("%A, %B %d, %Y")

    prompt = f"""You are a personal assistant helping me review my day.

Below is raw data from {target_date}. Please write a **concise, narrative daily debrief** covering:

1. **What I did** – key meetings, tasks, and activities from my calendar
2. **What I communicated** – important emails I sent or received and their themes
3. **What I worked on with Claude** – any AI-assisted tasks or conversations
4. **Key themes & takeaways** – patterns, decisions, or notable moments from the day
5. **Suggested follow-ups** – anything that looks like it needs follow-up action

Keep each section tight and scannable. Use plain English — not bullet-point lists, write in a conversational tone as if you're briefing me verbally.

---
CALENDAR EVENTS:
{_format_events(events)}

---
EMAILS:
{_format_emails(emails)}

---
CLAUDE CONVERSATIONS:
{_format_conversations(conversations)}
"""

    message = _CLIENT.messages.create(
        model="claude-opus-4-6",
        max_tokens=1500,
        messages=[{"role": "user", "content": prompt}],
    )

    return message.content[0].text
