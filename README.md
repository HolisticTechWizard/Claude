# Daily Debrief → Notion

Runs every night at **10 PM**, pulls your Google Calendar events, Gmail, and Claude Code conversation history, then generates a narrative AI summary and saves everything as a structured page in your Notion database.

---

## What it does

Each night the script:
1. Fetches all Google Calendar events from yesterday
2. Fetches Gmail (received + sent) from yesterday
3. Reads local Claude Code conversation history from yesterday
4. Sends all of that to Claude AI to write a narrative summary
5. Creates a new Notion database page with the AI summary + raw data

---

## Setup (one-time)

### 1. Clone & install dependencies

```bash
cd ~/Claude
pip install -r requirements.txt
```

### 2. Copy and fill in `.env`

```bash
cp .env.example .env
# edit .env with your keys (see sections below)
```

---

### 3. Google Calendar & Gmail API

1. Go to [Google Cloud Console](https://console.cloud.google.com/)
2. Create a new project (or use an existing one)
3. Enable **Google Calendar API** and **Gmail API**
4. Go to **APIs & Services → Credentials → Create Credentials → OAuth client ID**
5. Application type: **Desktop app**
6. Download the JSON file and save it as `credentials/google_credentials.json`

**First run** will open a browser window asking you to authorise access. After that, a token is cached in `credentials/google_token.json` and you won't be asked again.

---

### 4. Anthropic API key

1. Go to [console.anthropic.com/settings/keys](https://console.anthropic.com/settings/keys)
2. Create a key and add it to `.env`:

```
ANTHROPIC_API_KEY=sk-ant-...
```

---

### 5. Notion integration

1. Go to [notion.so/my-integrations](https://www.notion.so/my-integrations) → **New integration**
2. Give it a name (e.g. "Daily Debrief"), select your workspace
3. Copy the **Internal Integration Secret** → `NOTION_API_KEY` in `.env`
4. Create a Notion database with at least these properties:
   - **Name** (title)
   - **Date** (date)
5. Open the database, click **...** → **Connect to** → select your integration
6. Copy the database ID from the URL:
   ```
   https://notion.so/workspace/<DATABASE_ID>?v=...
   ```
   Add it to `.env`:
   ```
   NOTION_DATABASE_ID=xxxxxxxx-xxxx-xxxx-xxxx-xxxxxxxxxxxx
   ```

---

### 6. Set your timezone

Edit `.env`:
```
TIMEZONE=America/New_York    # or America/Los_Angeles, Europe/London, etc.
```

Full list: https://en.wikipedia.org/wiki/List_of_tz_database_time_zones

---

## Running manually

```bash
python main.py               # Debrief for yesterday
python main.py --days 2      # Debrief for two days ago
```

---

## Running automatically every night at 10 PM

**Option A – cron (recommended)**

```bash
python main.py --install-cron
```

This prints the exact crontab line. Add it with:

```bash
crontab -e
```

Paste the printed line, save, and you're done.

**Option B – Python scheduler (keep terminal open)**

```bash
python main.py --schedule
```

Leave this running (e.g. in a `tmux` or `screen` session).

---

## File structure

```
.
├── main.py                  # Entry point
├── requirements.txt
├── .env.example             # Copy to .env and fill in
├── credentials/             # Google OAuth files (gitignored)
└── src/
    ├── config.py            # Loads .env
    ├── google_auth.py       # Shared Google OAuth helper
    ├── calendar_client.py   # Google Calendar → event list
    ├── gmail_client.py      # Gmail → received/sent emails
    ├── claude_history.py    # Local Claude Code conversation reader
    ├── debrief_generator.py # Sends data to Claude AI for summary
    ├── notion_writer.py     # Writes the Notion page
    └── scheduler.py         # 10 PM daily scheduler
```

---

## Troubleshooting

| Problem | Fix |
|---|---|
| `Required environment variable ... is not set` | Copy `.env.example` to `.env` and fill in all values |
| Google auth browser doesn't open | Run `python main.py` in a terminal with a display; for headless servers use a service account instead |
| Notion page not created | Make sure the integration is connected to your database (database → `...` → Connect to) |
| No Claude conversations found | Claude Code stores history in `~/.claude/projects/`. Check that directory exists |
| Wrong day fetched | Adjust `LOOKBACK_DAYS` in `.env` (default is 1 = yesterday) |
