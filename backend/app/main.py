import json
import logging
import time
from datetime import UTC, datetime

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app.api import admin, auth, catalog, community, learning
from app.config import settings
from app.db import engine

cfg = settings()
log = logging.getLogger("studyloom")


class JsonLogs(logging.Formatter):
    def format(self, record):
        fields = {
            key: getattr(record, key)
            for key in (
                "method",
                "path",
                "status",
                "elapsed_ms",
                "document_id",
                "error_type",
                "will_retry",
            )
            if hasattr(record, key)
        }
        return json.dumps(
            {
                "time": datetime.now(UTC).isoformat(),
                "level": record.levelname,
                "logger": record.name,
                "event": record.getMessage(),
                **fields,
            }
        )


handler = logging.StreamHandler()
handler.setFormatter(JsonLogs())
logging.basicConfig(level=logging.INFO, handlers=[handler])

app = FastAPI(
    title="Studyloom API",
    version="1.0.0",
    docs_url="/api/docs" if cfg.app_env != "production" else None,
    redoc_url=None,
    openapi_url="/api/openapi.json" if cfg.app_env != "production" else None,
)
for router in (auth.router, admin.router, catalog.router, community.router, learning.router):
    app.include_router(router, prefix="/api")


@app.middleware("http")
async def request_headers(request: Request, call_next):
    start = time.monotonic()
    length = request.headers.get("content-length")
    multipart = request.headers.get("content-type", "").startswith("multipart/form-data")
    maximum = (cfg.max_upload_mb + 1) * 1024 * 1024 if multipart else 128 * 1024
    if length and (not length.isdecimal() or int(length) > maximum):
        response = JSONResponse({"detail": "The request is too large."}, status_code=413)
    else:
        response = await call_next(request)
    response.headers["Cache-Control"] = "no-store"
    response.headers["X-Content-Type-Options"] = "nosniff"
    log.info(
        "request",
        extra={
            "method": request.method,
            "path": request.url.path,
            "status": response.status_code,
            "elapsed_ms": round(1000 * (time.monotonic() - start)),
        },
    )
    return response


@app.exception_handler(RequestValidationError)
async def validation_error(_request: Request, exc: RequestValidationError):
    errors = [
        {"field": ".".join(map(str, err["loc"][1:])), "message": err["msg"]} for err in exc.errors()
    ]
    return JSONResponse(
        {"detail": "Check the highlighted input and try again.", "errors": errors}, status_code=422
    )


@app.exception_handler(SQLAlchemyError)
async def database_error(_request: Request, exc: SQLAlchemyError):
    log.error("database_error", extra={"error_type": type(exc).__name__})
    return JSONResponse({"detail": "The database is temporarily unavailable."}, status_code=503)


@app.get("/api/health")
def health():
    with engine().connect() as connection:
        connection.execute(text("SELECT 1"))
    return {"status": "ok"}
