"""Command line entry point: `crm <command>`."""

from __future__ import annotations

import argparse
import sys
from datetime import date
from pathlib import Path

from . import chatdb, config, db, sender, service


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
