"""Loopback-only FastAPI dashboard for the local Divar chat archive."""
from __future__ import annotations

import argparse
import os
import tempfile
from pathlib import Path
from typing import Annotated
from urllib.parse import urlsplit

import uvicorn
from fastapi import FastAPI, File, HTTPException, Query, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.trustedhost import TrustedHostMiddleware

from .local_store import DEFAULT_MAX_IMPORT_BYTES, ImportErrorDetail, SQLiteChatStore

STATIC_DIR = Path(__file__).with_name("static")
DEFAULT_DB = Path.home() / ".local" / "share" / "myd-divar-chat" / "archive.sqlite3"
ALLOWED_CLIENTS = {"127.0.0.1", "::1", "testclient"}


def _default_db_path() -> Path:
    return Path(os.environ.get("MYD_CHAT_DB", str(DEFAULT_DB))).expanduser()


def create_app(database_path: str | Path | None = None) -> FastAPI:
    db_path = Path(database_path).expanduser() if database_path else _default_db_path()
    db_path.parent.mkdir(parents=True, exist_ok=True)
    try:
        db_path.parent.chmod(0o700)
    except OSError:
        pass

    store = SQLiteChatStore(db_path)
    try:
        db_path.chmod(0o600)
    except OSError:
        pass

    app = FastAPI(
        title="MYD Divar Chat Manager",
        version="0.3.0",
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
    )
    app.state.store = store
    app.state.max_import_bytes = DEFAULT_MAX_IMPORT_BYTES
    app.add_middleware(
        TrustedHostMiddleware,
        allowed_hosts=["127.0.0.1", "localhost", "testserver"],
    )

    @app.middleware("http")
    async def local_only_and_origin_guard(request: Request, call_next):
        client_host = request.client.host if request.client else ""
        if client_host not in ALLOWED_CLIENTS:
            return JSONResponse(status_code=403, content={"detail": "دسترسی فقط از دستگاه محلی مجاز است."})

        if request.method in {"POST", "PUT", "PATCH", "DELETE"}:
            fetch_site = request.headers.get("sec-fetch-site", "")
            if fetch_site == "cross-site":
                return JSONResponse(status_code=403, content={"detail": "درخواست cross-site رد شد."})
            origin = request.headers.get("origin")
            if origin:
                origin_host = urlsplit(origin).netloc
                if origin_host != request.headers.get("host"):
                    return JSONResponse(status_code=403, content={"detail": "Origin درخواست معتبر نیست."})
        return await call_next(request)

    @app.get("/", include_in_schema=False)
    async def dashboard():
        return FileResponse(STATIC_DIR / "index.html")

    app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")

    @app.get("/api/health")
    async def health():
        counts = store.counts()
        return {
            "status": "ok",
            "database": str(store.database_path),
            "counts": counts,
            "schema_version": 1,
        }

    @app.get("/api/chats")
    async def list_chats(
        q: Annotated[str, Query(max_length=120)] = "",
        limit: Annotated[int, Query(ge=1, le=100)] = 30,
        offset: Annotated[int, Query(ge=0)] = 0,
    ):
        search = f"%{q.strip()}%"
        with store.connect() as db:
            total = db.execute(
                """SELECT COUNT(*) FROM chats c
                   WHERE (? = '' OR COALESCE(c.contact_name, '') LIKE ?
                      OR COALESCE(c.ad_id, '') LIKE ?
                      OR c.chat_id LIKE ?
                      OR EXISTS (SELECT 1 FROM messages m
                                 WHERE m.chat_id=c.chat_id AND m.text LIKE ?))""",
                (q.strip(), search, search, search, search),
            ).fetchone()[0]
            rows = db.execute(
                """SELECT c.chat_id, c.ad_id, c.contact_name, c.last_message_at,
                          (SELECT COUNT(*) FROM messages m WHERE m.chat_id=c.chat_id)
                              AS message_count,
                          (SELECT m.text FROM messages m WHERE m.chat_id=c.chat_id
                           ORDER BY m.timestamp DESC, m.rowid DESC LIMIT 1) AS last_message,
                          (SELECT m.timestamp FROM messages m WHERE m.chat_id=c.chat_id
                           ORDER BY m.timestamp DESC, m.rowid DESC LIMIT 1) AS last_timestamp
                   FROM chats c
                   WHERE (? = '' OR COALESCE(c.contact_name, '') LIKE ?
                      OR COALESCE(c.ad_id, '') LIKE ?
                      OR c.chat_id LIKE ?
                      OR EXISTS (SELECT 1 FROM messages m
                                 WHERE m.chat_id=c.chat_id AND m.text LIKE ?))
                   ORDER BY COALESCE(last_timestamp, c.last_message_at, '') DESC,
                            c.chat_id
                   LIMIT ? OFFSET ?""",
                (q.strip(), search, search, search, search, limit, offset),
            ).fetchall()
        return {
            "items": [dict(row) for row in rows],
            "total": total,
            "limit": limit,
            "offset": offset,
        }

    @app.get("/api/chats/{chat_id}/messages")
    async def list_messages(
        chat_id: str,
        limit: Annotated[int, Query(ge=1, le=200)] = 50,
        offset: Annotated[int, Query(ge=0)] = 0,
    ):
        with store.connect() as db:
            exists = db.execute(
                "SELECT 1 FROM chats WHERE chat_id=?", (chat_id,)
            ).fetchone()
            if exists is None:
                raise HTTPException(status_code=404, detail="گفتگو پیدا نشد.")
            total = db.execute(
                "SELECT COUNT(*) FROM messages WHERE chat_id=?", (chat_id,)
            ).fetchone()[0]
            rows = db.execute(
                """SELECT message_key, message_id, sender_name, sender_id, direction,
                          text, timestamp, attachment, identity_quality
                   FROM messages WHERE chat_id=?
                   ORDER BY timestamp ASC, rowid ASC LIMIT ? OFFSET ?""",
                (chat_id, limit, offset),
            ).fetchall()
        return {
            "chat_id": chat_id,
            "items": [dict(row) for row in rows],
            "total": total,
            "limit": limit,
            "offset": offset,
        }

    @app.post("/api/import")
    async def import_sync_batch(
        request: Request,
        file: Annotated[UploadFile, File(...)],
    ):
        filename = Path(file.filename or "sync-batch.json").name
        if not filename.lower().endswith(".json"):
            raise HTTPException(status_code=415, detail="فقط فایل با پسوند JSON پذیرفته می‌شود.")

        temp_path: Path | None = None
        size = 0
        try:
            with tempfile.NamedTemporaryFile(
                mode="wb", suffix=".json", prefix="myd-import-",
                dir=store.database_path.parent, delete=False,
            ) as temporary:
                temp_path = Path(temporary.name)
                while chunk := await file.read(64 * 1024):
                    size += len(chunk)
                    if size > app.state.max_import_bytes:
                        raise HTTPException(status_code=413, detail="حجم فایل بیش از ۵۰ MiB است.")
                    temporary.write(chunk)
            result = store.import_file(temp_path, max_bytes=app.state.max_import_bytes)
            return {
                "filename": filename,
                "size": size,
                "result": result.to_dict(),
                "counts": store.counts(),
            }
        except ImportErrorDetail as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        finally:
            await file.close()
            if temp_path is not None:
                temp_path.unlink(missing_ok=True)

    return app


def main() -> int:
    parser = argparse.ArgumentParser(description="اجرای داشبورد محلی MYD Divar Chat Manager")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--db", default=str(_default_db_path()))
    args = parser.parse_args()
    if args.host not in {"127.0.0.1", "localhost", "::1"}:
        parser.error("برای حفاظت از داده‌های خصوصی، سرور فقط روی loopback اجرا می‌شود.")
    if not 1 <= args.port <= 65535:
        parser.error("پورت باید بین 1 و 65535 باشد.")
    uvicorn.run(create_app(args.db), host=args.host, port=args.port, access_log=False)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
