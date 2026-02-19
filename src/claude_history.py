"""
Read Claude conversation history from local Claude Code storage.

Claude Code (the CLI) stores conversation history under:
  ~/.claude/projects/<project-hash>/conversations/

Each conversation is a JSONL file where each line is a message object.
This module finds and reads conversations that were active yesterday.
"""
import json
import os
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from src.config import LOOKBACK_DAYS

# Standard Claude Code conversation storage path
_CLAUDE_PROJECTS_DIR = Path.home() / ".claude" / "projects"


def _target_date_range(days_ago: int) -> tuple[datetime, datetime]:
    today = datetime.now(tz=timezone.utc).replace(
        hour=0, minute=0, second=0, microsecond=0
    )
    start = today - timedelta(days=days_ago)
    end = start + timedelta(days=1)
    return start, end


def _parse_timestamp(ts: Any) -> datetime | None:
    """Parse a timestamp that may be ISO string, epoch ms, or epoch s."""
    if ts is None:
        return None
    try:
        if isinstance(ts, (int, float)):
            # Epoch milliseconds if > 1e10, else seconds
            if ts > 1e10:
                return datetime.fromtimestamp(ts / 1000, tz=timezone.utc)
            return datetime.fromtimestamp(ts, tz=timezone.utc)
        if isinstance(ts, str):
            return datetime.fromisoformat(ts.replace("Z", "+00:00"))
    except Exception:
        pass
    return None


def _read_jsonl(path: Path) -> list[dict]:
    messages = []
    try:
        with path.open("r", encoding="utf-8", errors="replace") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    messages.append(json.loads(line))
                except json.JSONDecodeError:
                    continue
    except OSError:
        pass
    return messages


def _extract_text(content: Any) -> str:
    """Extract text from a message content field (string or list of blocks)."""
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts = []
        for block in content:
            if isinstance(block, dict):
                if block.get("type") == "text":
                    parts.append(block.get("text", ""))
                elif block.get("type") == "tool_use":
                    parts.append(f"[Tool: {block.get('name', 'unknown')}]")
        return " ".join(p for p in parts if p)
    return ""


def fetch_claude_conversations(days_ago: int = LOOKBACK_DAYS) -> list[dict[str, Any]]:
    """
    Return a list of conversation summaries active during the target day.

    Each entry: {
        'project': str,
        'conversation_id': str,
        'messages': [{'role': str, 'text': str, 'timestamp': str}],
        'message_count': int,
    }
    """
    if not _CLAUDE_PROJECTS_DIR.exists():
        return []

    start, end = _target_date_range(days_ago)
    conversations = []

    for project_dir in _CLAUDE_PROJECTS_DIR.iterdir():
        if not project_dir.is_dir():
            continue

        conv_dir = project_dir / "conversations"
        if not conv_dir.exists():
            # Some versions store .jsonl directly in the project dir
            jsonl_files = list(project_dir.glob("*.jsonl"))
        else:
            jsonl_files = list(conv_dir.glob("*.jsonl"))

        for jsonl_path in jsonl_files:
            raw_messages = _read_jsonl(jsonl_path)
            if not raw_messages:
                continue

            # Filter to messages within the target day
            day_messages = []
            for msg in raw_messages:
                ts = _parse_timestamp(
                    msg.get("timestamp") or msg.get("created_at") or msg.get("ts")
                )
                if ts and start <= ts < end:
                    role = msg.get("role", msg.get("type", "unknown"))
                    text = _extract_text(
                        msg.get("content") or msg.get("text") or msg.get("message", "")
                    )
                    if text:
                        day_messages.append(
                            {
                                "role": role,
                                "text": text[:800] + ("…" if len(text) > 800 else ""),
                                "timestamp": ts.isoformat(),
                            }
                        )

            if not day_messages:
                continue

            conversations.append(
                {
                    "project": project_dir.name,
                    "conversation_id": jsonl_path.stem,
                    "messages": day_messages,
                    "message_count": len(day_messages),
                }
            )

    return conversations
