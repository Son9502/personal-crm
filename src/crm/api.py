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

import secrets

from fastapi import Depends, FastAPI, Header, HTTPException, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from . import config, db, service
from .config import Settings

HOST = "127.0.0.1"
PORT = 8765
ALLOWED_HOSTS = {"127.0.0.1", "localhost"}


class BodyEdit(BaseModel):
    body: str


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

    def check_token(x_crm_token: str | None = Header(default=None)):
        if x_crm_token is None or not secrets.compare_digest(x_crm_token, token):
            raise HTTPException(status_code=401, detail="missing or bad X-CRM-Token")

    def get_conn():
        conn = db.connect(settings)
        try:
            yield conn
        finally:
            conn.close()

    guarded = [Depends(check_token)]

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

    @app.get("/contacts", dependencies=guarded)
    def contacts(conn=Depends(get_conn)):
        rows = conn.execute("SELECT id, name, kind, handle, notes FROM contacts ORDER BY name")
        return [dict(r) for r in rows]

    @app.get("/contacts/stale", dependencies=guarded)
    def stale(days: int = 90, conn=Depends(get_conn)):
        return [dict(r) for r in service.stale_contacts(conn, days)]

    return app


def serve() -> None:
    import uvicorn

    settings = config.load()
    app = create_app(settings, api_token(settings))
    print(f"API on http://{HOST}:{PORT}/docs (send X-CRM-Token; `crm api-token` prints it)")
    uvicorn.run(app, host=HOST, port=PORT)
