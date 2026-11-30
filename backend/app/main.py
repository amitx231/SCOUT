import hashlib
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api import accounts, interviews, recruitment, reporting
from app.core.auth import SESSION_NAME
from app.core.config import settings
from app.core.logging import configure_logging
from app.repositories.db import connect

logger = logging.getLogger("scout.api")


@asynccontextmanager
async def lifespan(app):
    configure_logging()
    app.state.db = await connect()
    try:
        yield
    finally:
        await app.state.db.close()


app = FastAPI(title="Scout API", version="0.1.0", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware, allow_origins=[settings.app_origin], allow_credentials=True,
    allow_methods=["GET", "POST", "PATCH", "PUT", "DELETE"],
    allow_headers=["content-type", "x-scout-request", "x-scout-workspace"],
)
for module in (accounts, recruitment, interviews, reporting):
    app.include_router(module.router)


@app.exception_handler(RequestValidationError)
async def validation_error(request: Request, exc: RequestValidationError):
    return JSONResponse({"detail": [{"loc": x["loc"], "msg": x["msg"]} for x in exc.errors()]}, status_code=422)


@app.middleware("http")
async def request_controls(request: Request, call_next):
    path = request.url.path
    if path.startswith("/api/") and request.method != "OPTIONS":
        webhook = path == "/api/webhooks/bolna"
        if request.method not in {"GET", "HEAD"} and not webhook:
            origin = request.headers.get("origin")
            if request.headers.get("x-scout-request") != "1" or (origin and origin != settings.app_origin):
                return JSONResponse({"detail": "Invalid request origin"}, status_code=403)
        try:
            length = int(request.headers.get("content-length", "0"))
        except ValueError:
            return JSONResponse({"detail": "Invalid content length"}, status_code=400)
        limit = 9 * 1024 * 1024 if path.endswith("/resume") else 1024 * 1024 if webhook or path.endswith("/import") else 128000
        if length < 0 or length > limit:
            return JSONResponse({"detail": "Request is too large"}, status_code=413)
        if request.method not in {"GET", "HEAD"} and "content-length" not in request.headers:
            return JSONResponse({"detail": "Content-Length is required"}, status_code=411)
        client = request.client.host if request.client else "local"
        auth = path.startswith("/api/auth/") and request.method == "POST"
        secret = client if webhook or auth else request.cookies.get(SESSION_NAME, client)
        scope = hashlib.sha256(f'{"auth" if auth else "hooks" if webhook else "api"}:{secret}'.encode()).hexdigest()
        hits = await request.app.state.db.fetchval(
            """insert into scout_rate_limits(scope,minute) values($1,date_trunc('minute',now()))
               on conflict(scope,minute) do update set hits=scout_rate_limits.hits+1 returning hits""", scope,
        )
        if hits > (20 if auth else 300):
            return JSONResponse({"detail": "Rate limit exceeded"}, status_code=429, headers={"Retry-After": "60"})
    try:
        response = await call_next(request)
    except Exception as exc:
        logger.error("request failed", extra={"error_type": type(exc).__name__})
        response = JSONResponse({"detail": "Scout could not complete this request"}, status_code=503)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    if path.startswith("/api/"):
        response.headers.setdefault("Cache-Control", "no-store")
    return response


@app.get("/health")
async def health(request: Request):
    await request.app.state.db.fetchval("select 1")
    return {"status": "ok"}
