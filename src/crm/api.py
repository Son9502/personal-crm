"""Local HTTP API for a future UI. Bound to 127.0.0.1 only. Try it at http://127.0.0.1:8765/docs"""

from __future__ import annotations

from fastapi import Depends, FastAPI, Header, HTTPException
from pydantic import BaseModel

from . import config, db, service

settings = config.load()
app = FastAPI(title="personal-crm", version="0.1.0")


def get_conn():
    conn = db.connect(settings)
    try:
        yield conn
    finally:
        conn.close()


def check_token(x_crm_token: str | None = Header(default=None)):
    if settings.api_token and x_crm_token != settings.api_token:
        raise HTTPException(status_code=401, detail="bad token")


class BodyEdit(BaseModel):
    body: str


@app.get("/outbox", dependencies=[Depends(check_token)])
def outbox(status: str | None = None, conn=Depends(get_conn)):
    return [dict(r) for r in service.list_outbox(conn, status)]


@app.post("/outbox/{outbox_id}/approve", dependencies=[Depends(check_token)])
def approve(outbox_id: int, conn=Depends(get_conn)):
    if not service.set_status(conn, outbox_id, "approved"):
        raise HTTPException(409, "not in an approvable state")
    return {"ok": True}


@app.post("/outbox/{outbox_id}/skip", dependencies=[Depends(check_token)])
def skip(outbox_id: int, conn=Depends(get_conn)):
    if not service.set_status(conn, outbox_id, "skipped"):
        raise HTTPException(409, "not in a skippable state")
    return {"ok": True}


@app.patch("/outbox/{outbox_id}", dependencies=[Depends(check_token)])
def edit(outbox_id: int, payload: BodyEdit, conn=Depends(get_conn)):
    if not service.edit_body(conn, outbox_id, payload.body):
        raise HTTPException(409, "not editable")
    return {"ok": True}


@app.get("/contacts", dependencies=[Depends(check_token)])
def contacts(conn=Depends(get_conn)):
    rows = conn.execute("SELECT id, name, kind, handle, notes FROM contacts ORDER BY name")
    return [dict(r) for r in rows]


@app.get("/contacts/stale", dependencies=[Depends(check_token)])
def stale(days: int = 90, conn=Depends(get_conn)):
    return [dict(r) for r in service.stale_contacts(conn, days)]


def serve() -> None:
    import uvicorn

    uvicorn.run(app, host="127.0.0.1", port=8765)
