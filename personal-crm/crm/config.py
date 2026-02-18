"""Configuration for Personal CRM."""

import os
from pathlib import Path

# Data directory - configurable via environment variable
DATA_DIR = Path(os.environ.get("CRM_DATA_DIR", Path.home() / ".local" / "share" / "personal-crm"))
CREDENTIALS_DIR = DATA_DIR / "credentials"
DB_PATH = DATA_DIR / "crm.db"

# Google OAuth scopes
GOOGLE_SCOPES = [
    "https://www.googleapis.com/auth/gmail.readonly",
    "https://www.googleapis.com/auth/calendar.readonly",
]

GOOGLE_CREDENTIALS_FILE = CREDENTIALS_DIR / "google_credentials.json"
GOOGLE_TOKEN_FILE = CREDENTIALS_DIR / "google_token.json"

# Box
BOX_TOKEN_FILE = CREDENTIALS_DIR / "box_token.json"

# Scanning config
SCAN_DAYS = 365
MAX_EMAILS_PER_SYNC = 5000

# Health score thresholds
HEALTH_CRITICAL = 30
HEALTH_WARNING = 60

# Known marketing/bulk sender domains to auto-filter
NOISE_DOMAINS = {
    "mailchimp.com",
    "sendgrid.net",
    "constantcontact.com",
    "klaviyo.com",
    "hubspot.com",
    "marketo.net",
    "pardot.com",
    "exacttarget.com",
    "mailgun.org",
    "amazonses.com",
    "listrak.com",
    "bronto.com",
    "campaignmonitor.com",
    "sailthru.com",
    "responsys.net",
    "silverpop.com",
    "dotmailer.com",
    "emarsys.com",
    "mailjet.com",
    "sendinblue.com",
    "postmarkapp.com",
    "sparkpostmail.com",
    "mandrill.com",
    "elasticemail.com",
    "smtp2go.com",
    "mailerlite.com",
    "convertkit.com",
    "drip.com",
    "activecampaign.com",
    "getresponse.com",
    "aweber.com",
    "icontact.com",
    "verticalresponse.com",
    "benchmarkemail.com",
    "emailoctopus.com",
    "moosend.com",
    "omnisend.com",
    "mailmodo.com",
    "substack.com",
    "beehiiv.com",
    "ghost.org",
    "medium.com",
}

# Regex patterns for noise email addresses
NOISE_ADDRESS_PATTERNS = [
    r"^no-?reply@",
    r"^noreply@",
    r"^do-?not-?reply@",
    r"^newsletter@",
    r"^updates@",
    r"^notifications?@",
    r"^alerts?@",
    r"^marketing@",
    r"^promo(?:tions?)?@",
    r"^offers?@",
    r"^deals?@",
    r"^digest@",
    r"^weekly@",
    r"^daily@",
    r"^automated@",
    r"^robot@",
    r"^bot@",
    r"^postmaster@",
    r"^mailer-daemon@",
    r"^bounce@",
    r"^bounces?@",
    r"^unsubscribe@",
    r"^team@",
    r"^hello@[^.]+\.(com|io|co)$",
    r"^hi@[^.]+\.(com|io|co)$",
    r"^info@[^.]+\.(com|io|co)$",
    r"^admin@",
    r"^support@",
    r"^help@",
    r"^contact@",
    r"^billing@",
    r"^receipts?@",
    r"^invoices?@",
    r"^orders?@",
    r"^confirm(?:ation)?@",
    r"^verify@",
    r"^verification@",
    r"^security@",
    r"^abuse@",
    r"^spam@",
    r"^legal@",
    r"^privacy@",
    r"^press@",
    r"^careers?@",
    r"^jobs?@",
    r"^feedback@",
]
