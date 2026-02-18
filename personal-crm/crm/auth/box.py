"""Box OAuth2 authentication."""

import json
from crm.config import BOX_TOKEN_FILE, CREDENTIALS_DIR


def get_box_client():
    """Return an authenticated Box client."""
    try:
        from boxsdk import OAuth2, Client
    except ImportError:
        raise ImportError("boxsdk not installed. Run: pip install boxsdk")

    CREDENTIALS_DIR.mkdir(parents=True, exist_ok=True)

    if not BOX_TOKEN_FILE.exists():
        raise FileNotFoundError(
            "Box not authenticated. Run 'crm auth box --client-id <id> --client-secret <secret>'"
        )

    with open(str(BOX_TOKEN_FILE)) as f:
        token_data = json.load(f)

    def _store_tokens(access_token, refresh_token):
        with open(str(BOX_TOKEN_FILE), "w") as fh:
            json.dump(
                {
                    "client_id": token_data["client_id"],
                    "client_secret": token_data["client_secret"],
                    "access_token": access_token,
                    "refresh_token": refresh_token,
                },
                fh,
            )

    oauth = OAuth2(
        client_id=token_data["client_id"],
        client_secret=token_data["client_secret"],
        access_token=token_data["access_token"],
        refresh_token=token_data.get("refresh_token"),
        store_tokens=_store_tokens,
    )

    return Client(oauth)


def authenticate_box(client_id: str, client_secret: str):
    """Run the Box OAuth flow and persist tokens."""
    try:
        from boxsdk import OAuth2, Client
    except ImportError:
        raise ImportError("boxsdk not installed. Run: pip install boxsdk")

    from urllib.parse import urlparse, parse_qs

    CREDENTIALS_DIR.mkdir(parents=True, exist_ok=True)

    oauth = OAuth2(client_id=client_id, client_secret=client_secret)
    auth_url, _csrf = oauth.get_authorization_url("http://localhost:8080")

    print(f"\nVisit this URL to authorize Box access:\n\n  {auth_url}\n")
    redirect_url = input("Paste the full redirect URL here: ").strip()

    parsed = urlparse(redirect_url)
    code = parse_qs(parsed.query).get("code", [None])[0]
    if not code:
        raise ValueError("No authorization code found in redirect URL")

    access_token, refresh_token = oauth.authenticate(code)

    with open(str(BOX_TOKEN_FILE), "w") as f:
        json.dump(
            {
                "client_id": client_id,
                "client_secret": client_secret,
                "access_token": access_token,
                "refresh_token": refresh_token,
            },
            f,
        )

    print("Box authentication successful!")
