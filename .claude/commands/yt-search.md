---
description: "Search YouTube and return structured video results"
argument-hint: "<query> [--count N]"
allowed-tools:
  - Bash
---

Search YouTube for: $ARGUMENTS

## Instructions

1. Parse the arguments:
   - Extract the search query (everything before `--count` if present)
   - Extract the optional `--count N` parameter (default: 10)

2. Run the following `yt-dlp` command to search YouTube:

```bash
yt-dlp "ytsearch<count>:<query>" \
  --dump-json \
  --no-download \
  --flat-playlist \
  --match-filter "upload_date>=$(date -d '6 months ago' +%Y%m%d)" \
  2>/dev/null
```

3. Parse the JSON output and present results in a clean table format with these columns:
   - **#** (result number)
   - **Title** (video title, truncated to 60 chars if needed)
   - **Channel** (uploader name)
   - **Views** (formatted with commas or K/M suffixes)
   - **Duration** (formatted as MM:SS or HH:MM:SS)
   - **Published** (relative date like "2 weeks ago" or the upload date)
   - **URL** (full YouTube video URL)

4. After the table, show a summary line: `Found N results for "<query>" (filtered to last 6 months)`

## Error Handling

- If `yt-dlp` is not installed, tell the user to install it with `pip install yt-dlp`
- If no results are found, inform the user and suggest broadening the query
- If the command fails, show the error and suggest checking network connectivity

## Output Format Example

```
| # | Title                        | Channel       | Views  | Duration | Published     | URL                                    |
|---|------------------------------|---------------|--------|----------|---------------|----------------------------------------|
| 1 | How to build a CLI tool...   | TechChannel   | 125K   | 12:34    | 2 weeks ago   | https://youtube.com/watch?v=xxxxx      |
| 2 | Advanced Python scripting... | CodeAcademy   | 89K    | 25:10    | 1 month ago   | https://youtube.com/watch?v=yyyyy      |
```
