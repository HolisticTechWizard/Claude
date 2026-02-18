"""
Personal CRM CLI

Commands:
  crm init              – Create/migrate the database
  crm auth google       – Authenticate with Google (Gmail + Calendar)
  crm auth box          – Authenticate with Box
  crm sync              – Scan Gmail, Calendar, Box and rebuild embeddings
  crm query <text>      – Natural-language contact search
  crm contacts          – List all contacts
  crm contact <id|email>– View a full contact profile
  crm edit <id|email>   – Edit contact fields
  crm health            – Relationship health report
  crm reminders         – List active reminders
  crm reminder add      – Create a follow-up reminder
  crm reminder snooze   – Snooze a reminder
  crm reminder done     – Mark a reminder complete
  crm duplicates        – Show duplicate suggestions
  crm merge             – Merge two contacts
"""

import sys
import click
from datetime import date

from rich.console import Console
from rich.table import Table
from rich.panel import Panel
from rich.text import Text
from rich import box as richbox
from rich.progress import (
    Progress,
    SpinnerColumn,
    TextColumn,
    BarColumn,
    TaskProgressColumn,
)

console = Console()


# ─────────────────────────────────────────────────────────────────────────────
# Helpers
# ─────────────────────────────────────────────────────────────────────────────

def _health_style(score: float) -> str:
    if score >= 80:
        return "bright_green"
    elif score >= 60:
        return "green"
    elif score >= 40:
        return "yellow"
    elif score >= 20:
        return "dark_orange"
    else:
        return "red"


def _health_bar(score: float, width: int = 10) -> str:
    filled = round(score / 100 * width)
    return "█" * filled + "░" * (width - filled)


def _find_contact(identifier: str):
    """Look up a contact by id, email, or name fragment."""
    from crm.database import db
    with db() as conn:
        # Try numeric id first
        if identifier.isdigit():
            row = conn.execute(
                "SELECT * FROM contacts WHERE id = ? AND is_noise = 0",
                (int(identifier),),
            ).fetchone()
            if row:
                return dict(row)

        # Try exact email
        row = conn.execute(
            "SELECT * FROM contacts WHERE email = ? AND is_noise = 0",
            (identifier.lower(),),
        ).fetchone()
        if row:
            return dict(row)

        # Try name fragment
        rows = conn.execute(
            "SELECT * FROM contacts WHERE name LIKE ? AND is_noise = 0 LIMIT 5",
            (f"%{identifier}%",),
        ).fetchall()
        if len(rows) == 1:
            return dict(rows[0])
        if len(rows) > 1:
            console.print(f"[yellow]Multiple contacts match '{identifier}':[/yellow]")
            for r in rows:
                console.print(f"  [{r['id']}] {r['name']} <{r['email']}>")
            return None

    return None


# ─────────────────────────────────────────────────────────────────────────────
# CLI root
# ─────────────────────────────────────────────────────────────────────────────

@click.group()
def cli():
    """Personal CRM – relationship intelligence from Gmail, Calendar & Box."""


# ─────────────────────────────────────────────────────────────────────────────
# init
# ─────────────────────────────────────────────────────────────────────────────

@cli.command()
def init():
    """Initialize (or migrate) the SQLite database."""
    from crm.database import init_db, DB_PATH
    init_db()
    console.print(f"[green]Database ready:[/green] {DB_PATH}")


# ─────────────────────────────────────────────────────────────────────────────
# auth
# ─────────────────────────────────────────────────────────────────────────────

@cli.group()
def auth():
    """Manage OAuth authentication."""


@auth.command("google")
def auth_google():
    """Authenticate with Google (Gmail + Calendar)."""
    from crm.auth.google import get_credentials
    try:
        creds = get_credentials()
        console.print("[green]Google authentication successful.[/green]")
        console.print(f"Token saved to: {creds.token[:8]}…")
    except FileNotFoundError as exc:
        console.print(f"[red]{exc}[/red]")
        sys.exit(1)


@auth.command("box")
@click.option("--client-id", prompt="Box client ID")
@click.option("--client-secret", prompt="Box client secret", hide_input=True)
def auth_box(client_id, client_secret):
    """Authenticate with Box to enable document linking."""
    from crm.auth.box import authenticate_box
    try:
        authenticate_box(client_id, client_secret)
    except Exception as exc:
        console.print(f"[red]Box auth failed: {exc}[/red]")
        sys.exit(1)


# ─────────────────────────────────────────────────────────────────────────────
# sync
# ─────────────────────────────────────────────────────────────────────────────

@cli.command()
@click.option("--gmail/--no-gmail", default=True, show_default=True, help="Scan Gmail")
@click.option("--calendar/--no-calendar", default=True, show_default=True, help="Scan Calendar")
@click.option("--box/--no-box", default=False, show_default=True, help="Link Box docs")
@click.option("--skip-embeddings", is_flag=True, help="Skip rebuilding vector embeddings")
def sync(gmail, calendar, box, skip_embeddings):
    """Sync contacts from Gmail, Calendar, and optionally Box."""
    from crm.database import init_db
    from crm.scoring.health import refresh_all_scores
    from crm.embeddings.embedder import rebuild_embeddings

    init_db()

    with Progress(
        SpinnerColumn(),
        TextColumn("[progress.description]{task.description}"),
        console=console,
        transient=False,
    ) as progress:

        if gmail:
            from crm.scanners.gmail import scan_gmail
            task = progress.add_task("Scanning Gmail…", total=None)
            count = scan_gmail(
                lambda n: progress.update(task, description=f"Scanning Gmail… {n} emails")
            )
            progress.update(task, description=f"[green]Gmail:[/green] {count} emails processed")
            progress.stop_task(task)

        if calendar:
            from crm.scanners.calendar import scan_calendar
            task = progress.add_task("Scanning Calendar…", total=None)
            count = scan_calendar(
                lambda n: progress.update(task, description=f"Scanning Calendar… {n} events")
            )
            progress.update(
                task, description=f"[green]Calendar:[/green] {count} events processed"
            )
            progress.stop_task(task)

        if box:
            from crm.scanners.box import scan_box
            task = progress.add_task("Linking Box documents…", total=None)
            count = scan_box(
                lambda i, t: progress.update(
                    task, description=f"Linking Box docs… {i}/{t} contacts"
                )
            )
            progress.update(task, description=f"[green]Box:[/green] {count} document links added")
            progress.stop_task(task)

        task = progress.add_task("Refreshing health scores…", total=None)
        n = refresh_all_scores()
        progress.update(task, description=f"[green]Health:[/green] {n} scores updated")
        progress.stop_task(task)

        if not skip_embeddings:
            task = progress.add_task("Building vector embeddings…", total=None)
            try:
                n = rebuild_embeddings()
                progress.update(
                    task, description=f"[green]Embeddings:[/green] {n} contacts indexed"
                )
            except ImportError as exc:
                progress.update(task, description=f"[yellow]Embeddings skipped:[/yellow] {exc}")
            progress.stop_task(task)

    console.print("\n[bold green]Sync complete.[/bold green]")


# ─────────────────────────────────────────────────────────────────────────────
# query
# ─────────────────────────────────────────────────────────────────────────────

@cli.command()
@click.argument("query_text")
@click.option("--limit", "-n", default=10, show_default=True, help="Max results")
def query(query_text, limit):
    """Search contacts with natural language.\n
    \b
    Examples:
      crm query "who do I know at NVIDIA?"
      crm query "who haven't I talked to in a while?"
      crm query "engineers I met recently"
    """
    from crm.query.engine import search

    results = search(query_text, top_k=limit)

    if not results:
        console.print("[yellow]No matching contacts found.[/yellow]")
        return

    tbl = Table(
        "ID", "Name", "Company", "Role", "Last Contact", "Health",
        box=richbox.SIMPLE_HEAD,
        show_header=True,
        header_style="bold",
    )
    for r in results:
        days = r.get("days_since_contact")
        last = f"{r['last_interaction']} ({days}d ago)" if days is not None else (r.get("last_interaction") or "—")
        score = r.get("health_score") or 0
        color = _health_style(score)
        tbl.add_row(
            str(r["id"]),
            r.get("name") or "—",
            r.get("company") or "—",
            r.get("role") or "—",
            last,
            Text(f"{score:.0f} {_health_bar(score, 6)}", style=color),
        )

    console.print(tbl)
    console.print(f"[dim]{len(results)} result(s) for:[/dim] {query_text}")


# ─────────────────────────────────────────────────────────────────────────────
# contacts
# ─────────────────────────────────────────────────────────────────────────────

@cli.command()
@click.option("--limit", "-n", default=50, show_default=True)
@click.option("--company", "-c", default=None, help="Filter by company (substring)")
@click.option("--sort", type=click.Choice(["health", "recent", "name", "count"]),
              default="health", show_default=True)
@click.option("--show-noise", is_flag=True, help="Include filtered senders")
def contacts(limit, company, sort, show_noise):
    """List contacts."""
    from crm.database import db

    order_map = {
        "health": "c.health_score DESC",
        "recent": "c.last_interaction DESC NULLS LAST",
        "name": "c.name ASC NULLS LAST",
        "count": "c.interaction_count DESC",
    }

    with db() as conn:
        where = "c.is_noise = 0 AND c.merged_into IS NULL"
        if show_noise:
            where = "c.merged_into IS NULL"
        params: list = []
        if company:
            where += " AND c.company LIKE ?"
            params.append(f"%{company}%")
        params.append(limit)

        rows = conn.execute(
            f"""
            SELECT c.*,
                   CAST(julianday('now') - julianday(c.last_interaction) AS INTEGER)
                       AS days_since_contact
            FROM contacts c
            WHERE {where}
            ORDER BY {order_map[sort]}
            LIMIT ?
            """,
            params,
        ).fetchall()

    if not rows:
        console.print("[yellow]No contacts found.[/yellow]")
        return

    tbl = Table(
        "ID", "Name", "Email", "Company", "Role", "Last Contact", "Interactions", "Health",
        box=richbox.SIMPLE_HEAD,
        show_header=True,
        header_style="bold",
    )
    for r in rows:
        days = r["days_since_contact"]
        last = f"{r['last_interaction']} ({days}d)" if days is not None else (r["last_interaction"] or "—")
        score = r["health_score"] or 0
        color = _health_style(score)
        tbl.add_row(
            str(r["id"]),
            r["name"] or "—",
            r["email"],
            r["company"] or "—",
            r["role"] or "—",
            last,
            str(r["interaction_count"]),
            Text(f"{score:.0f}", style=color),
        )

    console.print(tbl)
    console.print(f"[dim]{len(rows)} contact(s)[/dim]")


# ─────────────────────────────────────────────────────────────────────────────
# contact (profile view)
# ─────────────────────────────────────────────────────────────────────────────

@cli.command()
@click.argument("identifier")
def contact(identifier):
    """View a full contact profile (use ID, email, or name fragment)."""
    from crm.processors.profile_builder import build_profile
    from crm.scoring.health import health_label

    c = _find_contact(identifier)
    if not c:
        console.print(f"[red]Contact '{identifier}' not found.[/red]")
        sys.exit(1)

    profile = build_profile(c["id"])
    ct = profile["contact"]
    score = ct["health_score"] or 0
    label, color = health_label(score)

    # Header panel
    header_lines = []
    if ct["name"]:
        header_lines.append(f"[bold]{ct['name']}[/bold]  <{ct['email']}>")
    else:
        header_lines.append(f"[bold]{ct['email']}[/bold]")

    if ct["role"] or ct["company"]:
        job = " · ".join(filter(None, [ct["role"], ct["company"]]))
        header_lines.append(f"[dim]{job}[/dim]")

    how = ct["how_known"] or "unknown"
    first = ct["first_seen"] or "?"
    header_lines.append(
        f"Known via [cyan]{how}[/cyan]  ·  first seen [cyan]{first}[/cyan]"
    )
    header_lines.append(
        f"Health: [{color}]{score:.0f}/100 – {label}  {_health_bar(score)}[/{color}]"
    )
    header_lines.append(
        f"Interactions: [cyan]{ct['interaction_count']}[/cyan]  "
        f"(emails: {ct['email_count']}, meetings: {ct['meeting_count']})"
    )
    if ct["last_interaction"]:
        header_lines.append(f"Last contact: [cyan]{ct['last_interaction']}[/cyan]")
    if ct["notes"]:
        header_lines.append(f"\n[italic]{ct['notes']}[/italic]")

    console.print(Panel("\n".join(header_lines), title="Contact Profile", border_style="blue"))

    # Recent interactions
    if profile["interactions"]:
        console.print("\n[bold]Recent Interactions[/bold]")
        tbl = Table("Date", "Type", "Subject", box=richbox.SIMPLE, show_header=True)
        for i in profile["interactions"][:15]:
            icon = {"email_sent": "→", "email_received": "←", "meeting": "◆"}.get(
                i["type"], "·"
            )
            tbl.add_row(i["date"], f"{icon} {i['type']}", i["subject"] or "—")
        console.print(tbl)

    # Active reminders
    if profile["reminders"]:
        console.print("\n[bold]Reminders[/bold]")
        for r in profile["reminders"]:
            status_color = {"pending": "yellow", "snoozed": "cyan"}.get(r["status"], "green")
            due = r["due_date"] or "no date"
            snooze = f"  (snoozed until {r['snoozed_until']})" if r["status"] == "snoozed" else ""
            console.print(
                f"  [{status_color}][{r['id']}][/{status_color}] "
                f"{r['title']}  [dim]due: {due}{snooze}[/dim]"
            )

    # Box documents
    if profile["documents"]:
        console.print("\n[bold]Box Documents[/bold]")
        for d in profile["documents"]:
            console.print(f"  [link={d['url']}]{d['name']}[/link]  [dim]({d['file_type']})[/dim]")


# ─────────────────────────────────────────────────────────────────────────────
# edit
# ─────────────────────────────────────────────────────────────────────────────

@cli.command()
@click.argument("identifier")
@click.option("--name", default=None, help="Set display name")
@click.option("--company", default=None, help="Set company")
@click.option("--role", default=None, help="Set job title/role")
@click.option("--notes", default=None, help="Set free-text notes")
@click.option("--how-known", default=None, help="Set how known (email/meeting/both/…)")
def edit(identifier, name, company, role, notes, how_known):
    """Edit contact fields."""
    from crm.database import db
    from crm.embeddings.embedder import rebuild_embeddings

    c = _find_contact(identifier)
    if not c:
        console.print(f"[red]Contact '{identifier}' not found.[/red]")
        sys.exit(1)

    updates, vals = [], []
    for field, value in [("name", name), ("company", company), ("role", role),
                         ("notes", notes), ("how_known", how_known)]:
        if value is not None:
            updates.append(f"{field} = ?")
            vals.append(value)

    if not updates:
        console.print("[yellow]Nothing to update – pass at least one option.[/yellow]")
        return

    updates.append("updated_at = datetime('now')")
    vals.append(c["id"])

    with db() as conn:
        conn.execute(
            f"UPDATE contacts SET {', '.join(updates)} WHERE id = ?", vals
        )

    rebuild_embeddings([c["id"]])
    console.print(f"[green]Updated contact {c['id']} ({c['email']})[/green]")


# ─────────────────────────────────────────────────────────────────────────────
# health
# ─────────────────────────────────────────────────────────────────────────────

@cli.command()
@click.option("--threshold", default=60.0, show_default=True,
              help="Health score below which contacts are flagged")
@click.option("--limit", "-n", default=25, show_default=True)
def health(threshold, limit):
    """Show relationship health report – contacts needing attention."""
    from crm.scoring.health import get_stale_contacts, health_label, refresh_all_scores

    refresh_all_scores()
    stale = get_stale_contacts(threshold=threshold, limit=limit)

    if not stale:
        console.print("[green]All relationships are healthy![/green]")
        return

    console.print(
        Panel(
            f"Contacts with health score below [bold]{threshold:.0f}[/bold]",
            title="Relationship Health Report",
            border_style="yellow",
        )
    )

    tbl = Table(
        "ID", "Name", "Company", "Last Contact", "Days Ago", "Score", "Status",
        box=richbox.SIMPLE_HEAD,
        show_header=True,
        header_style="bold",
    )
    for r in stale:
        score = r["health_score"] or 0
        label, color = health_label(score)
        days = r["days_since_contact"] or "?"
        tbl.add_row(
            str(r["id"]),
            r["name"] or "—",
            r["company"] or "—",
            r["last_interaction"] or "—",
            str(days),
            Text(f"{score:.0f}", style=color),
            Text(label, style=color),
        )

    console.print(tbl)
    console.print(
        f"\n[dim]Tip: run [bold]crm reminder add[/bold] to schedule a follow-up.[/dim]"
    )


# ─────────────────────────────────────────────────────────────────────────────
# reminders
# ─────────────────────────────────────────────────────────────────────────────

@cli.command()
@click.option("--all", "show_all", is_flag=True, help="Include completed reminders")
def reminders(show_all):
    """List follow-up reminders."""
    from crm.reminders.manager import get_all

    rows = get_all(include_done=show_all)
    if not rows:
        console.print("[green]No reminders.[/green]")
        return

    tbl = Table(
        "ID", "Contact", "Title", "Due", "Status",
        box=richbox.SIMPLE_HEAD,
        show_header=True,
        header_style="bold",
    )
    status_color = {"pending": "yellow", "snoozed": "cyan", "done": "green"}

    for r in rows:
        contact_str = r["contact_name"] or r["contact_email"]
        if r["contact_company"]:
            contact_str += f" ({r['contact_company']})"
        due = r["due_date"] or "—"
        if r["status"] == "snoozed" and r["snoozed_until"]:
            due = f"snoozed → {r['snoozed_until']}"
        sc = status_color.get(r["status"], "white")
        tbl.add_row(
            str(r["id"]),
            contact_str,
            r["title"],
            due,
            Text(r["status"], style=sc),
        )

    console.print(tbl)


@cli.group("reminder")
def reminder_group():
    """Manage individual reminders."""


@reminder_group.command("add")
@click.argument("identifier")
@click.argument("title")
@click.option("--due", default=None, help="Due date (YYYY-MM-DD)")
def reminder_add(identifier, title, due):
    """Add a reminder for a contact.\n
    \b
    Example:
      crm reminder add john@example.com "Follow up on proposal" --due 2025-03-01
    """
    from crm.reminders.manager import add

    c = _find_contact(identifier)
    if not c:
        console.print(f"[red]Contact '{identifier}' not found.[/red]")
        sys.exit(1)

    rid = add(c["id"], title, due)
    name = c.get("name") or c["email"]
    console.print(f"[green]Reminder #{rid} created for {name}.[/green]")


@reminder_group.command("snooze")
@click.argument("reminder_id", type=int)
@click.option("--days", "-d", default=7, show_default=True, help="Snooze for N days")
def reminder_snooze(reminder_id, days):
    """Snooze a reminder."""
    from crm.reminders.manager import snooze
    snooze(reminder_id, days)
    console.print(f"[cyan]Reminder #{reminder_id} snoozed for {days} days.[/cyan]")


@reminder_group.command("done")
@click.argument("reminder_id", type=int)
def reminder_done(reminder_id):
    """Mark a reminder as completed."""
    from crm.reminders.manager import complete
    complete(reminder_id)
    console.print(f"[green]Reminder #{reminder_id} marked as done.[/green]")


@reminder_group.command("delete")
@click.argument("reminder_id", type=int)
@click.confirmation_option(prompt="Delete this reminder?")
def reminder_delete(reminder_id):
    """Permanently delete a reminder."""
    from crm.reminders.manager import delete
    delete(reminder_id)
    console.print(f"[red]Reminder #{reminder_id} deleted.[/red]")


# ─────────────────────────────────────────────────────────────────────────────
# duplicates
# ─────────────────────────────────────────────────────────────────────────────

@cli.command()
@click.option("--scan/--no-scan", default=True, show_default=True,
              help="Re-scan for new duplicates before displaying")
def duplicates(scan):
    """Show duplicate contact suggestions."""
    from crm.processors.deduplicator import find_duplicates, get_pending_duplicates

    if scan:
        with console.status("Scanning for duplicates…"):
            found = find_duplicates()
        if found:
            console.print(f"[yellow]{len(found)} new duplicate suggestion(s) found.[/yellow]")

    rows = get_pending_duplicates()
    if not rows:
        console.print("[green]No duplicate suggestions.[/green]")
        return

    tbl = Table(
        "Sug ID", "Contact A", "Contact B", "Score", "Reason",
        box=richbox.SIMPLE_HEAD,
        show_header=True,
        header_style="bold",
    )
    for r in rows:
        a = f"[{r['contact_id_a']}] {r['name_a'] or ''} <{r['email_a']}>"
        b = f"[{r['contact_id_b']}] {r['name_b'] or ''} <{r['email_b']}>"
        tbl.add_row(
            str(r["id"]),
            a,
            b,
            f"{r['similarity_score']:.0%}",
            r["reason"] or "—",
        )

    console.print(tbl)
    console.print(
        "\n[dim]Use [bold]crm merge <id_a> <id_b>[/bold] to merge, "
        "or [bold]crm dismiss <sug_id>[/bold] to ignore.[/dim]"
    )


@cli.command()
@click.argument("suggestion_id", type=int)
def dismiss(suggestion_id):
    """Dismiss a duplicate suggestion (mark as not the same person)."""
    from crm.processors.deduplicator import dismiss_duplicate
    dismiss_duplicate(suggestion_id)
    console.print(f"[cyan]Suggestion #{suggestion_id} dismissed.[/cyan]")


# ─────────────────────────────────────────────────────────────────────────────
# merge
# ─────────────────────────────────────────────────────────────────────────────

@cli.command()
@click.argument("primary_id", type=int)
@click.argument("secondary_id", type=int)
@click.confirmation_option(prompt="Merge these contacts? This cannot be undone.")
def merge(primary_id, secondary_id):
    """Merge SECONDARY_ID into PRIMARY_ID (primary's data takes precedence)."""
    from crm.processors.deduplicator import merge_contacts
    from crm.embeddings.embedder import rebuild_embeddings

    merge_contacts(primary_id, secondary_id)
    rebuild_embeddings([primary_id])
    console.print(
        f"[green]Contact #{secondary_id} merged into #{primary_id}.[/green]"
    )


# ─────────────────────────────────────────────────────────────────────────────
# stats
# ─────────────────────────────────────────────────────────────────────────────

@cli.command()
def stats():
    """Show CRM statistics."""
    from crm.database import db, DB_PATH
    with db() as conn:
        total = conn.execute(
            "SELECT COUNT(*) AS n FROM contacts WHERE is_noise = 0 AND merged_into IS NULL"
        ).fetchone()["n"]
        noise = conn.execute(
            "SELECT COUNT(*) AS n FROM contacts WHERE is_noise = 1"
        ).fetchone()["n"]
        meetings = conn.execute(
            "SELECT COUNT(*) AS n FROM contacts WHERE meeting_count > 0 AND is_noise = 0"
        ).fetchone()["n"]
        interactions = conn.execute(
            "SELECT COUNT(*) AS n FROM interactions"
        ).fetchone()["n"]
        reminders_due = conn.execute(
            "SELECT COUNT(*) AS n FROM reminders WHERE status = 'pending'"
        ).fetchone()["n"]
        stale = conn.execute(
            "SELECT COUNT(*) AS n FROM contacts WHERE health_score < 40 AND is_noise = 0 AND merged_into IS NULL"
        ).fetchone()["n"]

    tbl = Table(box=richbox.SIMPLE, show_header=False)
    tbl.add_column("Metric", style="bold")
    tbl.add_column("Value", justify="right")
    tbl.add_row("Total contacts", str(total))
    tbl.add_row("Met in person (calendar)", str(meetings))
    tbl.add_row("Interactions logged", str(interactions))
    tbl.add_row("Noise senders filtered", str(noise))
    tbl.add_row("Stale relationships (score < 40)", Text(str(stale), style="yellow" if stale else "green"))
    tbl.add_row("Pending reminders", Text(str(reminders_due), style="yellow" if reminders_due else "green"))
    tbl.add_row("Database", str(DB_PATH))

    console.print(Panel(tbl, title="CRM Stats", border_style="blue"))


# ─────────────────────────────────────────────────────────────────────────────
# Entry point
# ─────────────────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    cli()
