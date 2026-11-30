import hmac
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request, Response

from app.api.recruitment import db_for, found
from app.core.auth import (
    SESSION_NAME,
    Recruiter,
    hosted_demo_token,
    identity,
    local_token,
    recruiter,
    set_session,
    supabase_auth,
)
from app.core.config import settings
from app.repositories.db import audit
from app.schemas.inputs import Credentials, Member, Workspace
from app.services.demo import EXPIRES_SECONDS, create_demo_workspace

router = APIRouter(prefix="/api")


@router.get("/auth/config")
async def auth_config():
    return {"local_demo": settings.local_demo, "registration": not settings.local_demo, "hosted_worker": settings.hosted_worker}


@router.post("/auth/demo", status_code=201)
async def demo(request: Request, response: Response):
    if not settings.hosted_demo or len(settings.session_secret) < 32:
        raise HTTPException(503, "Hosted demo is unavailable")
    async with db_for(request).acquire() as db, db.transaction():
        demo_user = await create_demo_workspace(db)
    set_session(response, hosted_demo_token(demo_user, EXPIRES_SECONDS), EXPIRES_SECONDS)
    return {"signed_in": True}


@router.post("/auth/login")
async def login(payload: Credentials, response: Response):
    if settings.local_demo:
        if len(settings.session_secret) < 32:
            raise HTTPException(503, "Configure a local session secret of at least 32 characters")
        if not (hmac.compare_digest(payload.email.lower().encode(), settings.demo_email.lower().encode())
                and hmac.compare_digest(payload.password.encode(), settings.demo_password.encode())):
            raise HTTPException(401, "Invalid email or password")
        set_session(response, local_token(), 28800)
    else:
        result = await supabase_auth("POST", "token?grant_type=password", payload.model_dump())
        set_session(response, result["access_token"], result["expires_in"], result.get("refresh_token"))
    return {"signed_in": True}


@router.post("/auth/register", status_code=201)
async def register(payload: Credentials, response: Response):
    if settings.local_demo:
        raise HTTPException(409, "Use the local demo account")
    result = await supabase_auth("POST", "signup", payload.model_dump())
    if access := result.get("access_token"):
        set_session(response, access, result["expires_in"], result.get("refresh_token"))
    return {"signed_in": bool(result.get("access_token"))}


@router.post("/auth/refresh")
async def refresh(request: Request, response: Response):
    refresh_token = request.cookies.get("scout_refresh")
    if settings.local_demo or not refresh_token:
        raise HTTPException(401, "Sign in to continue")
    result = await supabase_auth("POST", "token?grant_type=refresh_token", {"refresh_token": refresh_token})
    set_session(response, result["access_token"], result["expires_in"], result.get("refresh_token"))
    return {"signed_in": True}


@router.post("/auth/logout")
async def logout(request: Request, response: Response):
    token = request.cookies.get(SESSION_NAME)
    if token and not settings.local_demo and not token.startswith("demo."):
        try:
            await supabase_auth("POST", "logout?scope=local", token=token)
        except HTTPException:
            pass
    response.delete_cookie(SESSION_NAME)
    response.delete_cookie("scout_refresh")
    return {"signed_in": False}


@router.get("/me")
async def me(request: Request, user: UUID = Depends(identity)):
    rows = await db_for(request).fetch(
        """select o.id,o.name,m.role,p.name as display_name from organization_members m
           join organizations o on o.id=m.org_id join profiles p on p.id=m.user_id
           where m.user_id=$1 order by o.created_at""", user,
    )
    return {"id": user, "name": rows[0]["display_name"] if rows else "",
            "workspaces": [dict(row) for row in rows], "local_demo": settings.local_demo}


@router.post("/workspaces", status_code=201)
async def create_workspace(payload: Workspace, request: Request, user: UUID = Depends(identity)):
    async with db_for(request).acquire() as db, db.transaction():
        if await db.fetchval("select exists(select 1 from scout_demo_workspaces where user_id=$1)", user):
            raise HTTPException(403, "Sign in with a Scout account to create another workspace")
        await db.execute("insert into profiles(id,name) values($1,$2) on conflict(id) do nothing", user, payload.display_name)
        org = await db.fetchval("insert into organizations(name) values($1) returning id", payload.name)
        await db.execute("insert into organization_members(org_id,user_id,role) values($1,$2,'admin')", org, user)
        await audit(db, org, user, "Workspace created", org)
    return {"id": org, "name": payload.name}


@router.post("/workspaces/members", status_code=201)
async def add_member(payload: Member, request: Request, user: Recruiter = Depends(recruiter)):
    if user.role != "admin":
        raise HTTPException(403, "Only workspace administrators can manage roles")
    if payload.user_id == user.user:
        raise HTTPException(409, "You cannot change your own role")
    async with db_for(request).acquire() as db, db.transaction():
        found(await db.fetchrow("""select id from profiles where id=$1 and not exists(
            select 1 from scout_demo_workspaces where user_id=$1)""", payload.user_id), "Registered profile")
        await db.execute(
            """insert into organization_members(org_id,user_id,role) values($1,$2,$3)
               on conflict(org_id,user_id) do update set role=excluded.role""", user.org, payload.user_id, payload.role,
        )
        await audit(db, user.org, user.user, "Workspace member role assigned", payload.user_id)
    return {"role": payload.role}
