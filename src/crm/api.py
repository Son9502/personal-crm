"""Local HTTP API for a future UI. Bound to 127.0.0.1 only. Try it at http://127.0.0.1:8765/docs

Locked down because any website open in your browser can send requests to localhost:
- Every data route needs the X-CRM-Token header. The token is CRM_API_TOKEN if set,
  otherwise a random one kept in the Keychain (`crm api-token` prints it).
- Requests whose Host isn't localhost are rejected, which blocks DNS rebinding (a
  malicious site pointing its own domain at 127.0.0.1 to read responses).
- Requests carrying an Origin header from anywhere but this server are rejected, so a
  web page can't trigger approvals, even "blind" ones it can't read the answer to.
- The web app (/app) logs in once with the token and gets a session cookie instead:
  HttpOnly (page scripts can't read it), SameSite=Strict (never sent from other sites),
  random, lasting 30 days. The database keeps only its hash (see sessions.py), so
  restarting `crm serve` doesn't log anyone out. `crm open` logs in with a one-time link.
"""

from __future__ import annotations

import json
import re
import secrets
import time
from datetime import date, timedelta
from pathlib import Path
from typing import Literal

from fastapi import Cookie, Depends, FastAPI, HTTPException, Query, Request, Response, Security
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse, StreamingResponse
from fastapi.security import APIKeyHeader
from pydantic import BaseModel, Field

from . import (
    __version__,
    activity,
    agenda,
    ask,
    calls,
    chatdb,
    chats,
    cleanup,
    config,
    connections,
    db,
    events,
    family,
    gifts,
    holidays,
    improve,
    maccalendar,
    maccontacts,
    manage,
    media,
    merge,
    messages,
    names,
    notes,
    nudges,
    occasions,
    onetap,
    patterns,
    phone,
    photos,
    prefs,
    reminders,
    service,
    sessions,
    tags,
    tidy,
    timeline,
    vcard,
    zones,
)
from . import today as today_mod
from .config import Settings
from .errors import UserError

HOST = "127.0.0.1"
_NOT_FOUND = re.compile(r"^No (contact|holiday|tag|message|written message|occasion|family link|gift idea) [#']")
PORT = 8765
ALLOWED_HOSTS = {"127.0.0.1", "localhost"}
WEB_DIST = Path(__file__).resolve().parents[2] / "web" / "dist"  # `npm run build` in web/
SESSION_COOKIE = "crm_session"
SESSION_SECONDS = sessions.SESSION_SECONDS
# The web app only loads its own files and talks only to this server.
CSP = ("default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; "
       "connect-src 'self'; object-src 'none'; base-uri 'none'; form-action 'self'; "
       "frame-ancestors 'none'")


class Login(BaseModel):
    """The API token, or a pairing code from Settings → Phone (for a phone)."""
    token: str | None = None
    code: str | None = None


class ContactIn(BaseModel):
    name: str
    handle: str
    kind: Literal["person", "group"] = "person"
    nickname: str | None = None
    notes: str | None = None
    service: str | None = None
    wants_personal: bool = False
    tags: list[str] = []
    other_handles: list[str] = []
    handle_labels: dict[str, str] = {}   # what each number or email is: {"+12065550101": "Mobile"}


class TagTerms(BaseModel):
    terms: str = Field(max_length=200)
    replace: bool = False
    add: bool = False                        # add to theirs instead of keeping or replacing
    contact_ids: list[int] | None = None     # only these members (always set)


class ContactEdit(BaseModel):
    """Only the fields sent change. "" clears nickname, notes or timezone; service "auto"
    goes back to the detected one. tags replaces the contact's whole tag list, and
    other_handles their whole list of other numbers / emails."""
    name: str | None = None
    handle: str | None = None
    nickname: str | None = None
    notes: str | None = None
    service: str | None = None
    timezone: str | None = None
    wants_personal: bool | None = None
    llm_private: bool | None = None   # keep their about line etc. out of the local model
    terms: str | None = None          # what you call them, "bro, king" ({term}); "" clears
    tags: list[str] | None = None
    other_handles: list[str] | None = None
    # names for their numbers and emails, {"+12065550101": "Mobile"}; "" takes one off. Only
    # the ones given change, after the rest of the edit (so a number added here can be named)
    handle_labels: dict[str, str] | None = None
    first_name: str | None = None     # "" = the first word of the name again
    last_name: str | None = None      # "" = the last word of the name again
    send_via: Literal["messages", "whatsapp"] | None = None   # whatsapp: one-tap send


class ImproveMode(BaseModel):
    mode: Literal["fix", "versions", "shorter", "warmer", "personal"]


class AskTurn(BaseModel):
    question: str = Field(max_length=500)
    answer: str = Field(max_length=4000)


class AskAbout(BaseModel):
    contact_id: int | None = None
    tag: str | None = Field(default=None, max_length=100)


class AskIn(BaseModel):
    question: str = Field(max_length=500)
    history: list[AskTurn] = Field(default_factory=list, max_length=20)
    about: AskAbout | None = None


class AskFeedbackIn(BaseModel):
    question: str = Field(max_length=500)
    answer: str = Field(max_length=4000)
    looked_up: list[dict] = Field(default_factory=list, max_length=20)
    model: str | None = Field(default=None, max_length=100)
    note: str | None = Field(default=None, max_length=1000)


class ImproveText(ImproveMode):
    text: str = Field(max_length=4000)
    contact_id: int


class OccasionIn(BaseModel):
    """A holiday takes `holiday` (name or id) and no date. Others need `date`
    (YYYY-MM-DD or MM-DD); custom also needs `label`."""
    kind: Literal["birthday", "anniversary", "holiday", "custom"]
    date: str | None = None
    holiday: str | None = None
    label: str | None = None
    lead_days: int | None = None
    template: str | None = None


class OccasionEdit(BaseModel):
    """template "" goes back to the default template."""
    date: str | None = None
    label: str | None = None
    lead_days: int | None = None
    template: str | None = None


class WriteIn(BaseModel):
    """A one-off message. send_on defaults to today; label defaults to "Message".
    attachment_follows: body may be empty, since a file is attached next (PUT
    /outbox/{id}/attachment); then the file is the whole message."""
    body: str = ""
    attachment_follows: bool = False
    send_on: date | None = None
    label: str | None = None
    send_at: str | None = None    # "6pm", "18:00", "midnight"; none: the daily run time


class VcardPreview(BaseModel):
    """text: the .vcf file's contents. Filters are optional and combine."""
    text: str
    name: str | None = None
    with_birthday: bool = False
    months: int | None = None
    since: date | None = None
    who: Literal["all", "new", "existing"] = "all"   # new: people you don't have yet


class MergeIn(BaseModel):
    other_id: int


class NotDuplicates(BaseModel):
    a: int
    b: int
    undo: bool = False


class VcardImport(BaseModel):
    text: str
    indexes: list[int] = Field(min_length=1)
    tags: list[str] = []
    groups_as_tags: bool = False


class PlanIn(BaseModel):
    today: date | None = None


class MeIn(BaseModel):
    me: bool = True


class BodyEdit(BaseModel):
    body: str


class ZoneFill(BaseModel):
    ids: list[int]    # who to set, from GET /time-zones/fill


class ZoneSet(BaseModel):
    ids: list[int]
    zone: str         # "" = none (your daily run time)


class TagZone(BaseModel):
    zone: str
    replace: bool = False
    contact_ids: list[int] | None = None     # only these members (always set)


class WhatsAppPick(BaseModel):
    ids: list[int]    # from GET /whatsapp/suggestions


class SendTimeEdit(BaseModel):
    send_at: str    # "6pm", "18:00", "midnight"; "" = the holiday's time or the daily run time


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
    send_at: str | None = None    # "00:00", "8:30 AM", "midnight"; "" = the daily run time
    send_exact: bool | None = None    # all at exactly send_at, not spread out


class TagList(BaseModel):
    tags: list[str] = Field(min_length=1)


class EventIn(BaseModel):
    name: str
    day: str | None = None             # YYYY-MM-DD, today or yesterday (default today)
    place: str | None = None
    notes: str | None = None
    contact_ids: list[int] = []       # who's going or was there
    met_ids: list[int] = []           # of them, who you met there
    starts_at: str | None = None      # "7pm", "19:30"
    ends_at: str | None = None
    follow_up: str | None = None      # the message after it ({first} {last} {name} {event})
    labels: list[str] = []            # its own labels (Work, Family)
    tags: list[str] = []              # add everyone with these contact tags too


class HowMetIn(BaseModel):
    """Everything about how you met someone; null or blank clears that part. on: "2019",
    "2019-06" or "2019-06-14"."""
    place: str | None = None
    on: str | None = None
    through_id: int | None = None
    note: str | None = None
    event_id: int | None = None


class MetEventIn(BaseModel):
    """The event made from how you met: its name, and a description (optional)."""
    name: str
    description: str | None = None
    people: list[int] = []         # who else was there (they and who introduced you are added anyway)


class MetThroughIn(BaseModel):
    """through_id: who introduced you (null clears it); note: where or when."""
    through_id: int | None = None
    note: str | None = None
    event_id: int | None = None


class LinkIn(BaseModel):
    a: int
    b: int
    kind: str = "friends"           # family, friends, close, work, acquaintances, other
    note: str | None = None


class LinkEdit(BaseModel):
    kind: str | None = None
    note: str | None = None


class PairIn(BaseModel):
    a: int
    b: int


class CircleIn(BaseModel):
    name: str
    contact_ids: list[int] = []


class CircleEdit(BaseModel):
    name: str


class CircleMessage(BaseModel):
    """The same note to everyone in a circle ({first} {last} {name} {circle}); a draft each."""
    body: str
    send_on: date | None = None
    label: str | None = None      # default: the circle's name
    send_at: str | None = None    # "6pm"; none: the daily run time


class CalendarRange(BaseModel):
    start: date
    end: date


class CalendarImport(BaseModel):
    items: list[dict] = Field(min_length=1)   # picked from the preview, as it gave them


class EventEdit(BaseModel):
    """Only what's given changes; an empty place, notes, time or message clears it."""
    name: str | None = None
    day: str | None = None
    place: str | None = None
    notes: str | None = None
    starts_at: str | None = None
    ends_at: str | None = None
    follow_up: str | None = None
    labels: list[str] | None = None   # exactly these ([] clears them)


class EventPeopleIn(BaseModel):
    """contact_ids, or tags (everyone with them: people, not you or archived), or both."""
    contact_ids: list[int] = []
    tags: list[str] = []
    met: bool = False


class EventTagIn(BaseModel):
    """Give everyone at the event (met_only: those you met there) this contact tag."""
    tag: str
    met_only: bool = False


class EventPersonEdit(BaseModel):
    met: bool | None = None
    note: str | None = None


class ContactIds(BaseModel):
    contact_ids: list[int] = Field(min_length=1)


class ContactId(BaseModel):
    contact_id: int


def _preferences(conn) -> dict:
    return {
        "values": prefs.load(conn),
        "defaults": prefs.defaults(),
        "choices": {k: [{"value": v, "label": label} for v, label in options]
                    for k, (_, options) in prefs.CHOICES.items()},
        "daily_run": {"earliest": prefs.EARLIEST_RUN.strftime("%H:%M"),
                      "latest": prefs.LATEST_RUN.strftime("%H:%M"),
                      "early": prefs.EARLY_RUN.strftime("%H:%M"),
                      "last_scheduled_run": prefs.last_scheduled_run(conn)},
    }


class PrefsReset(BaseModel):
    keys: list[str] | None = None


class TagRename(BaseModel):
    """Rename the tag (name) and/or set how often to reach out to its members
    (every_days; null turns it off)."""
    name: str | None = None
    every_days: int | None = None
    protected: bool | None = None      # tidy-up: the longer cutoff before suggesting to archive
    reach_out: bool | None = None      # reach-out reminders for its people (on by default)


class NoteIn(BaseModel):
    body: str
    day: date | None = None


class NoteEdit(BaseModel):
    body: str | None = None
    day: date | None = None


class TouchIn(BaseModel):
    kind: Literal["call", "in-person", "other"] = "other"
    day: date | None = None
    note: str | None = None


class ReminderIn(BaseModel):
    """Give due_on, or in_days from today."""
    body: str
    due_on: date | None = None
    in_days: int | None = None


class ReminderEdit(BaseModel):
    body: str | None = None
    due_on: date | None = None
    done: bool | None = None


class RelativeIn(BaseModel):
    """relation: partner, child, parent, sibling, or a word like "wife", "son", "best
    friend". Give other_id (another contact) or name (someone who isn't one), with an
    optional birthday (YYYY-MM-DD or MM-DD)."""
    relation: str
    other_id: int | None = None
    name: str | None = None
    birthday: str | None = None


class RelativeEdit(BaseModel):
    """birthday "" clears it. share_anniversary: partners only."""
    relation: str | None = None
    name: str | None = None
    birthday: str | None = None
    share_anniversary: bool | None = None


class GiftIn(BaseModel):
    body: str


class GiftEdit(BaseModel):
    """given: true marks it given (on given_on, default today); false: not given."""
    body: str | None = None
    given: bool | None = None
    given_on: date | None = None


class KeepInTouch(BaseModel):
    """every_days: their own interval (0 = never remind me, null = go by their tags).
    snoozed_until: no reach-out reminder before this day (null = not snoozed)."""
    every_days: int | None = None
    snoozed_until: date | None = None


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
    tag: str | None = None        # that tag's messages instead of the holiday's pool


class Resolve(BaseModel):
    outcome: Literal["sent", "failed"]


class CleanupIn(BaseModel):
    keys: list[str]


class IdsIn(BaseModel):
    ids: list[int]


class SendToIn(BaseModel):
    handle: str


class HandleIn(BaseModel):
    handle: str
    name: str | None = None


class Confirm(BaseModel):
    """Type DELETE (the web app asks you to)."""
    confirm: str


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
           "lead_days": h.lead_days, "tags": list(tag_names), "send_at": h.send_at,
           "send_exact": h.send_exact,
           "wake_command": service.wake_command(h, today or date.today()),
           "listed_dates": [d.isoformat() for _, d in sorted(h.dates.items())]}
    if count is not None:
        out["contacts"] = count
    return out


def _occasion_dict(row, by_holiday: dict, today: date) -> dict:
    """An occasion with its real date: holidays' month/day columns are only placeholders."""
    out = dict(row)
    if row["holiday_id"] is not None:
        nxt = by_holiday[row["holiday_id"]].next_on(today)
        out.update(month=None, day=None, year=None, date=None)
    else:
        nxt = occasions.next_occurrence(row["month"], row["day"], today)
        out["date"] = (f"{row['year']:04d}-" if row["year"] else "") + \
            f"{row['month']:02d}-{row['day']:02d}"
    out["next"] = nxt.isoformat() if nxt else None
    return out


def _contact_detail(conn, contact_id: int, today: date) -> dict:
    row = next((r for r in manage.list_contacts(conn, archived=True) if r["id"] == contact_id), None)
    if row is None:
        manage.get_contact(conn, contact_id)  # raises "No contact #id"
    stats = conn.execute("SELECT last_sent_at, last_received_at FROM all_stats "
                         "WHERE contact_id = ?", (contact_id,)).fetchone()
    wa = conn.execute("SELECT last_sent_at, last_received_at FROM whatsapp_stats "
                      "WHERE contact_id = ?", (contact_id,)).fetchone()
    by_holiday = {h.id: h for h in holidays.load(conn)}
    occ = [_occasion_dict(o, by_holiday, today)
           for o in manage.list_occasions(conn, contact_id)]
    occ.sort(key=lambda o: (o["next"] or "9999", o["id"]))
    for o in occ:
        if o.get("shared_from"):
            src = conn.execute("SELECT c.id, c.name FROM occasions x JOIN contacts c ON c.id = x.contact_id "
                               "WHERE x.id = ?", (o["shared_from"],)).fetchone()
            o["shared_from_contact"] = {"id": src["id"], "name": src["name"]} if src else None
    outbox = conn.execute(
        """SELECT x.id, x.send_on, x.status, x.source, x.body, x.note, x.occasion_id,
                  COALESCE(o.label, x.label) AS label
           FROM outbox x LEFT JOIN occasions o ON o.id = x.occasion_id
           WHERE x.contact_id = ? ORDER BY x.send_on DESC, x.id DESC LIMIT 20""",
        (contact_id,)).fetchall()
    keep = conn.execute("SELECT every_days, snoozed_until FROM contacts WHERE id = ?",
                        (contact_id,)).fetchone()
    every = reminders.intervals(conn).get(contact_id)
    due_row = next((r for r in reminders.due(conn, today, everyone=True) if r["id"] == contact_id), None)
    return {**dict(row), "is_me": bool(row["is_me"]), "tags": tags.tags_by_contact(conn).get(contact_id, []),
            "whatsapp_ok": row["kind"] == "person" and onetap.number(row["handle"]) is not None,
            # Why "auto" picked iMessage or SMS: their messages each way in the last year.
            "service_counts": _service_counts(conn, contact_id),
            # Most of your messages with them this year were on WhatsApp: offer to switch.
            "whatsapp_suggestion": next((s for s in onetap.suggestions(conn, today) if s["id"] == contact_id), None),
            "first": names.first(row), "last": names.last(row),
            # Where, when and through whom you met (None if nothing's known, or a group chat).
            "how_met": connections.how_met(conn, contact_id) if row["kind"] == "person" else None,
            "keep_in_touch": {
                "own_every_days": keep["every_days"],
                "every_days": every[0] if every else None,
                "every_from": every[1] if every else None,
                "every_text": reminders.describe_every(every[0] if every else None),
                "snoozed_until": keep["snoozed_until"] if (keep["snoozed_until"] or "") > today.isoformat() else None,
                "due": bool(due_row and due_row["due"]),
                "summary": reminders.describe_due(due_row) if due_row and due_row["due"] else None,
                "due_in": due_row["due_in"] if due_row else None,
                # "only in touch around Christmas and their birthday: 4 of 4 days this year"
                "holiday_only": due_row["holiday_only"] if due_row else None,
            },
            "latest_note": notes.latest_notes(conn).get(contact_id),
            "other_handles": manage.extra_handles(conn, contact_id),
            # each number and email with its name (Mobile, Home…), the one messages go to first
            "handles": manage.numbers(conn, contact_id),
            "last_sent_at": stats["last_sent_at"] if stats else None,
            "last_received_at": stats["last_received_at"] if stats else None,
            # The same dates from WhatsApp alone (null if never on WhatsApp, or not synced).
            "whatsapp_last_sent_at": wa["last_sent_at"] if wa else None,
            "whatsapp_last_received_at": wa["last_received_at"] if wa else None,
            # Calls from this Mac's call history: last connected call each way, recent counts.
            "calls": calls.summary(conn, contact_id, today),
            # For the time zone box: their number's country's zones (if not yours), common ones.
            "timezone_choices": zones.choices([row["handle"], *manage.extra_handles(conn, contact_id)])
            if row["kind"] == "person" else None,
            "occasions": occ,
            "outbox": [{**dict(x), "note": service.show_note(x["note"], x["id"])
                        if x["note"] else None} for x in outbox]}


def _service_counts(conn, contact_id: int) -> dict | None:
    r = conn.execute("SELECT imessage_year, sms_year FROM contact_stats WHERE contact_id = ?",
                     (contact_id,)).fetchone()
    if r is None or r["imessage_year"] is None:
        return None
    return {"imessage": r["imessage_year"], "sms": r["sms_year"] or 0}


def _occasion_row(conn, occasion_id: int):
    manage.get_occasion(conn, occasion_id)  # raises "No occasion #id"
    return conn.execute("SELECT o.*, c.name FROM occasions o JOIN contacts c "
                        "ON c.id = o.contact_id WHERE o.id = ?", (occasion_id,)).fetchone()


def api_token(settings: Settings) -> str:
    return settings.api_token or db.get_or_create_secret(db.KEYRING_API_TOKEN)


def create_app(settings: Settings, token: str, port: int = PORT) -> FastAPI:
    app = FastAPI(title="Carmen", version=__version__)
    allowed_origins = {f"http://{h}:{port}" for h in ALLOWED_HOSTS}
    phone_seen = {"at": 0.0, "access": None}   # phone access, re-read every few seconds

    def phone_access() -> phone.Access | None:
        if time.time() - phone_seen["at"] > 5:
            conn = db.connect(settings)
            try:
                phone_seen["access"] = phone.load(conn)
            finally:
                conn.close()
            phone_seen["at"] = time.time()
        return phone_seen["access"]

    @app.middleware("http")
    async def reject_foreign_requests(request: Request, call_next):
        host = (request.headers.get("host") or "").rsplit(":", 1)[0].lower()
        forwarded = (request.headers.get("x-forwarded-host") or "").rsplit(":", 1)[0].lower()
        ts_login = request.headers.get("tailscale-user-login")
        access = phone_access()
        # Through Tailscale (tailscale serve): only this Mac's address, only your login.
        via_phone = ts_login is not None or (access is not None and access.host in (host, forwarded))
        if via_phone:
            if access is None:
                return JSONResponse({"detail": "phone access is off (crm phone on)"}, status_code=403)
            if access.host not in (host, forwarded) and host not in ALLOWED_HOSTS:
                return JSONResponse({"detail": "bad host"}, status_code=403)
            if access.login and ts_login != access.login:
                return JSONResponse({"detail": "only this Mac's Tailscale account can use the app"},
                                    status_code=403)
        elif host not in ALLOWED_HOSTS:
            return JSONResponse({"detail": "bad host"}, status_code=403)
        origin = request.headers.get("origin")
        if origin is not None and origin not in allowed_origins and not (
                via_phone and origin == f"https://{access.host}"):
            return JSONResponse({"detail": "cross-origin requests are not allowed"}, status_code=403)
        request.state.via_phone = via_phone
        response = await call_next(request)
        if via_phone:
            response.headers["Strict-Transport-Security"] = "max-age=31536000"
        return response

    # An API key scheme (not a plain header) so /docs has an Authorize button.
    token_header = APIKeyHeader(name="X-CRM-Token", auto_error=False,
                                description="Run `crm api-token` and paste the result")

    def get_conn():
        conn = db.connect(settings)
        try:
            yield conn
        finally:
            conn.close()

    def check_token(x_crm_token: str | None = Security(token_header),
                    crm_session: str | None = Cookie(default=None, include_in_schema=False),
                    conn=Depends(get_conn)):
        if x_crm_token is not None and secrets.compare_digest(x_crm_token, token):
            return
        if x_crm_token is None and sessions.valid(conn, crm_session):
            return
        raise HTTPException(status_code=401, detail="missing or bad X-CRM-Token")

    def _set_cookie(response: Response, sid: str, secure: bool) -> None:
        response.set_cookie(SESSION_COOKIE, sid, max_age=SESSION_SECONDS, httponly=True,
                            samesite="strict", path="/", secure=secure)

    guarded = [Depends(check_token)]

    @app.exception_handler(UserError)
    async def user_error(request: Request, exc: UserError):
        # Same messages as the CLI. "No holiday 'x'" / "No contact #4" etc. -> 404
        status = 404 if _NOT_FOUND.match(str(exc)) else 400
        return JSONResponse({"detail": str(exc)}, status_code=status)

    # ----- web app login -----

    @app.get("/session")
    def session_state(crm_session: str | None = Cookie(default=None, include_in_schema=False),
                      conn=Depends(get_conn)):
        return {"logged_in": sessions.valid(conn, crm_session)}

    bad_codes: list[float] = []   # wrong pairing codes in the last 10 minutes

    @app.post("/session")
    def login(payload: Login, request: Request, response: Response, conn=Depends(get_conn)):
        if payload.code is not None:
            recent = [t for t in bad_codes if t > time.time() - 600]
            bad_codes[:] = recent
            if len(recent) >= 10:
                phone.cancel_codes(conn)
                raise HTTPException(status_code=429, detail="Too many wrong codes: make a new one on the "
                                                            "Mac (Settings → Phone) in a few minutes")
            if not phone.use_code(conn, payload.code):
                bad_codes.append(time.time())
                raise HTTPException(status_code=401, detail="That code is wrong, used or expired: make a new "
                                                            "one on the Mac (Settings → Phone)")
        elif not secrets.compare_digest((payload.token or "").strip(), token):
            raise HTTPException(status_code=401, detail="That isn't the token. Run crm api-token "
                                                        "in Terminal and paste what it prints.")
        via_phone = getattr(request.state, "via_phone", False)
        _set_cookie(response, sessions.create(conn, via_phone=via_phone), via_phone)
        return {"logged_in": True}

    @app.get(sessions.LINK_PATH, include_in_schema=False)
    def login_link(request: Request, code: str = "", next: str = "/app/",
                   crm_session: str | None = Cookie(default=None, include_in_schema=False),
                   conn=Depends(get_conn)):
        """`crm open` / the menu bar: a one-time link that logs this Mac's browser in."""
        page = next if next.startswith("/app") and "//" not in next and "\\" not in next else "/app/"
        if getattr(request.state, "via_phone", False) or not sessions.use_link(conn, code):
            if sessions.valid(conn, crm_session):
                return RedirectResponse(page, status_code=303)    # already logged in: just open it
            return RedirectResponse("/app/", status_code=303)     # the login page
        response = RedirectResponse(page, status_code=303)
        if not sessions.valid(conn, crm_session):
            _set_cookie(response, sessions.create(conn), False)
        return response

    @app.post("/session/pair-code", dependencies=guarded)
    def pair_code(conn=Depends(get_conn)):
        """A one-time code to log your phone in (10 minutes). Needs phone access on."""
        access = phone.load(conn)
        if access is None:
            raise UserError("Phone access is off: run crm phone on in Terminal first")
        code, minutes = phone.new_code(conn)
        return {"code": code, "minutes": minutes, "url": access.url}

    @app.post("/session/others/logout", dependencies=guarded)
    def logout_others(crm_session: str | None = Cookie(default=None, include_in_schema=False),
                      conn=Depends(get_conn)):
        """Log out every other browser and phone (this one stays in)."""
        return {"logged_out": sessions.end_others(conn, crm_session)}

    @app.get("/phone", dependencies=guarded)
    def phone_status(conn=Depends(get_conn)):
        """Whether the app is served over Tailscale, at which address, for which login."""
        access = phone.load(conn)
        return {"enabled": access is not None, "host": access.host if access else None,
                "url": access.url if access else None, "login": access.login if access else None,
                "sessions": sessions.count(conn)}

    @app.delete("/session")
    def logout(response: Response,
               crm_session: str | None = Cookie(default=None, include_in_schema=False),
               conn=Depends(get_conn)):
        sessions.end(conn, crm_session)
        response.delete_cookie(SESSION_COOKIE, path="/", httponly=True, samesite="strict")
        return {"logged_in": False}

    @app.get("/outbox", dependencies=guarded)
    def outbox(status: str | None = None, conn=Depends(get_conn)):
        at, minutes = service.run_time(conn), service.spread(conn)
        window = service.send_window(at, minutes)
        pending = ("draft", "approved", "failed")
        rows = service.list_outbox(conn, status)
        names = media.names(settings, [r["photo_id"] for r in rows])

        def by_messages(r) -> bool:   # goes at the daily run (here or their time), maybe spread
            return r["status"] in pending and r["send_via"] != "whatsapp" and not r["timed_at"]

        def send_time(r):
            target = service.timed_target(r["send_on"], r["timed_at"], r["timezone"])
            if target is None or r["status"] not in pending or r["send_via"] == "whatsapp":
                return None
            span = service.timed_spread(r["send_at"], r["timed_at"], r["send_exact"], minutes)
            return {"at": r["timed_at"], "timezone": r["timezone"], "own": bool(r["send_at"]),
                    # spread out: the end of the window (their time, if they have a time zone)
                    "until": (target + timedelta(minutes=span)).strftime("%H:%M") if span else None,
                    "your_time": target.astimezone().isoformat(timespec="minutes")}
        nudges_on = settings.my_handle and prefs.load(conn)["whatsapp_nudges"] == "on"

        def nudge(r) -> dict:   # WhatsApp: when Carmen texts you to send it (nudges.py)
            at = nudges.nudge_at(conn, r["send_on"], r["timed_at"], r["timezone"]) if nudges_on else None
            return {"nudge_at": at.astimezone().isoformat(timespec="minutes") if at else None,
                    "nudged_at": r["nudged_at"]}
        hidden = ("handle", "holiday_send_at", "timed_at", "send_exact", "photo_id", "photo_sent_at",
                  "attachment_kind", "nudged_at")
        return [{**{k: r[k] for k in r.keys() if k not in hidden},
                 # photo, video, audio or pdf (sent before the text, under its own name);
                 # attachment_sent: it went, only the text is left
                 "attachment": r["attachment_kind"] if r["photo_id"] else None,
                 "attachment_name": names.get(r["photo_id"]) if r["photo_id"] else None,
                 "attachment_sent": bool(r["photo_sent_at"]),
                 # 'unknown' that's really still going: sending, or the attachment waiting to confirm
                 "progress": service.progress(r["status"], r["error"], r["attempted_at"]),
                 "note": service.show_note(r["note"], r["id"]) if r["note"] else None,
                 # someone with a time zone: when it goes out there, and here
                 "local_send": service.local_send(r["send_on"], r["timezone"], at, minutes)
                 if by_messages(r) else None,
                 # sends spread out: the window here (people without a time zone)
                 "send_window": window if by_messages(r) and not r["timezone"] else None,
                 # its own send time (own: true), or its holiday's (e.g. New Year's at midnight)
                 "send_time": send_time(r),
                 # one-tap send: links that open WhatsApp with the message filled in
                 "whatsapp": {"app_link": onetap.app_link(r["handle"], r["body"]),
                              "web_link": onetap.web_link(r["handle"], r["body"]),
                              "due": onetap.arrived(r["send_on"], r["timezone"], date.today(), r["nudged_at"]),
                              **nudge(r)}
                 if r["send_via"] == "whatsapp" and r["status"] in ("draft", "approved") else None,
                 "tag_choices": messages.tag_options(conn, r["id"])
                 if r["source"] == "tag" and r["status"] in ("draft", "approved", "failed")
                 else []}
                for r in rows]

    @app.post("/outbox/{outbox_id}/approve", dependencies=guarded)
    def approve(outbox_id: int, conn=Depends(get_conn)):
        if not service.set_status(conn, outbox_id, "approved"):
            raise HTTPException(409, "not in an approvable state (or it has no text and no attachment)")
        return {"ok": True}

    @app.post("/outbox/{outbox_id}/skip", dependencies=guarded)
    def skip(outbox_id: int, conn=Depends(get_conn)):
        if not service.set_status(conn, outbox_id, "skipped"):
            raise HTTPException(409, "not in a skippable state")
        return {"ok": True}

    @app.post("/outbox/{outbox_id}/resolve", dependencies=guarded)
    def resolve(outbox_id: int, payload: Resolve, conn=Depends(get_conn)):
        """Settle an 'unknown' message after checking Messages yourself."""
        if not service.resolve_unknown(conn, outbox_id, payload.outcome):
            raise HTTPException(409, "only unknown messages can be resolved")
        return {"ok": True}

    @app.post("/outbox/{outbox_id}/send", dependencies=guarded)
    def send_now(outbox_id: int, conn=Depends(get_conn)):
        """Send one approved message now (due today, or up to a day late). Same rules as
        the daily run: CRM_PAUSE refuses, CRM_DRY_RUN only prints, never sent twice."""
        outcome = service.send_now(conn, settings, outbox_id, date.today())
        row = service.get_message(conn, outbox_id)
        return {"outcome": outcome, "status": row["status"], "error": row["error"]}

    # ----- monthly tidy-up -----

    @app.get("/tidy", dependencies=guarded)
    def tidy_list(conn=Depends(get_conn)):
        """This month's suggestions (archive / add), still unanswered, and who's archived."""
        return {**tidy.suggestions(conn), "archived": tidy.archived(conn)}

    @app.post("/tidy/refresh", dependencies=guarded)
    def tidy_refresh(conn=Depends(get_conn)):
        """Make this month's suggestions now (adding needs Full Disk Access to read Messages)."""
        made = tidy.refresh(conn, settings, date.today())
        tidy.mark_ran(conn, date.today())
        return {**tidy.suggestions(conn), "archived": tidy.archived(conn), "problem": made["problem"]}

    @app.post("/tidy/names", dependencies=guarded)
    def tidy_names(conn=Depends(get_conn)):
        """Look up names for the "add" suggestions in the Contacts app (only when asked)."""
        return tidy.names_from_contacts([r["handle"] for r in tidy.suggestions(conn)["add"]])

    @app.post("/contacts/{contact_id}/send-to", dependencies=guarded)
    def contact_send_to(contact_id: int, payload: SendToIn, conn=Depends(get_conn)):
        """Which of their numbers or emails messages go to (it becomes the main one)."""
        manage.set_send_to(conn, contact_id, payload.handle)
        return _contact_detail(conn, contact_id, date.today())

    @app.post("/contacts/{contact_id}/me", dependencies=guarded)
    def contact_me(contact_id: int, payload: MeIn, conn=Depends(get_conn)):
        """This contact is you (whoever was isn't any more), or isn't."""
        manage.set_me(conn, contact_id, payload.me)
        return _contact_detail(conn, contact_id, date.today())

    @app.post("/contacts/{contact_id}/archive", dependencies=guarded)
    def contact_archive(contact_id: int, conn=Depends(get_conn)):
        return {"skipped": tidy.archive(conn, contact_id)}

    @app.post("/contacts/{contact_id}/unarchive", dependencies=guarded)
    def contact_unarchive(contact_id: int, conn=Depends(get_conn)):
        tidy.unarchive(conn, contact_id)
        return {"ok": True}

    @app.post("/tidy/keep/{contact_id}", dependencies=guarded)
    def tidy_keep(contact_id: int, conn=Depends(get_conn)):
        tidy.keep(conn, contact_id, date.today())
        return {"ok": True}

    @app.post("/tidy/not", dependencies=guarded)
    def tidy_not(payload: HandleIn, conn=Depends(get_conn)):
        tidy.not_this_one(conn, payload.handle, date.today())
        return {"ok": True}

    @app.post("/tidy/add", dependencies=guarded, status_code=201)
    def tidy_add(payload: HandleIn, conn=Depends(get_conn)):
        if not (payload.name or "").strip():
            raise UserError("Give them a name")
        new_id = tidy.add(conn, settings, payload.handle, payload.name.strip())
        return _contact_detail(conn, new_id, date.today())

    @app.post("/holidays/delete", dependencies=guarded)
    def holidays_delete(payload: IdsIn, conn=Depends(get_conn)):
        """Delete several holidays at once, taking them off everyone who has them (their unsent
        messages for them are skipped; sent history is kept)."""
        for i in payload.ids:
            manage.get_holiday(conn, str(i))     # all exist, or nothing is deleted
        done = [manage.remove_holiday(conn, str(i), force=True) for i in dict.fromkeys(payload.ids)]
        return {"deleted": len(done), "occasions": sum(d["occasions"] for d in done)}

    @app.get("/cleanup", dependencies=guarded)
    def cleanup_counts(conn=Depends(get_conn)):
        """What can be deleted in bulk, with how many of each."""
        return cleanup.counts(conn)

    @app.post("/cleanup", dependencies=guarded)
    def cleanup_delete(payload: CleanupIn, conn=Depends(get_conn)):
        return {"deleted": cleanup.delete(conn, payload.keys)}

    @app.post("/contacts/delete-all", dependencies=guarded)
    def contacts_delete_all(payload: Confirm, conn=Depends(get_conn)):
        """Every contact and everything that's theirs. A copy of the database is made first."""
        return cleanup.delete_all_contacts(conn, settings, payload.confirm)

    @app.post("/reset", dependencies=guarded)
    def factory_reset(payload: Confirm):
        """Start over with an empty database (the old one is moved aside). Logs everyone out."""
        return cleanup.factory_reset(settings, payload.confirm)

    @app.get("/whatsapp", dependencies=guarded)
    def whatsapp_due(conn=Depends(get_conn)):
        """Approved messages to send on WhatsApp yourself (one-tap send), due today or late."""
        return onetap.due(conn, date.today())

    @app.post("/outbox/{outbox_id}/whatsapp-sent", dependencies=guarded)
    def whatsapp_sent(outbox_id: int, conn=Depends(get_conn)):
        """You sent it on WhatsApp."""
        onetap.mark_sent(conn, outbox_id, date.today())
        return {"ok": True}

    @app.post("/outbox/{outbox_id}/whatsapp-undo", dependencies=guarded)
    def whatsapp_undo(outbox_id: int, conn=Depends(get_conn)):
        """Not sent after all: back to approved."""
        onetap.undo(conn, outbox_id)
        return {"ok": True}

    @app.post("/outbox/{outbox_id}/unskip", dependencies=guarded)
    def unskip(outbox_id: int, conn=Depends(get_conn)):
        if not service.set_status(conn, outbox_id, "draft"):
            raise HTTPException(409, "only skipped messages can be unskipped")
        return {"ok": True}

    @app.patch("/outbox/{outbox_id}", dependencies=guarded)
    def edit(outbox_id: int, payload: BodyEdit, conn=Depends(get_conn)):
        if not service.edit_body(conn, outbox_id, payload.body):
            raise HTTPException(409, "not editable")
        return {"ok": True}

    # /photo: its first name, when only photos could be attached; same thing.
    @app.put("/outbox/{outbox_id}/attachment", dependencies=guarded)
    @app.put("/outbox/{outbox_id}/photo", dependencies=guarded, include_in_schema=False)
    async def attachment_put(outbox_id: int, request: Request, name: str | None = None,
                             conn=Depends(get_conn)):
        """The file as the request body: a photo (JPEG, PNG, GIF, HEIC; 20 MB), video (MP4,
        MOV; 100 MB), audio (M4A, MP3, WAV, AAC; 25 MB) or PDF (25 MB). Replaces any it had;
        an approved message goes back to draft."""
        if int(request.headers.get("content-length") or 0) > media.LARGEST:
            raise UserError(f"The file is too big: the most is {media.LARGEST // media.MB} MB (a video)")
        data = await request.body()
        service.attach_file(conn, settings, outbox_id, data, name)
        return {"ok": True, **(media.info(settings, service.get_message(conn, outbox_id)["photo_id"]) or {})}

    @app.get("/outbox/{outbox_id}/attachment", dependencies=guarded)
    @app.get("/outbox/{outbox_id}/photo", dependencies=guarded, include_in_schema=False)
    def attachment_get(outbox_id: int, request: Request, conn=Depends(get_conn)):
        """The file, for the preview. Byte ranges too: Safari only plays a video that way."""
        row = service.get_message(conn, outbox_id)
        got = media.get(settings, row["photo_id"]) if row and row["photo_id"] else None
        if got is None:
            raise HTTPException(404, "no attachment")
        mime, data = got
        about = media.info(settings, row["photo_id"]) or {}
        name = (about.get("name") or f"attachment.{media.TYPES[mime][1]}").replace('"', "")
        headers = {"Cache-Control": "private, no-store", "Accept-Ranges": "bytes",
                   "Content-Disposition": f'inline; filename="{name}"'}
        wanted = re.fullmatch(r"bytes=(\d*)-(\d*)", request.headers.get("range") or "")
        if wanted and (wanted.group(1) or wanted.group(2)):
            size = len(data)
            if wanted.group(1):
                first = int(wanted.group(1))
                last = min(int(wanted.group(2)), size - 1) if wanted.group(2) else size - 1
            else:                                   # "bytes=-500": the last 500
                first, last = max(size - int(wanted.group(2)), 0), size - 1
            if first >= size or first > last:
                return Response(status_code=416, headers={"Content-Range": f"bytes */{size}"})
            return Response(data[first:last + 1], status_code=206, media_type=mime,
                            headers={**headers, "Content-Range": f"bytes {first}-{last}/{size}"})
        return Response(data, media_type=mime, headers=headers)

    @app.delete("/outbox/{outbox_id}/attachment", dependencies=guarded)
    @app.delete("/outbox/{outbox_id}/photo", dependencies=guarded, include_in_schema=False)
    def attachment_delete(outbox_id: int, conn=Depends(get_conn)):
        return {"removed": service.remove_file(conn, settings, outbox_id)}

    @app.patch("/outbox/{outbox_id}/send-time", dependencies=guarded)
    def edit_send_time(outbox_id: int, payload: SendTimeEdit, conn=Depends(get_conn)):
        """Its own send time, or "" to go back to the holiday's time or the daily run time.
        Doesn't need approving again: the text hasn't changed."""
        return {"send_at": service.set_send_time(conn, outbox_id, payload.send_at)}

    @app.post("/outbox/{outbox_id}/improve", dependencies=guarded)
    def outbox_improve(outbox_id: int, payload: ImproveMode, conn=Depends(get_conn)):
        """Suggestions from the local model for an unsent message (nothing changes: use one with
        PATCH /outbox/{id})."""
        return improve.for_message(conn, settings, outbox_id, payload.mode, date.today())

    @app.post("/improve", dependencies=guarded)
    def improve_text(payload: ImproveText, conn=Depends(get_conn)):
        """Suggestions for text you're writing to someone (Write a message). Nothing is saved."""
        return improve.suggest(conn, settings, payload.text, payload.contact_id, payload.mode, date.today())

    def _about(payload: AskIn):
        return payload.about.model_dump(exclude_none=True) if payload.about else None

    @app.post("/ask", dependencies=guarded)
    def ask_carmen(payload: AskIn, conn=Depends(get_conn)):
        """A question about your people, answered by the local model with read-only lookups:
        {answer, looked_up: [{tool, args, label, result}], people, follow_ups, about, model}.
        Nothing is saved or changed. `history`: earlier questions and answers in this
        conversation; `about`: {contact_id} or {tag} to ask about one person or tag."""
        return ask.ask(conn, settings, payload.question, date.today(),
                       [h.model_dump() for h in payload.history], _about(payload))

    @app.post("/ask/stream", dependencies=guarded)
    def ask_stream(payload: AskIn, conn=Depends(get_conn)):
        """The same as POST /ask, as it goes: one JSON object a line, {"type": "step", "label",
        "done"} for each look-up, then {"type": "answer", ...} (or {"type": "error", "detail"})."""
        ask.ready(settings)                       # the quick refusals are a plain 400, before streaming
        ask._scope(conn, _about(payload))
        if not " ".join(payload.question.split()):
            raise UserError("Ask a question")
        history, about, today = [h.model_dump() for h in payload.history], _about(payload), date.today()

        def lines():
            own = db.connect(settings)            # this request's connection closes before the stream ends
            try:
                for event in ask.steps(own, settings, payload.question, today, history, about):
                    yield json.dumps(event) + "\n"
            except UserError as exc:
                yield json.dumps({"type": "error", "detail": str(exc)}) + "\n"
            finally:
                own.close()
        return StreamingResponse(lines(), media_type="application/x-ndjson",
                                 headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"})

    @app.get("/ask/starters", dependencies=guarded)
    def ask_starters(contact_id: int | None = None, tag: str | None = None, conn=Depends(get_conn)):
        """Questions to start with, from today (or about one person or tag): {starters, about}."""
        about = {"contact_id": contact_id} if contact_id is not None else {"tag": tag} if tag else None
        return ask.starters(conn, date.today(), about)

    @app.get("/ask/feedback", dependencies=guarded)
    def ask_feedback_list(conn=Depends(get_conn)):
        """Answers you marked "Not right?", newest first."""
        return ask.list_feedback(conn)

    @app.post("/ask/feedback", dependencies=guarded)
    def ask_feedback_add(payload: AskFeedbackIn, conn=Depends(get_conn)):
        """Keep an answer that was wrong (on this Mac only), with what was wrong if you say."""
        return {"id": ask.save_feedback(conn, payload.question, payload.answer, payload.looked_up,
                                        payload.model, payload.note)}

    @app.delete("/ask/feedback/{feedback_id}", dependencies=guarded)
    def ask_feedback_remove(feedback_id: int, conn=Depends(get_conn)):
        return {"removed": ask.remove_feedback(conn, feedback_id)}

    @app.delete("/ask/feedback", dependencies=guarded)
    def ask_feedback_clear(conn=Depends(get_conn)):
        return {"removed": ask.remove_feedback(conn)}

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

    @app.get("/time-zones/fill", dependencies=guarded)
    def zone_fill_plan(conn=Depends(get_conn)):
        """People abroad with no time zone: "fill" (their country has one, safe to set) and
        "choose" (several: set it on their page)."""
        return zones.fill_plan(conn)

    @app.post("/time-zones/fill", dependencies=guarded)
    def zone_fill(payload: ZoneFill, conn=Depends(get_conn)):
        """Set the suggested time zone for these people (only those still in the plan)."""
        return {"set": zones.fill(conn, payload.ids)}

    @app.get("/time-zones/common", dependencies=guarded)
    def zone_common():
        """The short list for a time zone box (any other IANA name works too)."""
        return zones.common()

    @app.get("/time-zones/cities", dependencies=guarded)
    def zone_cities(q: str = ""):
        """Cities matching what was typed, with their time zones: looked up on this Mac."""
        from . import cities
        return cities.search(q[:80])

    @app.post("/contacts/time-zone", dependencies=guarded)
    def zone_set(payload: ZoneSet, conn=Depends(get_conn)):
        """One time zone for the people picked (replacing theirs)."""
        return zones.set_zone(conn, payload.ids, payload.zone)

    @app.post("/tags/{tag}/time-zone", dependencies=guarded)
    def tag_zone(tag: str, payload: TagZone, conn=Depends(get_conn)):
        """One time zone for everyone with the tag (keeping their own unless replace), or
        only contact_ids."""
        return zones.set_zone_for_tag(conn, tag, payload.zone, replace=payload.replace,
                                      contact_ids=payload.contact_ids)

    @app.get("/whatsapp/suggestions", dependencies=guarded)
    def whatsapp_suggestions(today: date | None = None, conn=Depends(get_conn)):
        """People you mostly talk to on WhatsApp who are still sent to through Messages."""
        return onetap.suggestions(conn, today or date.today())

    @app.post("/whatsapp/suggestions/switch", dependencies=guarded)
    def whatsapp_switch(payload: WhatsAppPick, today: date | None = None, conn=Depends(get_conn)):
        """Send on WhatsApp (one tap) from now on, for these people."""
        return {"switched": onetap.switch(conn, payload.ids, today or date.today())}

    @app.post("/whatsapp/suggestions/keep", dependencies=guarded)
    def whatsapp_keep(payload: WhatsAppPick, conn=Depends(get_conn)):
        """Keep these people on Messages: stop suggesting WhatsApp for them."""
        return {"kept": onetap.keep_on_messages(conn, payload.ids)}

    @app.get("/contacts", dependencies=guarded)
    def contacts(days: int | None = None, months: int | None = None,
                 today: date | None = None, conn=Depends(get_conn)):
        """recent_messages: sent + received over the last `days` days or `months` months
        (default the last 3 months), from crm sync-stats."""
        by_contact = tags.tags_by_contact(conn)
        recent = activity.window_totals(conn, today or date.today(), days=days, months=months)
        handles = manage.all_handles(conn)
        born = {r[0] for r in conn.execute("SELECT contact_id FROM occasions WHERE kind = 'birthday'")}
        return [{**dict(r), "is_me": bool(r["is_me"]), "has_birthday": r["id"] in born,
                 "tags": by_contact.get(r["id"], []),
                 "first": names.first(r), "last": names.last(r),
                 "other_handles": handles.get(r["id"], [r["handle"]])[1:],
                 "recent_messages": recent.get(r["id"], 0)}
                for r in manage.list_contacts(conn)]

    @app.get("/chats", dependencies=guarded)
    def chats_list(name: str | None = None, all: bool = False,
                   number: list[str] = Query(default=[]), months: int | None = None,
                   since: date | None = None, today: date | None = None,
                   conn=Depends(get_conn)):
        """Messages chats to add as group contacts: id, name, members, last activity, and
        the contact it already is. Metadata only, never message text. Filters: name
        (substring), number (repeat: chats with all of them), months or since."""
        if months is not None and since is not None:
            raise UserError("Give months or since, not both")
        if months is not None:
            since = chats.since_months(today or date.today(), months)
        return chats.find(conn, settings, name=name, include_direct=all, numbers=number,
                          since=since)

    @app.get("/contacts/stale", dependencies=guarded)
    def stale(days: int = 90, conn=Depends(get_conn)):
        return [dict(r) for r in service.stale_contacts(conn, days)]

    @app.get("/contacts/duplicates", dependencies=guarded)
    def duplicates(conn=Depends(get_conn)):
        """Likely duplicate people, likeliest first, each with why and which to keep."""
        return merge.suggest(conn)

    @app.post("/contacts/duplicates/dismiss", dependencies=guarded)
    def not_duplicates(payload: NotDuplicates, conn=Depends(get_conn)):
        """Not the same person: stop suggesting the pair (undo=true: suggest it again)."""
        merge.not_duplicates(conn, payload.a, payload.b, undo=payload.undo)
        return {"ok": True}

    @app.get("/contacts/{contact_id}/merge/{other_id}", dependencies=guarded)
    def merge_plan(contact_id: int, other_id: int, conn=Depends(get_conn)):
        """What merging other_id into contact_id would move and what it would drop."""
        return merge.plan(conn, contact_id, other_id)

    @app.post("/contacts/{contact_id}/merge", dependencies=guarded)
    def merge_contacts(contact_id: int, payload: MergeIn, conn=Depends(get_conn)):
        """Move everything from other_id into this contact, then delete other_id."""
        done = merge.merge(conn, contact_id, payload.other_id)
        note = service.refresh_messages(conn, settings, date.today())
        return {**done, "contact": _contact_detail(conn, contact_id, date.today()), "sync_note": note}

    @app.post("/contacts/photos/from-contacts", dependencies=guarded)
    def photos_from_contacts(dry_run: bool = False, conn=Depends(get_conn)):
        """Pictures from the Contacts app for the contacts they belong to: fills gaps and
        refreshes earlier ones from Contacts, never replaces one you chose. Takes a while
        (Contacts is asked card by card)."""
        return photos.from_contacts(conn, settings, dry_run=dry_run)

    @app.get("/contacts/photo-ids", dependencies=guarded)
    def photo_ids(conn=Depends(get_conn)):
        """Everyone with a photo: {contact id: photo id}, for drafts, Today and other lists."""
        return {str(k): v for k, v in photos.ids(conn).items()}

    @app.get("/contacts/{contact_id}/photo", dependencies=guarded)
    def photo_get(contact_id: int, conn=Depends(get_conn)):
        """Their picture (a small JPEG). Not cached on disk: it's kept encrypted here."""
        got = photos.get(conn, settings, contact_id)
        if got is None:
            raise HTTPException(404, "no photo")
        mime, data = got
        return Response(data, media_type=mime, headers={"Cache-Control": "private, no-store"})

    @app.put("/contacts/{contact_id}/photo", dependencies=guarded)
    async def photo_put(contact_id: int, request: Request, conn=Depends(get_conn)):
        """The picture as the request body: JPEG, PNG, HEIC, GIF or TIFF, up to 25 MB.
        Kept as a small JPEG; replaces any they had."""
        if int(request.headers.get("content-length") or 0) > photos.MAX_BYTES:
            raise UserError(f"The photo is too big: the most is {photos.MAX_BYTES // media.MB} MB")
        pid = photos.set_photo(conn, settings, contact_id, await request.body())
        return {"photo_id": pid, "photo_source": "upload"}

    @app.delete("/contacts/{contact_id}/photo", dependencies=guarded)
    def photo_delete(contact_id: int, conn=Depends(get_conn)):
        return {"removed": photos.remove(conn, settings, contact_id)}

    @app.get("/contacts/{contact_id}", dependencies=guarded)
    def contact_show(contact_id: int, today: date | None = None, conn=Depends(get_conn)):
        return _contact_detail(conn, contact_id, today or date.today())

    @app.post("/contacts", dependencies=guarded, status_code=201)
    def contact_add(payload: ContactIn, conn=Depends(get_conn)):
        names = [tags._check_name(t) for t in payload.tags]  # fail before adding anyone
        new_id = manage.add_contact(conn, payload.name, payload.handle, payload.kind,
                                    payload.notes, payload.service, payload.nickname,
                                    other_handles=payload.other_handles,
                                    labels=payload.handle_labels if payload.kind == "person" else None)
        if payload.wants_personal:
            manage.edit_contact(conn, new_id, wants_personal=True)
        if names:
            tags.set_contact_tags(conn, new_id, names)
        note = service.refresh_messages(conn, settings, date.today())
        return {**_contact_detail(conn, new_id, date.today()), "sync_note": note}

    @app.patch("/contacts/{contact_id}", dependencies=guarded)
    def contact_edit(contact_id: int, payload: ContactEdit, conn=Depends(get_conn)):
        fields = payload.model_dump(exclude_unset=True, exclude={"tags", "handle_labels"})
        fields = {k: v for k, v in fields.items() if v is not None}
        if not fields and payload.tags is None and not payload.handle_labels:
            raise UserError("Nothing to change")
        names = [tags._check_name(t) for t in payload.tags or []]
        if fields:
            manage.edit_contact(conn, contact_id, **fields)
        if payload.handle_labels:
            manage.set_handle_labels(conn, contact_id, payload.handle_labels)
        if payload.tags is not None:
            tags.set_contact_tags(conn, contact_id, names)
        note = None
        if "handle" in fields or "other_handles" in fields:
            note = service.refresh_messages(conn, settings, date.today())
        return {**_contact_detail(conn, contact_id, date.today()), "sync_note": note}

    @app.delete("/contacts/{contact_id}", dependencies=guarded)
    def contact_remove(contact_id: int, confirm: bool = False, conn=Depends(get_conn)):
        """Deletes the contact with all occasions and messages, sent history included.
        Needs ?confirm=true."""
        manage.get_contact(conn, contact_id)
        if not confirm:
            raise UserError("Removing a contact deletes their sent history too: "
                            "add ?confirm=true")
        return manage.remove_contact(conn, contact_id)

    @app.post("/contacts/{contact_id}/messages", dependencies=guarded, status_code=201)
    def write(contact_id: int, payload: WriteIn, conn=Depends(get_conn)):
        today = date.today()
        new_id = service.write_message(conn, contact_id, payload.body,
                                       payload.send_on or today, today, payload.label,
                                       payload.send_at, attachment_follows=payload.attachment_follows)
        return next(dict(r) for r in service.list_outbox(conn) if r["id"] == new_id)

    @app.get("/status", dependencies=guarded)
    def status():
        """How sending is set up, so the web app can say so."""
        from .demo import active
        from .drafts import llm_problem
        return {"paused": settings.paused, "dry_run": settings.dry_run, "demo": active(),
                "llm": bool(settings.ollama_model) and not llm_problem(settings),
                # Ask Carmen can be used (Ollama set up, local, not the demo); its model.
                "ask": ask.usable(settings), "ask_model": ask.model(settings)}

    @app.get("/preferences", dependencies=guarded)
    def get_preferences(conn=Depends(get_conn)):
        """Your settings (with defaults filled in), the choices for each, and when the
        scheduled daily run last started (UTC)."""
        return _preferences(conn)

    @app.patch("/preferences", dependencies=guarded)
    def patch_preferences(payload: dict[str, str], conn=Depends(get_conn)):
        """Change some settings, e.g. {"theme": "dark", "daily_run_time": "08:30"}. All are
        checked before any is saved."""
        prefs.save(conn, payload)
        return _preferences(conn)

    @app.post("/preferences/reset", dependencies=guarded)
    def reset_preferences(payload: PrefsReset, conn=Depends(get_conn)):
        """Back to the defaults: the given settings ({"keys": [...]}), or all of them ({})."""
        prefs.reset(conn, payload.keys)
        return _preferences(conn)

    @app.get("/export/contacts.vcf", dependencies=guarded)
    def export_vcf(conn=Depends(get_conn)):
        """Everyone (people, not group chats) as a vCard file to download. Not encrypted."""
        from .export import contacts_vcf
        text, _ = contacts_vcf(conn)
        return Response(text, media_type="text/vcard; charset=utf-8", headers={
            "Content-Disposition": f'attachment; filename="contacts-{date.today().isoformat()}.vcf"',
            "Cache-Control": "no-store"})

    @app.get("/contacts/{contact_id}/activity", dependencies=guarded)
    def contact_activity(contact_id: int, months: int = 12, today: date | None = None,
                         conn=Depends(get_conn)):
        """Messages sent and received per month (counts from Messages, never text)."""
        today = today or date.today()
        rhythm = activity.rhythms(conn, today).get(contact_id)
        return {"months": activity.contact_months(conn, contact_id, today, months),
                "last_synced": activity.last_synced(conn),
                "rhythm": {**(rhythm or {}), "text": activity.describe_rhythm(rhythm)}}

    @app.get("/contacts/{contact_id}/patterns", dependencies=guarded)
    def contact_patterns(contact_id: int, ai: bool = False, conn=Depends(get_conn)):
        """Who starts conversations, reply speed, when you talk, kinds of messages, balance
        (from Messages, never text). summary is built from the numbers; ai=true also asks
        the local Ollama model for a plain-words version (only the numbers and a first
        name are sent, and only to this Mac). For a group chat, members lists who's in it
        (linked to their contact when you have one) with the conversations each started
        and the messages each sent there."""
        from . import drafts
        contact = manage.get_contact(conn, contact_id)
        first = drafts.first_name(contact)
        p = patterns.load(conn, contact_id)
        members = patterns.member_rows(conn, p)
        return {
            "patterns": p,
            "members": members,
            "summary": patterns.describe(first, p, members),
            "ai_summary": patterns.describe_with_llm(first, p, settings) if (ai and p) else None,
            "you_start": patterns.start_share(p),
            "busiest_period": patterns.busiest_period(p) if p else None,
            "weekend_share": patterns.weekend_share(p) if p else None,
        }

    # ----- notes, reminders, reaching out -----

    @app.get("/contacts/{contact_id}/notes", dependencies=guarded)
    def notes_list(contact_id: int, conn=Depends(get_conn)):
        """Notes and logged calls / catch-ups, newest first (type: note or touch)."""
        return notes.timeline(conn, contact_id)

    @app.get("/contacts/{contact_id}/timeline", dependencies=guarded)
    def contact_timeline(contact_id: int, types: str | None = None, today: date | None = None,
                         conn=Depends(get_conn)):
        """Everything about them by date, newest first. types: comma-separated
        (message, note, touch, call, texts, gift, reminder, milestone, contact); none = all."""
        wanted = [t.strip() for t in types.split(",") if t.strip()] if types else None
        return timeline.build(conn, contact_id, today or date.today(), wanted)

    @app.get("/notes", dependencies=guarded)
    def notes_recent(q: str | None = None, limit: int = Query(20, ge=1, le=200),
                     conn=Depends(get_conn)):
        """Notes across everyone, newest first; q matches words in the note or the name."""
        return notes.recent_notes(conn, q, limit)

    @app.post("/contacts/{contact_id}/notes", dependencies=guarded, status_code=201)
    def note_add(contact_id: int, payload: NoteIn, today: date | None = None, conn=Depends(get_conn)):
        return {"id": notes.add_note(conn, contact_id, payload.body, today or date.today(), payload.day)}

    @app.patch("/notes/{note_id}", dependencies=guarded)
    def note_edit(note_id: int, payload: NoteEdit, today: date | None = None, conn=Depends(get_conn)):
        notes.edit_note(conn, note_id, today or date.today(), body=payload.body, day=payload.day)
        return dict(notes.get_note(conn, note_id))

    @app.delete("/notes/{note_id}", dependencies=guarded)
    def note_remove(note_id: int, conn=Depends(get_conn)):
        notes.remove_note(conn, note_id)
        return {"removed": note_id}

    @app.post("/contacts/{contact_id}/touches", dependencies=guarded, status_code=201)
    def touch_add(contact_id: int, payload: TouchIn, today: date | None = None, conn=Depends(get_conn)):
        """Log a call, a catch-up in person or another contact Messages can't see; it
        counts as being in touch for reach-out reminders."""
        return {"id": notes.add_touch(conn, contact_id, today or date.today(), payload.kind,
                                      payload.day, payload.note)}

    @app.delete("/touches/{touch_id}", dependencies=guarded)
    def touch_remove(touch_id: int, conn=Depends(get_conn)):
        notes.remove_touch(conn, touch_id)
        return {"removed": touch_id}

    # ----- events -----

    @app.get("/events", dependencies=guarded)
    def events_list(q: str | None = None, label: str | None = None, conn=Depends(get_conn)):
        """Every event, newest first; q matches the name, place, notes, a label or who was
        there; label: only events with it."""
        return events.list_events(conn, q, date.today(), label)

    @app.get("/events/labels", dependencies=guarded)
    def events_labels(conn=Depends(get_conn)):
        """Every event label, with how many events have it, most used first."""
        return events.all_labels(conn)

    @app.post("/events/calendar/preview", dependencies=guarded)
    def events_calendar_preview(payload: CalendarRange, conn=Depends(get_conn)):
        """Read this Mac's Calendar app for events starting from start to end: each as it
        would come in, with the contacts among its attendees and whether it's in already.
        Nothing is saved."""
        items = maccalendar.preview(conn, maccalendar.read(payload.start, payload.end))
        return {"items": items, "calendars": sorted({x["calendar"] for x in items if x["calendar"]})}

    @app.post("/events/calendar/import", dependencies=guarded)
    def events_calendar_import(payload: CalendarImport, today: date | None = None, conn=Depends(get_conn)):
        """Add the picked preview items that aren't in yet."""
        r = maccalendar.import_items(conn, payload.items, today or date.today())
        return {"added": len(r["added"]), "skipped": r["skipped"], "by_key": r["by_key"]}

    @app.post("/events", dependencies=guarded, status_code=201)
    def event_add(payload: EventIn, today: date | None = None, conn=Depends(get_conn)):
        """A new event; tags: everyone with them is added too (people, not you or archived)."""
        people = [*payload.contact_ids, *(events.tagged_people(conn, payload.tags) if payload.tags else [])]
        return {"id": events.add(conn, payload.name, payload.day, today or date.today(), place=payload.place,
                                 notes_text=payload.notes, people=people, met=payload.met_ids,
                                 starts_at=payload.starts_at, ends_at=payload.ends_at,
                                 follow_up=payload.follow_up, labels=payload.labels)}

    @app.get("/events/{event_id}", dependencies=guarded)
    def event_get(event_id: int, today: date | None = None, conn=Depends(get_conn)):
        """The event and its people (with their message after it, once drafted). upcoming:
        it's after today; follow_up_on: when its message after goes."""
        return events.get(conn, event_id, today or date.today())

    @app.patch("/events/{event_id}", dependencies=guarded)
    def event_edit(event_id: int, payload: EventEdit, today: date | None = None, conn=Depends(get_conn)):
        given = payload.model_fields_set
        times = {k: (getattr(payload, k) or "") for k in ("starts_at", "ends_at") if k in given}
        events.edit(conn, event_id, today or date.today(), name=payload.name, day=payload.day,
                    place=payload.place, notes_text=payload.notes, follow_up=payload.follow_up,
                    labels=payload.labels, **times)
        return events.get(conn, event_id, today or date.today())

    @app.delete("/events/{event_id}", dependencies=guarded)
    def event_remove(event_id: int, conn=Depends(get_conn)):
        events.remove(conn, event_id)
        return {"removed": event_id}

    @app.post("/events/{event_id}/follow-ups", dependencies=guarded)
    def event_follow_ups(event_id: int, today: date | None = None, conn=Depends(get_conn)):
        """Draft the message after it now for anyone there without one (once it's over)."""
        events.get(conn, event_id)
        return {"drafted": len(events.plan_follow_ups(conn, today or date.today(), event_id))}

    @app.post("/events/{event_id}/people", dependencies=guarded)
    def event_people_add(event_id: int, payload: EventPeopleIn, conn=Depends(get_conn)):
        """Add people by id, and everyone with the tags given. added: new; already: (by tag)
        there before."""
        if not payload.contact_ids and not payload.tags:
            raise UserError("Say who: contact ids or a tag")
        added = events.add_people(conn, event_id, payload.contact_ids, met=payload.met) if payload.contact_ids else 0
        if not payload.tags:
            return {"added": added}
        by_tag = events.add_tagged(conn, event_id, payload.tags, met=payload.met)
        return {"added": added + by_tag["added"], "already": by_tag["already"]}

    @app.post("/events/{event_id}/tag", dependencies=guarded)
    def event_tag_people(event_id: int, payload: EventTagIn, conn=Depends(get_conn)):
        """Give everyone there (or only those you met there) a contact tag, made if new.
        tagged: new; already: had it; added: holidays the tag gave them."""
        return events.tag_people(conn, event_id, payload.tag, met_only=payload.met_only)

    @app.post("/events/{event_id}/people/remove", dependencies=guarded)
    def event_people_remove(event_id: int, payload: ContactIds, conn=Depends(get_conn)):
        return {"removed": events.remove_people(conn, event_id, payload.contact_ids)}

    @app.patch("/events/{event_id}/people/{contact_id}", dependencies=guarded)
    def event_person_edit(event_id: int, contact_id: int, payload: EventPersonEdit, conn=Depends(get_conn)):
        events.set_person(conn, event_id, contact_id, met=payload.met, note=payload.note)
        return events.get(conn, event_id, date.today())

    @app.get("/contacts/{contact_id}/events", dependencies=guarded)
    def contact_events(contact_id: int, conn=Depends(get_conn)):
        """The events they were at, newest first."""
        return events.for_contact(conn, contact_id)

    # ----- connections -----

    @app.get("/connections", dependencies=guarded)
    def connections_graph(conn=Depends(get_conn)):
        """The connections graph: nodes, edges, circles, the most connected, the biggest
        connector and suggestions."""
        return connections.graph(conn)

    @app.get("/contacts/{contact_id}/connections", dependencies=guarded)
    def contact_connections(contact_id: int, conn=Depends(get_conn)):
        return connections.for_contact(conn, contact_id)

    @app.put("/contacts/{contact_id}/met-through", dependencies=guarded)
    def contact_met_through(contact_id: int, payload: MetThroughIn, conn=Depends(get_conn)):
        connections.set_met_through(conn, contact_id, payload.through_id, note=payload.note,
                                    event_id=payload.event_id)
        return connections.for_contact(conn, contact_id)

    @app.put("/contacts/{contact_id}/how-met", dependencies=guarded)
    def contact_how_met(contact_id: int, payload: HowMetIn, conn=Depends(get_conn)):
        connections.set_how_met(conn, contact_id, date.today(), place=payload.place, on=payload.on,
                                through_id=payload.through_id, note=payload.note, event_id=payload.event_id)
        return connections.how_met(conn, contact_id)

    @app.post("/contacts/{contact_id}/how-met/event", dependencies=guarded, status_code=201)
    def contact_how_met_event(contact_id: int, payload: MetEventIn, conn=Depends(get_conn)):
        """Make an event of how you met (named by you, that day, there), linked to it."""
        return {"id": connections.make_met_event(conn, contact_id, date.today(), payload.name, payload.description,
                                                 payload.people),
                "how_met": connections.how_met(conn, contact_id)}

    @app.post("/connections", dependencies=guarded, status_code=201)
    def connection_add(payload: LinkIn, conn=Depends(get_conn)):
        return {"id": connections.link(conn, payload.a, payload.b, payload.kind, payload.note)}

    @app.patch("/connections/{link_id}", dependencies=guarded)
    def connection_edit(link_id: int, payload: LinkEdit, conn=Depends(get_conn)):
        connections.edit(conn, link_id, kind=payload.kind, note=payload.note)
        return dict(connections.get(conn, link_id))

    @app.delete("/connections/{link_id}", dependencies=guarded)
    def connection_remove(link_id: int, conn=Depends(get_conn)):
        connections.unlink(conn, link_id)
        return {"removed": link_id}

    @app.post("/connections/dismiss", dependencies=guarded)
    def connection_dismiss(payload: PairIn, conn=Depends(get_conn)):
        """"Not related": the pair isn't suggested again."""
        connections.dismiss(conn, payload.a, payload.b)
        return {"dismissed": [payload.a, payload.b]}

    @app.get("/circles", dependencies=guarded)
    def circles_list(conn=Depends(get_conn)):
        """Your named circles, each with its people."""
        return connections.list_circles(conn)

    @app.post("/circles", dependencies=guarded, status_code=201)
    def circle_add(payload: CircleIn, conn=Depends(get_conn)):
        return {"id": connections.new_circle(conn, payload.name, payload.contact_ids)}

    @app.patch("/circles/{circle_id}", dependencies=guarded)
    def circle_rename(circle_id: int, payload: CircleEdit, conn=Depends(get_conn)):
        connections.rename_circle(conn, circle_id, payload.name)
        return dict(connections.get_circle(conn, circle_id))

    @app.delete("/circles/{circle_id}", dependencies=guarded)
    def circle_remove(circle_id: int, conn=Depends(get_conn)):
        connections.delete_circle(conn, circle_id)
        return {"removed": circle_id}

    @app.post("/circles/{circle_id}/people", dependencies=guarded)
    def circle_people_add(circle_id: int, payload: ContactIds, conn=Depends(get_conn)):
        return {"added": connections.add_to_circle(conn, circle_id, payload.contact_ids)}

    @app.post("/circles/{circle_id}/message", dependencies=guarded, status_code=201)
    def circle_message(circle_id: int, payload: CircleMessage, conn=Depends(get_conn)):
        """Draft the same note for everyone in the circle; each is approved on its own."""
        today = date.today()
        ids = connections.message_circle(conn, circle_id, payload.body, payload.send_on or today, today,
                                         payload.label, payload.send_at)
        return {"drafted": len(ids), "ids": ids}

    @app.get("/circles/{circle_id}/group-chat", dependencies=guarded)
    def circle_group_chat(circle_id: int, conn=Depends(get_conn)):
        """Start a group chat with a circle: its people, a link that opens Messages with them
        filled in (you send the first message), and group chats you already have with exactly
        them. Metadata only."""
        return chats.for_circle(conn, settings, circle_id)

    @app.post("/circles/{circle_id}/people/remove", dependencies=guarded)
    def circle_people_remove(circle_id: int, payload: ContactIds, conn=Depends(get_conn)):
        return {"removed": connections.remove_from_circle(conn, circle_id, payload.contact_ids)}

    @app.get("/today", dependencies=guarded)
    def today_view(today: date | None = None, conn=Depends(get_conn)):
        """The Today page: today's occasions and what's happening about each, drafts
        waiting, reminders due, who to reach out to first, and the week's dates."""
        return today_mod.overview(conn, today or date.today())

    @app.get("/counts", dependencies=guarded)
    def counts_view(today: date | None = None, conn=Depends(get_conn)):
        """The numbers in the menu: {drafts, reach_out}."""
        return today_mod.counts(conn, today or date.today())

    @app.get("/calendar", dependencies=guarded)
    def calendar_view(start: date, end: date, today: date | None = None, conn=Depends(get_conn)):
        """Everything from start to end (both included, at most 100 days): birthdays,
        anniversaries and other dates, holidays, messages going out, follow-up reminders,
        and who's due a message (from today on). Soonest first."""
        today = today or date.today()
        return {"start": start.isoformat(), "end": end.isoformat(), "today": today.isoformat(),
                "events": agenda.combine_shared(conn, agenda.events(conn, start, end, today))}

    # ----- family and gift ideas -----

    @app.get("/contacts/{contact_id}/family", dependencies=guarded)
    def family_list(contact_id: int, today: date | None = None, conn=Depends(get_conn)):
        """Their partner, children, parents, siblings and others: contacts (linked both ways)
        or names with a birthday. Each has next_birthday and turns when known."""
        return family.list_for(conn, contact_id, today or date.today())

    @app.post("/contacts/{contact_id}/family", dependencies=guarded, status_code=201)
    def family_add(contact_id: int, payload: RelativeIn, today: date | None = None, conn=Depends(get_conn)):
        rid = family.add(conn, contact_id, payload.relation, other_id=payload.other_id,
                         name=payload.name, birthday=payload.birthday)
        return next(r for r in family.list_for(conn, contact_id, today or date.today()) if r["id"] == rid)

    @app.patch("/family/{relation_id}", dependencies=guarded)
    def family_edit(relation_id: int, payload: RelativeEdit, today: date | None = None, conn=Depends(get_conn)):
        if all(v is None for v in payload.model_dump().values()):
            raise UserError("Nothing to change")
        family.edit(conn, relation_id, relation_word=payload.relation, name=payload.name,
                    birthday=payload.birthday, share_anniversary=payload.share_anniversary)
        row = family.get(conn, relation_id)
        return next(r for r in family.list_for(conn, row["contact_id"], today or date.today())
                    if r["id"] == relation_id)

    @app.delete("/family/{relation_id}", dependencies=guarded)
    def family_remove(relation_id: int, conn=Depends(get_conn)):
        family.remove(conn, relation_id)
        return {"removed": relation_id}

    @app.get("/contacts/{contact_id}/gifts", dependencies=guarded)
    def gift_list(contact_id: int, today: date | None = None, conn=Depends(get_conn)):
        """Gift ideas (not given yet first) and when their birthday is."""
        upcoming = next((e for e in gifts.coming_up(conn, today or date.today()) if e["contact_id"] == contact_id),
                        None)
        return {"ideas": gifts.list_for(conn, contact_id),
                "birthday_in_days": upcoming["days"] if upcoming else None}

    @app.post("/contacts/{contact_id}/gifts", dependencies=guarded, status_code=201)
    def gift_add(contact_id: int, payload: GiftIn, conn=Depends(get_conn)):
        return dict(gifts.get(conn, gifts.add(conn, contact_id, payload.body)))

    @app.patch("/gifts/{gift_id}", dependencies=guarded)
    def gift_edit(gift_id: int, payload: GiftEdit, conn=Depends(get_conn)):
        gifts.edit(conn, gift_id, text=payload.body, given=payload.given, given_on=payload.given_on)
        return dict(gifts.get(conn, gift_id))

    @app.delete("/gifts/{gift_id}", dependencies=guarded)
    def gift_remove(gift_id: int, conn=Depends(get_conn)):
        gifts.remove(conn, gift_id)
        return {"removed": gift_id}

    @app.get("/reminders", dependencies=guarded)
    def reminders_list(contact_id: int | None = None, done: bool = False, due: bool = False,
                       today: date | None = None, conn=Depends(get_conn)):
        """Open follow-up reminders soonest first (days_left < 0: overdue). done=true adds
        the finished ones; due=true only those due today or earlier."""
        return reminders.list_reminders(conn, today or date.today(), contact_id=contact_id,
                                        include_done=done, due_only=due)

    @app.post("/contacts/{contact_id}/reminders", dependencies=guarded, status_code=201)
    def reminder_add(contact_id: int, payload: ReminderIn, today: date | None = None,
                     conn=Depends(get_conn)):
        today = today or date.today()
        if (payload.due_on is None) == (payload.in_days is None):
            raise UserError("Give due_on or in_days")
        if payload.in_days is not None and payload.in_days < 0:
            raise UserError("in_days can't be negative")
        on = payload.due_on or today + timedelta(days=payload.in_days)
        rid = reminders.add(conn, contact_id, payload.body, on, today)
        return next(r for r in reminders.list_reminders(conn, today, contact_id=contact_id)
                    if r["id"] == rid)

    @app.patch("/reminders/{reminder_id}", dependencies=guarded)
    def reminder_edit(reminder_id: int, payload: ReminderEdit, today: date | None = None,
                      conn=Depends(get_conn)):
        if payload.body is None and payload.due_on is None and payload.done is None:
            raise UserError("Nothing to change")
        if payload.body is not None or payload.due_on is not None:
            reminders.edit(conn, reminder_id, body=payload.body, due_on=payload.due_on)
        if payload.done is not None:
            reminders.mark_done(conn, [reminder_id], undo=not payload.done)
        row = reminders.get(conn, reminder_id)
        return {**dict(row), "days_left": (date.fromisoformat(row["due_on"]) - (today or date.today())).days}

    @app.delete("/reminders/{reminder_id}", dependencies=guarded)
    def reminder_remove(reminder_id: int, conn=Depends(get_conn)):
        reminders.remove(conn, reminder_id)
        return {"removed": reminder_id}

    @app.get("/due", dependencies=guarded)
    def due_list(all: bool = False, tag: str | None = None, today: date | None = None,
                 conn=Depends(get_conn)):
        """Who's due a message (past their interval, or well past their usual rhythm),
        most overdue first, each with the reasons, latest note and who usually starts.
        all=true: everyone with an interval or rhythm, with due_in and snoozed_until."""
        rows = reminders.due(conn, today or date.today(), everyone=all, tag=tag)
        return [{**r, "summary": reminders.describe_due(r) if r["due"] else None,
                 "who_starts": reminders.who_starts(r["you_start"])} for r in rows]

    @app.patch("/contacts/{contact_id}/keep-in-touch", dependencies=guarded)
    def keep_in_touch(contact_id: int, payload: KeepInTouch, today: date | None = None,
                      conn=Depends(get_conn)):
        fields = payload.model_dump(exclude_unset=True)
        if not fields:
            raise UserError("Nothing to change")
        if "every_days" in fields:
            reminders.set_contact_every(conn, contact_id, payload.every_days)
        if "snoozed_until" in fields:
            if payload.snoozed_until and payload.snoozed_until <= (today or date.today()):
                raise UserError("Pick a day after today")
            reminders.snooze(conn, contact_id, payload.snoozed_until)
        return _contact_detail(conn, contact_id, today or date.today())

    # ----- reports -----

    @app.get("/report", dependencies=guarded)
    def report(months: int = 6, tag: str | None = None,
               sort: Literal["silence", "most", "least", "name"] = "silence",
               slipping: bool = False, today: date | None = None, conn=Depends(get_conn)):
        """Everyone (or one tag) with sent/received totals over the last N months, each
        person's usual gap and whether they're slipping. sort: silence (longest first,
        default), most / least messages, or name. slipping=true: only those, most overdue
        first."""
        return activity.report(conn, today or date.today(), months, tag, sort,
                               slipping_only=slipping)

    @app.get("/report/compare", dependencies=guarded)
    def report_compare(ids: str, months: int = 12, today: date | None = None, conn=Depends(get_conn)):
        """Up to three people side by side, month by month (ids: comma-separated, in the
        order their lines are coloured): messages and calls."""
        try:
            wanted = [int(x) for x in ids.split(",") if x.strip()]
        except ValueError:
            raise UserError("ids: contact ids separated by commas") from None
        return activity.compare(conn, wanted, today or date.today(), months)

    @app.get("/report/tags", dependencies=guarded)
    def report_tags(months: int = 6, today: date | None = None, conn=Depends(get_conn)):
        return activity.tag_report(conn, today or date.today(), months)

    # ----- importing from a vCard file -----

    @app.post("/import/vcard/preview", dependencies=guarded)
    def vcard_preview(payload: VcardPreview, conn=Depends(get_conn)):
        """What importing would do, card by card (nothing is changed). months / since keep
        people you've messaged since then (needs Messages' database)."""
        if payload.months is not None and payload.since is not None:
            raise UserError("Give months or since, not both")
        since = payload.since or (chats.since_months(date.today(), payload.months)
                                  if payload.months is not None else None)
        last_seen = None
        if since:
            try:
                last_seen = chatdb.last_seen_by_handle(settings)
            except Exception as exc:
                raise UserError(f"Filtering by when you last messaged needs your Messages "
                                f"history ({exc}): give the app running crm serve Full Disk "
                                "Access, or drop that filter") from None
        return vcard.preview(conn, payload.text, name=payload.name,
                             with_birthday=payload.with_birthday, last_seen=last_seen, since=since,
                             who=payload.who)

    @app.post("/import/mac-contacts", dependencies=guarded)
    def mac_contacts():
        """Everyone in this Mac's Contacts app as vCard text, for /import/vcard/preview and
        /import/vcard. Only names, nickname, numbers, emails, birthday, other dates and
        groups are asked for; nothing is saved. macOS asks once to allow it."""
        text, count = maccontacts.read_vcard()
        return {"text": text, "count": count}

    @app.post("/import/vcard", dependencies=guarded)
    def vcard_import(payload: VcardImport, conn=Depends(get_conn)):
        """Import the chosen cards (indexes from the preview)."""
        done = vcard.apply(conn, payload.text, payload.indexes, tag_names=payload.tags,
                           groups_as_tags=payload.groups_as_tags)
        note = (service.refresh_messages(conn, settings, date.today())
                if done["added"] or done["updated"] else None)
        return {**done, "sync_note": note}

    # ----- occasions -----

    @app.get("/occasions", dependencies=guarded)
    def occasions_list(contact_id: int | None = None, today: date | None = None,
                       conn=Depends(get_conn)):
        by_holiday = {h.id: h for h in holidays.load(conn)}
        return [_occasion_dict(o, by_holiday, today or date.today())
                for o in manage.list_occasions(conn, contact_id)]

    @app.get("/occasions/{occasion_id}", dependencies=guarded)
    def occasion_show(occasion_id: int, today: date | None = None, conn=Depends(get_conn)):
        by_holiday = {h.id: h for h in holidays.load(conn)}
        return _occasion_dict(_occasion_row(conn, occasion_id), by_holiday,
                              today or date.today())

    @app.post("/contacts/{contact_id}/occasions", dependencies=guarded, status_code=201)
    def occasion_add(contact_id: int, payload: OccasionIn, conn=Depends(get_conn)):
        if payload.kind == "holiday" and payload.date:
            raise UserError("A holiday's date comes from the holiday: send `holiday`, not `date`")
        if payload.kind != "holiday" and payload.holiday:
            raise UserError("`holiday` is only for kind holiday")
        new_id = manage.add_occasion(
            conn, contact_id, payload.kind, payload.date,
            label=payload.holiday if payload.kind == "holiday" else payload.label,
            lead_days=payload.lead_days, template=payload.template)
        return occasion_show(new_id, None, conn)

    @app.patch("/occasions/{occasion_id}", dependencies=guarded)
    def occasion_edit(occasion_id: int, payload: OccasionEdit, conn=Depends(get_conn)):
        retired = manage.edit_occasion(conn, occasion_id, when=payload.date,
                                       label=payload.label, lead_days=payload.lead_days,
                                       template=payload.template)
        return {**occasion_show(occasion_id, None, conn), "skipped_messages": retired}

    @app.delete("/occasions/{occasion_id}", dependencies=guarded)
    def occasion_remove(occasion_id: int, conn=Depends(get_conn)):
        occ = manage.get_occasion(conn, occasion_id)
        retired = manage.remove_occasion(conn, occasion_id)
        return {"removed": occasion_id, "skipped_messages": retired,
                "excluded_from_tag": occ["source"] == "tag"}

    # ----- planning -----

    @app.post("/plan", dependencies=guarded)
    def plan(payload: PlanIn | None = None, conn=Depends(get_conn)):
        today = (payload.today if payload else None) or date.today()
        ids = service.plan_drafts(conn, settings, today)
        by_id = {r["id"]: r for r in service.list_outbox(conn)}
        return {"created": [{**dict(by_id[i]), "note": service.show_note(by_id[i]["note"], i)
                             if by_id[i]["note"] else None} for i in ids if i in by_id],
                "warnings": manage.holiday_warnings(conn, today)}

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
            lead_days=payload.lead_days, send_at=payload.send_at, send_exact=payload.send_exact)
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
        every = {r["id"]: r["every_days"] for r in conn.execute("SELECT id, every_days FROM tags")}
        return [{**dict(r), "holidays": r["holidays"].split(", ") if r["holidays"] else [],
                 "every_days": every.get(r["id"])}
                for r in tags.list_tags(conn)]

    @app.get("/tags/{tag}/contacts", dependencies=guarded)
    def tag_members(tag: str, conn=Depends(get_conn)):
        return [{"id": r["id"], "name": r["name"]} for r in tags.members(conn, tag)]

    @app.post("/tags/{tag}/contacts", dependencies=guarded)
    def tag_add(tag: str, payload: ContactIds, conn=Depends(get_conn)):
        return tags.tag_contacts(conn, tag, payload.contact_ids)

    @app.post("/tags/{tag}/contacts/remove", dependencies=guarded)
    def tag_remove_many(tag: str, payload: ContactIds, conn=Depends(get_conn)):
        """Take the tag off several people at once."""
        return tags.untag_contacts(conn, tag, payload.contact_ids)

    @app.delete("/tags/{tag}/contacts/{contact_id}", dependencies=guarded)
    def tag_remove(tag: str, contact_id: int, conn=Depends(get_conn)):
        return tags.untag_contacts(conn, tag, [contact_id])

    @app.post("/tags/{tag}/terms", dependencies=guarded)
    def tag_terms(tag: str, payload: TagTerms, conn=Depends(get_conn)):
        """What you call everyone with the tag; only people with none yet, unless replace."""
        return tags.set_terms(conn, tag, payload.terms, replace=payload.replace, add=payload.add,
                              contact_ids=payload.contact_ids)

    @app.patch("/tags/{tag}", dependencies=guarded)
    def tag_rename(tag: str, payload: TagRename, conn=Depends(get_conn)):
        fields = payload.model_dump(exclude_unset=True)
        if not fields:
            raise UserError("Nothing to change")
        if "every_days" in fields:
            reminders.set_tag_every(conn, tag, reminders.parse_every(payload.every_days))
        if payload.protected is not None:
            tags.set_protected(conn, tag, payload.protected)
        if payload.reach_out is not None:
            tags.set_reach_out(conn, tag, payload.reach_out)
        if payload.name is not None:
            tags.rename(conn, tag, payload.name)
        row = tags.get(conn, payload.name or tag)
        return {"name": row["name"], "every_days": row["every_days"], "protected": bool(row["protected"]),
                "reach_out": bool(row["reach_out"])}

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
        result = messages.import_pool(conn, payload.holiday, payload.text, tag=payload.tag)
        return {"holiday": result["holiday"], "tag": result["tag"], "skipped": result["skipped"],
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

    # ----- web app (built from web/ with `npm run build`) -----

    @app.get("/", include_in_schema=False)
    def root():
        return RedirectResponse("/app/")

    @app.get("/app", include_in_schema=False)
    @app.get("/app/{path:path}", include_in_schema=False)
    def web_app(path: str = ""):
        if not (WEB_DIST / "index.html").exists():
            return JSONResponse({"detail": "The web app isn't built: cd web && npm install "
                                           "&& npm run build"}, status_code=404)
        target = (WEB_DIST / path).resolve()
        if path and target.is_file() and target.is_relative_to(WEB_DIST.resolve()):
            file = target
        else:
            file = WEB_DIST / "index.html"  # app routes like /app/contacts/4
        headers = {"Content-Security-Policy": CSP, "X-Content-Type-Options": "nosniff",
                   "Referrer-Policy": "no-referrer"}
        if file.name == "index.html":
            headers["Cache-Control"] = "no-store"  # always pick up a new build
        return FileResponse(file, headers=headers)

    return app


def serve() -> None:
    import uvicorn

    settings = config.load()
    app = create_app(settings, api_token(settings))
    print(f"Web app: http://{HOST}:{PORT}/app/   (log in with `crm api-token`)")
    if not (WEB_DIST / "index.html").exists():
        print("  not built yet: cd web && npm install && npm run build")
    print(f"API docs: http://{HOST}:{PORT}/docs")
    uvicorn.run(app, host=HOST, port=PORT)
