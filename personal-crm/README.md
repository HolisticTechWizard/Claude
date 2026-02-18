# Personal CRM

An AI-powered personal CRM that automatically discovers contacts from Gmail and Google Calendar, stores them with vector embeddings in a local SQLite database, and lets you query them in natural language.

## Features

| Feature | Description |
|---|---|
| **Auto-discovery** | Scans Gmail + Google Calendar from the past year |
| **Noise filtering** | Auto-skips marketing emails, newsletters, no-reply senders, and bulk mail headers |
| **Contact profiles** | Company, role, how you know them, full interaction history |
| **Natural language search** | "who do I know at NVIDIA?" or "who haven't I talked to in a while?" |
| **Vector embeddings** | `sentence-transformers` (`all-MiniLM-L6-v2`) indexed in SQLite |
| **Health scores** | 0–100 score based on recency + interaction frequency |
| **Reminders** | Create, snooze, and complete follow-up reminders |
| **Duplicate detection** | Fuzzy name + embedding-based merge suggestions |
| **Box integration** | Links relevant Box documents to contacts |

---

## Quick Start

### 1. Install

```bash
git clone <this-repo>
cd personal-crm
pip install -e .
# or with Box support:
pip install -e ".[box]"
```

### 2. Set up Google credentials

1. Go to [Google Cloud Console](https://console.cloud.google.com/)
2. Create a new project (or use an existing one)
3. Enable the **Gmail API** and **Google Calendar API**
4. Go to **APIs & Services → Credentials → Create Credentials → OAuth 2.0 Client ID**
5. Choose **Desktop app**, then download the JSON file
6. Save it to:

```
~/.local/share/personal-crm/credentials/google_credentials.json
```

### 3. Authenticate

```bash
crm auth google        # Opens browser for Google OAuth
crm auth box           # (Optional) Authenticate Box for document linking
```

### 4. Sync

```bash
crm init               # Create the database
crm sync               # Scan Gmail + Calendar (past 365 days)
crm sync --box         # Also link Box documents
```

The first sync can take a few minutes depending on email volume.

---

## Usage

### Natural-Language Search

```bash
crm query "who do I know at NVIDIA?"
crm query "who haven't I talked to in a while?"
crm query "engineers I've met recently"
crm query "find Sarah"
```

### List & View Contacts

```bash
crm contacts                          # All contacts sorted by health score
crm contacts --sort recent            # Sort by last interaction
crm contacts --company "Google"       # Filter by company

crm contact 42                        # View by ID
crm contact sarah@example.com         # View by email
crm contact "Sarah"                   # View by name fragment
```

### Edit a Contact

```bash
crm edit 42 --company "Acme Corp" --role "VP Engineering"
crm edit sarah@example.com --notes "Met at NeurIPS 2024, interested in LLM infra"
```

### Relationship Health

```bash
crm health                 # Show contacts scoring below 60 (default threshold)
crm health --threshold 40  # Only show very stale contacts
```

Health score interpretation:

| Score | Status |
|---|---|
| 80–100 | Very Active |
| 60–79 | Healthy |
| 40–59 | Cooling |
| 20–39 | Stale |
| 0–19 | Dormant |

### Reminders

```bash
crm reminders                                   # List all active reminders
crm reminders --all                             # Include completed

crm reminder add john@example.com "Follow up on demo" --due 2025-04-01
crm reminder snooze 7 --days 14                 # Snooze reminder #7 for 2 weeks
crm reminder done 7                             # Mark reminder #7 complete
crm reminder delete 7                           # Permanently delete
```

### Duplicate Detection & Merge

```bash
crm duplicates             # Show duplicate suggestions (re-scans first)
crm merge 5 12             # Merge contact #12 into #5
crm dismiss 3              # Dismiss suggestion #3 (not the same person)
```

### Stats

```bash
crm stats                  # Overview: contacts, interactions, stale count, etc.
```

---

## Data Storage

All data is stored locally in `~/.local/share/personal-crm/`:

```
~/.local/share/personal-crm/
├── crm.db                      # SQLite database
└── credentials/
    ├── google_credentials.json  # Google OAuth client secrets (you provide this)
    ├── google_token.json        # Google OAuth token (auto-generated)
    └── box_token.json           # Box OAuth token (auto-generated)
```

Override the data directory with `CRM_DATA_DIR=/your/path`.

---

## Database Schema

| Table | Purpose |
|---|---|
| `contacts` | One row per person: name, email, company, role, health score |
| `interactions` | Every email/meeting with a contact |
| `reminders` | Follow-up tasks (pending / snoozed / done) |
| `contact_embeddings` | 384-dim float32 vector per contact for NLQ |
| `box_documents` | Box files linked to contacts |
| `duplicate_suggestions` | Pending/dismissed/merged duplicate pairs |
| `sync_state` | Sync bookmarks (last run timestamps) |

---

## Environment Variables

| Variable | Default | Description |
|---|---|---|
| `CRM_DATA_DIR` | `~/.local/share/personal-crm` | Root data directory |

---

## Privacy

All data stays on your machine. No data is sent to any external service except:
- Google APIs (read-only Gmail + Calendar access)
- Box API (read-only, if configured)
- `sentence-transformers` downloads the embedding model locally on first run (~80 MB)
