import hashlib
import hmac
import secrets
import time
from dataclasses import dataclass
from uuid import UUID

import httpx
from fastapi import Depends, HTTPException, Request, Response

from app.core.config import settings

DEMO_USER = UUID("10000000-0000-4000-8000-000000000002")
SESSION_NAME = "scout_session"


@dataclass
class Recruiter:
    user: UUID
    org: UUID
    role: str
    name: str
    organization: str
    demo: bool = False


def local_token():
    body = f"{int(time.time()) + 28800}.{secrets.token_hex(16)}"
    return f"{body}.{local_signature(body)}"


def local_signature(body):
    return hmac.new(settings.session_secret.encode(), body.encode(), hashlib.sha256).hexdigest()


def verify_local(token):
    try:
        body, signature = token.rsplit(".", 1)
        return int(body.split(".", 1)[0]) > time.time() and hmac.compare_digest(signature, local_signature(body))
    except ValueError:
        return False


def hosted_demo_token(user: UUID, expires: int):
    body = f"demo.{user}.{int(time.time()) + expires}"
    return f"{body}.{local_signature(body)}"


def hosted_demo_user(token):
    if not settings.hosted_demo or len(settings.session_secret) < 32 or not token.startswith("demo."):
        return None
    try:
        body, signature = token.rsplit(".", 1)
        prefix, identifier, expiry = body.split(".")
        if prefix == "demo" and int(expiry) > time.time() and hmac.compare_digest(signature, local_signature(body)):
            return UUID(identifier)
    except ValueError:
        return None
    return None


async def supabase_auth(method, path, body=None, token=None):
    if not settings.supabase_url or not settings.supabase_anon_key:
        raise HTTPException(503, "Supabase Auth is unavailable")
    headers = {"apikey": settings.supabase_anon_key}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    try:
        async with httpx.AsyncClient(timeout=8) as client:
            response = await client.request(method, settings.supabase_url.rstrip("/") + "/auth/v1/" + path,
                                            headers=headers, json=body)
        if response.is_error:
            raise HTTPException(401 if response.status_code < 500 else 503, "Authentication request failed")
        return response.json() if response.content else {}
    except (httpx.HTTPError, ValueError) as exc:
        raise HTTPException(503, "Supabase Auth is unavailable") from exc


def set_session(response: Response, token, expires, refresh=None):
    options = dict(httponly=True, secure=settings.secure_cookies, samesite="lax", path="/")
    response.set_cookie(SESSION_NAME, token, max_age=expires, **options)
    if refresh:
        response.set_cookie("scout_refresh", refresh, max_age=604800, **options)


async def identity(request: Request):
    session = request.cookies.get(SESSION_NAME, "")
    authorization = request.headers.get("authorization", "")
    bearer = authorization[7:] if authorization.lower().startswith("bearer ") else ""
    if settings.local_demo:
        if len(settings.session_secret) >= 32 and verify_local(session):
            return DEMO_USER
        raise HTTPException(401, "Sign in to continue")
    if not bearer and (demo_id := hosted_demo_user(session)):
        active_demo = await request.app.state.db.fetchval(
            "select exists(select 1 from scout_demo_workspaces where user_id=$1 and expires_at > now())", demo_id,
        )
        if active_demo:
            return demo_id
        raise HTTPException(401, "Your demo workspace has expired")
    token = bearer or session
    if not token or token.startswith("demo."):
        raise HTTPException(401, "Sign in to continue")
    user = await supabase_auth("GET", "user", token=token)
    try:
        return UUID(user["id"])
    except (KeyError, ValueError) as exc:
        raise HTTPException(401, "Session expired") from exc


async def recruiter(request: Request, user: UUID = Depends(identity)) -> Recruiter:
    org_header = request.headers.get("x-scout-workspace")
    try:
        org = UUID(org_header) if org_header else None
    except ValueError as exc:
        raise HTTPException(400, "Invalid workspace") from exc
    member = await request.app.state.db.fetchrow(
        """select m.org_id,m.role,p.name,o.name as organization, d.user_id is not null as demo from organization_members m
           join profiles p on p.id=m.user_id join organizations o on o.id=m.org_id
           left join scout_demo_workspaces d on d.org_id=m.org_id
           where m.user_id=$1 and ($2::uuid is null or m.org_id=$2) order by m.created_at limit 1""", user, org,
    )
    if not member:
        raise HTTPException(403, "Create or join a workspace first")
    return Recruiter(user, member["org_id"], member["role"], member["name"], member["organization"], member["demo"])
