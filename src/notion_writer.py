"""Write the daily debrief to a Notion database page."""
from datetime import datetime, timedelta, timezone
from typing import Any

from notion_client import Client

from src.config import NOTION_API_KEY, NOTION_DATABASE_ID, LOOKBACK_DAYS


def _target_date_str(days_ago: int) -> str:
    target = datetime.now(tz=timezone.utc) - timedelta(days=days_ago)
    return target.strftime("%Y-%m-%d")


def _rich_text(text: str) -> list[dict]:
    """Wrap a plain string in a Notion rich_text block."""
    return [{"type": "text", "text": {"content": text[:2000]}}]


def _heading2(text: str) -> dict:
    return {
        "object": "block",
        "type": "heading_2",
        "heading_2": {"rich_text": _rich_text(text)},
    }


def _heading3(text: str) -> dict:
    return {
        "object": "block",
        "type": "heading_3",
        "heading_3": {"rich_text": _rich_text(text)},
    }


def _paragraph(text: str) -> dict:
    # Notion paragraph blocks max 2000 chars per rich_text element
    chunks = [text[i : i + 2000] for i in range(0, len(text), 2000)]
    return {
        "object": "block",
        "type": "paragraph",
        "paragraph": {
            "rich_text": [
                {"type": "text", "text": {"content": chunk}} for chunk in chunks[:10]
            ]
        },
    }


def _bullet(text: str) -> dict:
    return {
        "object": "block",
        "type": "bulleted_list_item",
        "bulleted_list_item": {"rich_text": _rich_text(text[:2000])},
    }


def _divider() -> dict:
    return {"object": "block", "type": "divider", "divider": {}}


def _build_page_blocks(
    debrief_text: str,
    events: list[dict[str, Any]],
    emails: dict[str, list[dict[str, Any]]],
    conversations: list[dict[str, Any]],
) -> list[dict]:
    blocks: list[dict] = []

    # ── AI Summary ─────────────────────────────────────────────────────────
    blocks.append(_heading2("AI Summary"))
    # Split long debrief into paragraphs
    for para in debrief_text.split("\n\n"):
        para = para.strip()
        if para:
            blocks.append(_paragraph(para))

    blocks.append(_divider())

    # ── Calendar ───────────────────────────────────────────────────────────
    blocks.append(_heading2(f"Calendar ({len(events)} events)"))
    if events:
        for ev in events:
            start = ev["start"][:16].replace("T", " ") if "T" in ev["start"] else ev["start"]
            end = ev["end"][:16].replace("T", " ") if "T" in ev["end"] else ev["end"]
            line = f"{start} – {end}  |  {ev['title']}"
            if ev.get("attendees"):
                line += f"  (with {', '.join(ev['attendees'][:3])})"
            blocks.append(_bullet(line))
    else:
        blocks.append(_paragraph("No calendar events found."))

    blocks.append(_divider())

    # ── Email ──────────────────────────────────────────────────────────────
    received = emails.get("received", [])
    sent = emails.get("sent", [])
    blocks.append(_heading2(f"Email ({len(received)} received, {len(sent)} sent)"))

    if received:
        blocks.append(_heading3("Received"))
        for msg in received[:20]:
            blocks.append(
                _bullet(f"From: {msg['from']}  |  {msg['subject'] or '(no subject)'}  — {msg['snippet'][:150]}")
            )

    if sent:
        blocks.append(_heading3("Sent"))
        for msg in sent[:20]:
            blocks.append(
                _bullet(f"To: {msg['to']}  |  {msg['subject'] or '(no subject)'}  — {msg['snippet'][:150]}")
            )

    if not received and not sent:
        blocks.append(_paragraph("No emails found."))

    blocks.append(_divider())

    # ── Claude Conversations ───────────────────────────────────────────────
    blocks.append(_heading2(f"Claude Conversations ({len(conversations)})"))
    if conversations:
        for conv in conversations:
            blocks.append(_heading3(f"Project: {conv['project']} ({conv['message_count']} messages)"))
            for msg in conv["messages"][:10]:
                role_label = "You" if msg["role"] == "user" else "Claude"
                blocks.append(_bullet(f"[{role_label}] {msg['text'][:300]}"))
    else:
        blocks.append(_paragraph("No Claude conversations found for this day."))

    return blocks


def write_debrief_to_notion(
    debrief_text: str,
    events: list[dict[str, Any]],
    emails: dict[str, list[dict[str, Any]]],
    conversations: list[dict[str, Any]],
    days_ago: int = LOOKBACK_DAYS,
) -> str:
    """Create a Notion page for the daily debrief. Returns the page URL."""
    notion = Client(auth=NOTION_API_KEY)
    date_str = _target_date_str(days_ago)
    title = f"Daily Debrief – {date_str}"

    blocks = _build_page_blocks(debrief_text, events, emails, conversations)

    # Notion API allows max 100 blocks per request; chunk if needed
    first_batch = blocks[:100]
    remaining = blocks[100:]

    page = notion.pages.create(
        parent={"database_id": NOTION_DATABASE_ID},
        properties={
            "Name": {"title": _rich_text(title)},
            "Date": {"date": {"start": date_str}},
        },
        children=first_batch,
    )

    page_id = page["id"]

    # Append remaining blocks in chunks of 100
    for i in range(0, len(remaining), 100):
        chunk = remaining[i : i + 100]
        notion.blocks.children.append(block_id=page_id, children=chunk)

    url = page.get("url", f"https://notion.so/{page_id.replace('-', '')}")
    return url
