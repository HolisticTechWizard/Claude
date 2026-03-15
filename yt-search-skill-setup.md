# YouTube Search Skill for Claude Code

Search YouTube directly from Claude Code using `/yt-search`. Returns structured results with titles, channels, view counts, duration, and dates — filtered to the last 6 months by default.

## Prerequisites

Install yt-dlp (the tool that powers the search):

```bash
pip install yt-dlp
```

## Installation

### Step 1: Create the slash command

Create the file `~/.claude/commands/yt-search.md` with the content from this repository's `.claude/commands/yt-search.md`.

Or, if you're in this repository, the command is already available as a project-level skill.

### Step 2: Verify installation

Run the following in Claude Code:

```
/yt-search python tutorials --count 5
```

You should see a formatted table of YouTube search results.

## Usage

```
/yt-search <query> [--count N]
```

### Parameters

| Parameter  | Description                          | Default |
|------------|--------------------------------------|---------|
| `<query>`  | The YouTube search query             | —       |
| `--count N`| Number of results to return          | 10      |

### Examples

```
/yt-search how to use Claude API
/yt-search react hooks tutorial --count 5
/yt-search machine learning 2024 --count 20
```

## What You Get

Each result includes:
- **Title** — Video title
- **Channel** — Uploader/channel name
- **Views** — View count (formatted)
- **Duration** — Video length (MM:SS or HH:MM:SS)
- **Published** — Upload date or relative time
- **URL** — Direct link to the video

Results are filtered to the **last 6 months** by default to keep results relevant and current.

## Troubleshooting

| Issue | Solution |
|-------|----------|
| `yt-dlp: command not found` | Run `pip install yt-dlp` |
| No results returned | Try a broader search query |
| Stale results | Run `pip install --upgrade yt-dlp` to update |
