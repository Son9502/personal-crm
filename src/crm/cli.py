"""Command line entry point: `crm <command>`."""

from __future__ import annotations

import argparse
import sys
from datetime import date
from pathlib import Path

from . import chatdb, config, db, manage, sender, service


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="crm", description="Local-first personal CRM")
    p.add_argument("--today", help="override today's date (YYYY-MM-DD), for testing")
    sub = p.add_subparsers(dest="cmd", required=True)

    sub.add_parser("init", help="create the database or migrate it to the latest schema")
    imp = sub.add_parser("import", help="import contacts from CSV")
    imp.add_argument("csv", type=Path)
    sub.add_parser("plan", help="create drafts for upcoming occasions")
    ls = sub.add_parser("outbox", help="list outbox")
    ls.add_argument("--status", choices=["draft", "approved", "sent", "skipped", "failed"])
    for name in ("approve", "skip"):
        sp = sub.add_parser(name)
        sp.add_argument("id", type=int)
        sp.add_argument("more_ids", type=int, nargs="*")
    ed = sub.add_parser("edit", help="replace a draft's text (returns it to draft)")
    ed.add_argument("id", type=int)
    ed.add_argument("body")
    sub.add_parser("send-due", help="send approved messages that are due")
    sub.add_parser("sync-stats", help="read last-contacted metadata from chat.db")
    st = sub.add_parser("stale", help="people you haven't talked to in N days")
    st.add_argument("--days", type=int, default=90)
    sub.add_parser("run-daily", help="sync + plan + send + digest (for launchd)")
    sub.add_parser("chats", help="list Messages chat ids (to find group ids)")
    sub.add_parser("serve", help="run the local API on 127.0.0.1:8765")
    sub.add_parser("api-token", help="print the token the local API requires")

    contact = sub.add_parser("contact", help="list, add, edit or remove contacts")
    csub = contact.add_subparsers(dest="action", required=True)
    csub.add_parser("list")
    ca = csub.add_parser("add")
    ca.add_argument("name")
    ca.add_argument("handle", help="phone, email, or group chat id (see `crm chats`)")
    ca.add_argument("--group", action="store_true", help="this is a group chat")
    ca.add_argument("--notes")
    ce = csub.add_parser("edit", help="change fields; keeps the contact's history")
    ce.add_argument("id", type=int)
    ce.add_argument("--name")
    ce.add_argument("--handle")
    ce.add_argument("--notes", help='"" clears the notes')
    cr = csub.add_parser("remove", help="delete a contact with its occasions and messages")
    cr.add_argument("id", type=int)
    cr.add_argument("--yes", action="store_true", help="don't ask for confirmation")

    occ = sub.add_parser("occasion", help="list, add, edit or remove occasions")
    osub = occ.add_subparsers(dest="action", required=True)
    ol = osub.add_parser("list")
    ol.add_argument("--contact", type=int, help="only this contact id")
    oa = osub.add_parser(
        "add",
        help="e.g. `occasion add 4 birthday 1995-03-14`, `occasion add 4 holiday Christmas`",
    )
    oa.add_argument("contact_id", type=int)
    oa.add_argument("kind", choices=manage.OCCASION_KINDS)
    oa.add_argument("date", nargs="?", help="YYYY-MM-DD or MM-DD; for holidays, the holiday name")
    oa.add_argument("--label", help="name of a custom occasion, e.g. Graduation")
    oa.add_argument("--lead-days", type=int, default=3, help="days ahead to draft (default 3)")
    oa.add_argument("--template", help="message template, e.g. 'Happy {label}, {first}!'")
    oe = osub.add_parser("edit", help="a date change skips pending messages; `plan` redrafts")
    oe.add_argument("id", type=int)
    oe.add_argument("--date")
    oe.add_argument("--label")
    oe.add_argument("--lead-days", type=int)
    oe.add_argument("--template", help='"" goes back to the default template')
    orm = osub.add_parser("remove", help="pending messages are skipped; sent history is kept")
    orm.add_argument("id", type=int)

    args = p.parse_args(argv)
    settings = config.load()
    today = date.fromisoformat(args.today) if args.today else date.today()

    if args.cmd == "chats":
        print(sender.list_chats())
        return 0
    if args.cmd == "api-token":
        from .api import api_token

        print(api_token(settings))
        return 0
    if args.cmd == "serve":
        from .api import serve

        serve()
        return 0

    conn = db.connect(settings)
    try:
        return _dispatch(args, conn, settings, today)
    except manage.UserError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    finally:
        conn.close()


def _dispatch(args, conn, settings, today) -> int:
    if args.cmd == "init":
        # connect() already applied any pending migrations
        mode = "UNENCRYPTED dev" if settings.insecure_dev else "encrypted"
        print(f"{mode} database at {settings.db_path}, schema v{db.schema_version(conn)}")
    elif args.cmd == "import":
        print(f"Imported {service.import_csv(conn, args.csv)} contacts")
    elif args.cmd == "plan":
        ids = service.plan_drafts(conn, settings, today)
        print(service.digest(conn, ids) or "No new drafts.")
    elif args.cmd == "outbox":
        for r in service.list_outbox(conn, args.status):
            print(f"#{r['id']:<4} {r['send_on']}  {r['status']:<8} {r['name']} [{r['label']}]\n      {r['body']}")
    elif args.cmd in ("approve", "skip"):
        status = "approved" if args.cmd == "approve" else "skipped"
        for i in (args.id, *args.more_ids):
            ok = service.set_status(conn, i, status)
            print(f"#{i}: {status if ok else 'unchanged (wrong state or not found)'}")
    elif args.cmd == "edit":
        ok = service.edit_body(conn, args.id, args.body)
        print(f"#{args.id}: {'updated, re-approve to send' if ok else 'not editable'}")
    elif args.cmd == "send-due":
        sent, failed = service.send_due(conn, settings, today)
        print(f"Sent {sent}, failed {failed}" + (" (dry run)" if settings.dry_run else ""))
    elif args.cmd == "sync-stats":
        print(f"Updated stats for {chatdb.sync_stats(conn, settings)} contacts")
    elif args.cmd == "stale":
        for r in service.stale_contacts(conn, args.days):
            print(f"{r['name']}: last sent {r['last_sent_at'] or 'never'}, last heard {r['last_received_at'] or 'never'}")
    elif args.cmd == "run-daily":
        return _run_daily(conn, settings, today)
    elif args.cmd == "contact":
        return _contact(args, conn)
    elif args.cmd == "occasion":
        return _occasion(args, conn)
    return 0


def _contact(args, conn) -> int:
    if args.action == "list":
        for r in manage.list_contacts(conn):
            notes = f"  ({r['notes']})" if r["notes"] else ""
            print(f"#{r['id']:<4} {r['name']:<24} {r['kind']:<6} {r['handle']:<28} "
                  f"{r['occasions']} occasion(s){notes}")
    elif args.action == "add":
        kind = "group" if args.group else "person"
        new_id = manage.add_contact(conn, args.name, args.handle, kind, args.notes)
        print(f"Added #{new_id} {args.name}. Next: crm occasion add {new_id} birthday MM-DD")
    elif args.action == "edit":
        manage.edit_contact(conn, args.id, name=args.name, handle=args.handle, notes=args.notes)
        print(f"#{args.id}: updated")
    elif args.action == "remove":
        c = manage.get_contact(conn, args.id)
        if not args.yes:
            if not sys.stdin.isatty():
                raise manage.UserError("Not a terminal: add --yes to confirm the removal")
            answer = input(f"Remove {c['name']} with all their occasions and messages, "
                           "including sent history? [y/N] ")
            if answer.strip().lower() not in ("y", "yes"):
                print("Cancelled")
                return 1
        counts = manage.remove_contact(conn, args.id)
        print(f"Removed {counts['name']}: {counts['occasions']} occasion(s), "
              f"{counts['messages']} message(s)")
    return 0


def _occasion(args, conn) -> int:
    if args.action == "list":
        for r in manage.list_occasions(conn, args.contact):
            year = f" ({r['year']})" if r["year"] else ""
            template = "  custom template" if r["template"] else ""
            print(f"#{r['id']:<4} {r['name']:<24} {r['kind']:<11} {r['label']:<18} "
                  f"{r['month']:02d}-{r['day']:02d}{year}  lead {r['lead_days']}d{template}")
    elif args.action == "add":
        new_id = manage.add_occasion(
            conn, args.contact_id, args.kind, args.date,
            label=args.label, lead_days=args.lead_days, template=args.template,
        )
        print(f"Added occasion #{new_id}")
    elif args.action == "edit":
        retired = manage.edit_occasion(
            conn, args.id, when=args.date, label=args.label,
            lead_days=args.lead_days, template=args.template,
        )
        extra = f"; {retired} pending message(s) skipped, run `crm plan` to redraft" if retired else ""
        print(f"Occasion #{args.id}: updated{extra}")
    elif args.action == "remove":
        retired = manage.remove_occasion(conn, args.id)
        extra = f"; {retired} pending message(s) skipped" if retired else ""
        print(f"Occasion #{args.id}: removed{extra}")
    return 0


def _run_daily(conn, settings, today) -> int:
    try:
        chatdb.sync_stats(conn, settings)
    except Exception as exc:  # non-fatal: no Full Disk Access, not on a Mac, etc.
        print(f"stats sync skipped: {exc}", file=sys.stderr)
    new_ids = service.plan_drafts(conn, settings, today)
    sent, failed = service.send_due(conn, settings, today)
    message = service.digest(conn, new_ids)
    if failed:
        message += f"\n{failed} message(s) failed to send: run `crm outbox --status failed`."
    if message.strip():
        print(message)
        if settings.my_handle:  # remind yourself by text
            try:
                sender.send("person", settings.my_handle, message, dry_run=settings.dry_run)
            except Exception as exc:
                print(f"digest text failed: {exc}", file=sys.stderr)
    print(f"Sent {sent}, failed {failed}" + (" (dry run)" if settings.dry_run else ""))
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
