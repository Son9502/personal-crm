"""Local HTTP API for a future UI. Bound to 127.0.0.1 only. Try it at http://127.0.0.1:8765/docs

Locked down because any website open in your browser can send requests to localhost:
- Every data route needs the X-CRM-Token header. The token is CRM_API_TOKEN if set,
  otherwise a random one kept in the Keychain (`crm api-token` prints it).
- Requests whose Host isn't localhost are rejected, which blocks DNS rebinding (a
  malicious site pointing its own domain at 127.0.0.1 to read responses).
- Requests carrying an Origin header from anywhere but this server are rejected, so a
  web page can't trigger approvals, even "blind" ones it can't read the answer to.
"""

from __future__ import annotations

import re
import secrets
from datetime import date
from typing import Literal

from fastapi import Depends, FastAPI, HTTPException, Request, Security
from fastapi.responses import JSONResponse
from fastapi.security import APIKeyHeader
from pydantic import BaseModel, Field

from . import config, db, manage, messages, service, tags
from .config import Settings
from .errors import UserError

HOST = "127.0.0.1"
_NOT_FOUND = re.compile(r"^No (contact|holiday|tag|message|written message|occasion) [#']")
PORT = 8765
ALLOWED_HOSTS = {"127.0.0.1", "localhost"}


class BodyEdit(BaseModel):
    body: str


class HolidayIn(BaseModel):
    """Exactly one of date (MM-DD), rule ("4th thu nov") or listed (YYYY-MM-DD list)."""
    name: str
    date: str | None = None
    rule: str | None = None
    listed: list[str] | None = None
    greeting: str | None = None
    lead_days: int = 3


class HolidayEdit(BaseModel):
    name: str | None = None
    greeting: str | None = None
    date: str | None = None
    rule: str | None = None
    listed: bool = False
    add_dates: list[str] = []
    remove_years: list[int] = []
    lead_days: int | None = None


class TagList(BaseModel):
    tags: list[str] = Field(min_length=1)


class ContactIds(BaseModel):
    contact_ids: list[int] = Field(min_length=1)


class ContactId(BaseModel):
    contact_id: int


class TagRename(BaseModel):
    name: str


class MessageIn(BaseModel):
    """Exactly one of contact_id, tag or pool=true."""
    holiday: str
    body: str
    contact_id: int | None = None
    tag: str | None = None
    pool: bool = False
    year: int | None = None


class PoolImport(BaseModel):
    holiday: str
    text: str


class Choose(BaseModel):
    tag: str


class Bulk(BaseModel):
    """preview=true lists what would change without changing it."""
    action: Literal["approve", "skip"]
    holiday: str | None = None
    tag: str | None = None
    source: Literal["personal", "tag", "pool", "default"] | None = None
    include_flagged: bool = False
    preview: bool = False


def _holiday_dict(h, count=None, tag_names=(), today=None) -> dict:
    nxt = h.next_on(today or date.today())
    out = {"id": h.id, "name": h.name, "rule": h.rule, "when": h.describe(),
           "next": nxt.isoformat() if nxt else None, "greeting": h.greeting,
           "lead_days": h.lead_days, "tags": list(tag_names),
           "listed_dates": [d.isoformat() for _, d in sorted(h.dates.items())]}
    if count is not None:
        out["contacts"] = count
    return out


def api_token(settings: Settings) -> str:
    return settings.api_token or db.get_or_create_secret(db.KEYRING_API_TOKEN)


def create_app(settings: Settings, token: str) -> FastAPI:
    app = FastAPI(title="personal-crm", version="0.1.0")
    allowed_origins = {f"http://{h}:{PORT}" for h in ALLOWED_HOSTS}

    @app.middleware("http")
    async def reject_foreign_requests(request: Request, call_next):
        host = (request.headers.get("host") or "").rsplit(":", 1)[0]
        if host not in ALLOWED_HOSTS:
            return JSONResponse({"detail": "bad host"}, status_code=403)
        origin = request.headers.get("origin")
        if origin is not None and origin not in allowed_origins:
            return JSONResponse({"detail": "cross-origin requests are not allowed"}, status_code=403)
        return await call_next(request)

    # An API key scheme (not a plain header) so /docs has an Authorize button.
    token_header = APIKeyHeader(name="X-CRM-Token", auto_error=False,
                                description="Run `crm api-token` and paste the result")

    def check_token(x_crm_token: str | None = Security(token_header)):
        if x_crm_token is None or not secrets.compare_digest(x_crm_token, token):
            raise HTTPException(status_code=401, detail="missing or bad X-CRM-Token")

    def get_conn():
        conn = db.connect(settings)
        try:
            yield conn
        finally:
            conn.close()

    guarded = [Depends(check_token)]

    @app.exception_handler(UserError)
    async def user_error(request: Request, exc: UserError):
        # Same messages as the CLI. "No holiday 'x'" / "No contact #4" etc. -> 404
        status = 404 if _NOT_FOUND.match(str(exc)) else 400
        return JSONResponse({"detail": str(exc)}, status_code=status)

    @app.get("/outbox", dependencies=guarded)
    def outbox(status: str | None = None, conn=Depends(get_conn)):
        return [dict(r) for r in service.list_outbox(conn, status)]

    @app.post("/outbox/{outbox_id}/approve", dependencies=guarded)
    def approve(outbox_id: int, conn=Depends(get_conn)):
        if not service.set_status(conn, outbox_id, "approved"):
            raise HTTPException(409, "not in an approvable state")
        return {"ok": True}

    @app.post("/outbox/{outbox_id}/skip", dependencies=guarded)
    def skip(outbox_id: int, conn=Depends(get_conn)):
        if not service.set_status(conn, outbox_id, "skipped"):
            raise HTTPException(409, "not in a skippable state")
        return {"ok": True}

    @app.patch("/outbox/{outbox_id}", dependencies=guarded)
    def edit(outbox_id: int, payload: BodyEdit, conn=Depends(get_conn)):
        if not service.edit_body(conn, outbox_id, payload.body):
            raise HTTPException(409, "not editable")
        return {"ok": True}

    @app.post("/outbox/{outbox_id}/redraft", dependencies=guarded)
    def redraft(outbox_id: int, conn=Depends(get_conn)):
        return {"body": messages.redraft(conn, outbox_id, settings)}

    @app.post("/outbox/{outbox_id}/reroll", dependencies=guarded)
    def reroll(outbox_id: int, conn=Depends(get_conn)):
        return {"body": messages.redraft(conn, outbox_id, settings, reroll=True)}

    @app.post("/outbox/{outbox_id}/choose", dependencies=guarded)
    def choose(outbox_id: int, payload: Choose, conn=Depends(get_conn)):
        return {"body": messages.choose(conn, outbox_id, payload.tag, settings)}

    @app.post("/outbox/bulk", dependencies=guarded)
    def bulk(payload: Bulk, conn=Depends(get_conn)):
        rows, flagged = service.bulk_targets(
            conn, payload.action, holiday=payload.holiday, tag=payload.tag,
            source=payload.source, include_flagged=payload.include_flagged)
        changed = 0
        if not payload.preview:
            status = "approved" if payload.action == "approve" else "skipped"
            changed = sum(service.set_status(conn, r["id"], status) for r in rows)
        return {"matched": [dict(r) for r in rows], "left_out": [dict(r) for r in flagged],
                "changed": changed}

    # ----- contacts -----

    @app.get("/contacts", dependencies=guarded)
    def contacts(conn=Depends(get_conn)):
        by_contact = tags.tags_by_contact(conn)
        return [{**dict(r), "tags": by_contact.get(r["id"], [])}
                for r in manage.list_contacts(conn)]

    @app.get("/contacts/stale", dependencies=guarded)
    def stale(days: int = 90, conn=Depends(get_conn)):
        return [dict(r) for r in service.stale_contacts(conn, days)]

    # ----- holidays -----

    @app.get("/holidays", dependencies=guarded)
    def holidays_list(today: date | None = None, conn=Depends(get_conn)):
        by_holiday = tags.tags_by_holiday(conn)
        return [_holiday_dict(h, count, by_holiday.get(h.id, []), today)
                for h, count in manage.list_holidays(conn)]

    @app.get("/holidays/{key}", dependencies=guarded)
    def holiday_show(key: str, today: date | None = None, conn=Depends(get_conn)):
        h = manage.get_holiday(conn, key)
        out = _holiday_dict(h, None, tags.tags_by_holiday(conn).get(h.id, []), today)
        out["contacts"] = [dict(r) for r in conn.execute(
            """SELECT o.id AS occasion_id, o.source, o.lead_days, c.id AS contact_id, c.name
               FROM occasions o JOIN contacts c ON c.id = o.contact_id
               WHERE o.holiday_id = ? ORDER BY c.name""", (h.id,))]
        out["excluded"] = [dict(r) for r in tags.excluded(conn, h.id)]
        return out

    @app.post("/holidays", dependencies=guarded, status_code=201)
    def holiday_add(payload: HolidayIn, conn=Depends(get_conn)):
        new_id = manage.add_holiday(conn, payload.name, date_value=payload.date,
                                    rule=payload.rule, listed=payload.listed,
                                    greeting=payload.greeting, lead_days=payload.lead_days)
        return _holiday_dict(manage.get_holiday(conn, str(new_id)))

    @app.patch("/holidays/{key}", dependencies=guarded)
    def holiday_edit(key: str, payload: HolidayEdit, conn=Depends(get_conn)):
        hid = manage.get_holiday(conn, key).id
        retired = manage.edit_holiday(
            conn, str(hid), name=payload.name, greeting=payload.greeting,
            date_value=payload.date, rule=payload.rule, listed=payload.listed,
            add_dates=payload.add_dates, remove_years=payload.remove_years,
            lead_days=payload.lead_days)
        return {**_holiday_dict(manage.get_holiday(conn, str(hid))), "skipped_messages": retired}

    @app.delete("/holidays/{key}", dependencies=guarded)
    def holiday_remove(key: str, force: bool = False, conn=Depends(get_conn)):
        return manage.remove_holiday(conn, key, force=force)

    @app.post("/holidays/{key}/tags", dependencies=guarded)
    def holiday_assign(key: str, payload: TagList, conn=Depends(get_conn)):
        return tags.assign(conn, key, payload.tags)

    @app.delete("/holidays/{key}/tags/{tag}", dependencies=guarded)
    def holiday_unassign(key: str, tag: str, conn=Depends(get_conn)):
        return tags.unassign(conn, key, [tag])

    @app.post("/holidays/{key}/exclusions", dependencies=guarded)
    def holiday_exclude(key: str, payload: ContactId, conn=Depends(get_conn)):
        return tags.exclude(conn, key, payload.contact_id)

    @app.delete("/holidays/{key}/exclusions/{contact_id}", dependencies=guarded)
    def holiday_include(key: str, contact_id: int, conn=Depends(get_conn)):
        return tags.include(conn, key, contact_id)

    # ----- tags -----

    @app.get("/tags", dependencies=guarded)
    def tags_list(conn=Depends(get_conn)):
        return [{**dict(r), "holidays": r["holidays"].split(", ") if r["holidays"] else []}
                for r in tags.list_tags(conn)]

    @app.get("/tags/{tag}/contacts", dependencies=guarded)
    def tag_members(tag: str, conn=Depends(get_conn)):
        return [{"id": r["id"], "name": r["name"]} for r in tags.members(conn, tag)]

    @app.post("/tags/{tag}/contacts", dependencies=guarded)
    def tag_add(tag: str, payload: ContactIds, conn=Depends(get_conn)):
        return tags.tag_contacts(conn, tag, payload.contact_ids)

    @app.delete("/tags/{tag}/contacts/{contact_id}", dependencies=guarded)
    def tag_remove(tag: str, contact_id: int, conn=Depends(get_conn)):
        return tags.untag_contacts(conn, tag, [contact_id])

    @app.patch("/tags/{tag}", dependencies=guarded)
    def tag_rename(tag: str, payload: TagRename, conn=Depends(get_conn)):
        tags.rename(conn, tag, payload.name)
        return {"name": payload.name}

    @app.delete("/tags/{tag}", dependencies=guarded)
    def tag_delete(tag: str, conn=Depends(get_conn)):
        return tags.delete(conn, tag)

    # ----- written messages -----

    @app.get("/messages", dependencies=guarded)
    def messages_list(holiday: str | None = None, contact_id: int | None = None,
                      tag: str | None = None,
                      scope: Literal["personal", "tag", "pool"] | None = None,
                      conn=Depends(get_conn)):
        return [dict(r) for r in messages.list_messages(
            conn, holiday=holiday, contact_id=contact_id, tag=tag, scope=scope)]

    @app.post("/messages", dependencies=guarded, status_code=201)
    def message_add(payload: MessageIn, conn=Depends(get_conn)):
        new_id = messages.add(conn, payload.holiday, payload.body, contact_id=payload.contact_id,
                              tag=payload.tag, pool=payload.pool, year=payload.year)
        row = messages.get(conn, new_id)
        return {**dict(row), "stale_drafts": messages.stale_drafts(conn, row["holiday_id"])}

    @app.post("/messages/import", dependencies=guarded)
    def message_import(payload: PoolImport, conn=Depends(get_conn)):
        result = messages.import_pool(conn, payload.holiday, payload.text)
        return {"holiday": result["holiday"], "skipped": result["skipped"],
                "added": [{"id": i, "body": b} for i, b in result["added"]],
                "stale_drafts": messages.stale_drafts(conn, result["holiday_id"])}

    @app.patch("/messages/{message_id}", dependencies=guarded)
    def message_edit(message_id: int, payload: BodyEdit, conn=Depends(get_conn)):
        messages.edit(conn, message_id, payload.body)
        row = messages.get(conn, message_id)
        return {**dict(row), "stale_drafts": messages.stale_drafts(conn, row["holiday_id"])}

    @app.delete("/messages/{message_id}", dependencies=guarded)
    def message_remove(message_id: int, conn=Depends(get_conn)):
        row = messages.remove(conn, message_id)
        return {"removed": message_id,
                "stale_drafts": messages.stale_drafts(conn, row["holiday_id"])}

    return app


def serve() -> None:
    import uvicorn

    settings = config.load()
    app = create_app(settings, api_token(settings))
    print(f"API on http://{HOST}:{PORT}/docs (send X-CRM-Token; `crm api-token` prints it)")
    uvicorn.run(app, host=HOST, port=PORT)
