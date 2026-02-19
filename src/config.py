"""Central configuration loaded from .env."""
import os
from pathlib import Path
from dotenv import load_dotenv

load_dotenv()

BASE_DIR = Path(__file__).resolve().parent.parent


def _require(key: str) -> str:
    value = os.getenv(key)
    if not value:
        raise EnvironmentError(
            f"Required environment variable '{key}' is not set. "
            f"Copy .env.example to .env and fill in the values."
        )
    return value


# Google
GOOGLE_CREDENTIALS_FILE = BASE_DIR / os.getenv(
    "GOOGLE_CREDENTIALS_FILE", "credentials/google_credentials.json"
)
GOOGLE_TOKEN_FILE = BASE_DIR / os.getenv(
    "GOOGLE_TOKEN_FILE", "credentials/google_token.json"
)
GOOGLE_SCOPES = [
    "https://www.googleapis.com/auth/calendar.readonly",
    "https://www.googleapis.com/auth/gmail.readonly",
]

# Anthropic
ANTHROPIC_API_KEY = _require("ANTHROPIC_API_KEY")

# Notion
NOTION_API_KEY = _require("NOTION_API_KEY")
NOTION_DATABASE_ID = _require("NOTION_DATABASE_ID")

# Debrief settings
LOOKBACK_DAYS = int(os.getenv("LOOKBACK_DAYS", "1"))
SCHEDULE_TIME = os.getenv("SCHEDULE_TIME", "22:00")
TIMEZONE = os.getenv("TIMEZONE", "America/New_York")
