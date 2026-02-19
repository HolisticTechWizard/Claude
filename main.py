#!/usr/bin/env python3
"""
Daily Debrief – entry point.

Usage:
    python main.py               # Run debrief for yesterday and push to Notion
    python main.py --days 2      # Run for 2 days ago
    python main.py --schedule    # Start the 10 PM nightly scheduler (blocking)
    python main.py --install-cron # Print the cron line to add to crontab
"""
import argparse
import logging
import sys

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
log = logging.getLogger(__name__)


def run_debrief(days_ago: int = 1) -> None:
    from src.calendar_client import fetch_calendar_events
    from src.gmail_client import fetch_emails
    from src.claude_history import fetch_claude_conversations
    from src.debrief_generator import generate_debrief
    from src.notion_writer import write_debrief_to_notion

    log.info("Fetching calendar events…")
    events = fetch_calendar_events(days_ago=days_ago)
    log.info("Found %d calendar events.", len(events))

    log.info("Fetching emails…")
    emails = fetch_emails(days_ago=days_ago)
    log.info(
        "Found %d received, %d sent emails.",
        len(emails.get("received", [])),
        len(emails.get("sent", [])),
    )

    log.info("Reading Claude conversation history…")
    conversations = fetch_claude_conversations(days_ago=days_ago)
    log.info("Found %d conversations.", len(conversations))

    log.info("Generating debrief with Claude AI…")
    debrief_text = generate_debrief(
        events=events,
        emails=emails,
        conversations=conversations,
        days_ago=days_ago,
    )
    log.info("Debrief generated (%d chars).", len(debrief_text))

    log.info("Writing to Notion…")
    page_url = write_debrief_to_notion(
        debrief_text=debrief_text,
        events=events,
        emails=emails,
        conversations=conversations,
        days_ago=days_ago,
    )

    log.info("Done! Notion page: %s", page_url)
    print(f"\nDaily debrief saved to Notion:\n{page_url}\n")


def main() -> None:
    parser = argparse.ArgumentParser(description="Daily Debrief – calendar, email & AI summary → Notion")
    parser.add_argument(
        "--days",
        type=int,
        default=1,
        help="How many days ago to debrief (default: 1 = yesterday)",
    )
    parser.add_argument(
        "--schedule",
        action="store_true",
        help="Start the 10 PM nightly scheduler (runs forever)",
    )
    parser.add_argument(
        "--install-cron",
        action="store_true",
        help="Print the crontab entry you should add to run nightly",
    )
    args = parser.parse_args()

    if args.install_cron:
        from src.scheduler import cron_entry
        print("\nAdd the following line to your crontab (run: crontab -e):\n")
        print(cron_entry())
        print()
        return

    if args.schedule:
        from src.scheduler import start_scheduler
        start_scheduler()
        return

    run_debrief(days_ago=args.days)


if __name__ == "__main__":
    main()
