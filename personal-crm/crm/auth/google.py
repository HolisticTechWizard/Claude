"""Google OAuth2 authentication for Gmail and Calendar APIs."""

from pathlib import Path
from crm.config import GOOGLE_SCOPES, GOOGLE_CREDENTIALS_FILE, GOOGLE_TOKEN_FILE, CREDENTIALS_DIR


def get_credentials():
    """Get valid Google credentials, refreshing or re-authenticating as needed."""
    from google.oauth2.credentials import Credentials
    from google_auth_oauthlib.flow import InstalledAppFlow
    from google.auth.transport.requests import Request

    CREDENTIALS_DIR.mkdir(parents=True, exist_ok=True)

    creds = None

    if GOOGLE_TOKEN_FILE.exists():
        creds = Credentials.from_authorized_user_file(str(GOOGLE_TOKEN_FILE), GOOGLE_SCOPES)

    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
        else:
            if not GOOGLE_CREDENTIALS_FILE.exists():
                raise FileNotFoundError(
                    f"\nGoogle credentials file not found at:\n  {GOOGLE_CREDENTIALS_FILE}\n\n"
                    "To set up:\n"
                    "  1. Go to https://console.cloud.google.com/\n"
                    "  2. Create a project and enable Gmail API + Google Calendar API\n"
                    "  3. Create OAuth 2.0 Desktop credentials\n"
                    f"  4. Download and save as: {GOOGLE_CREDENTIALS_FILE}\n"
                    "  5. Run 'crm auth google' again\n"
                )
            flow = InstalledAppFlow.from_client_secrets_file(
                str(GOOGLE_CREDENTIALS_FILE), GOOGLE_SCOPES
            )
            creds = flow.run_local_server(port=0)

        with open(str(GOOGLE_TOKEN_FILE), "w") as f:
            f.write(creds.to_json())

    return creds


def get_gmail_service():
    from googleapiclient.discovery import build
    return build("gmail", "v1", credentials=get_credentials())


def get_calendar_service():
    from googleapiclient.discovery import build
    return build("calendar", "v3", credentials=get_credentials())


def get_my_email(service=None) -> str:
    """Return the authenticated user's Gmail address."""
    if service is None:
        service = get_gmail_service()
    profile = service.users().getProfile(userId="me").execute()
    return profile["emailAddress"].lower()
