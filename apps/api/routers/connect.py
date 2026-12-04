from datetime import datetime, timedelta, timezone
from urllib.parse import urlencode

import httpx
from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import RedirectResponse
from pydantic import BaseModel
from sqlalchemy.orm import Session

from core.config import get_settings
from core.security import create_access_token, decode_access_token, encrypt_secret
from db.models import Credential, User, new_uuid
from db.session import get_db
from integrations.telegram import generate_link_code
from routers.deps import get_current_user

router = APIRouter(prefix="/connect", tags=["connect"])


class GitHubPATBody(BaseModel):
    username: str
    token: str | None = None


@router.get("")
def list_connections(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    creds = db.query(Credential).filter(Credential.user_id == user.id).all()
    by_provider = {c.provider: c for c in creds}
    return {
        "google": {
            "status": by_provider["google"].status if "google" in by_provider else "not_connected",
            "scopes": by_provider["google"].scopes if "google" in by_provider else "gmail.readonly, gmail.modify, calendar.events",
        },
        "github": {
            "status": by_provider["github"].status if "github" in by_provider else "not_connected",
            "username": by_provider["github"].external_id if "github" in by_provider else None,
        },
        "telegram": {
            "status": by_provider["telegram"].status if "telegram" in by_provider else "not_connected",
            "chat_id": by_provider["telegram"].external_id if "telegram" in by_provider else None,
        },
    }


@router.post("/telegram/code")
def create_telegram_link_code(user: User = Depends(get_current_user)):
    settings = get_settings()
    code = generate_link_code(user.id)
    return {
        "code": code,
        "command": f"/start {code}",
        "bot_username": settings.TELEGRAM_BOT_USERNAME,
    }


@router.post("/github")
def connect_github(body: GitHubPATBody, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    cred = (
        db.query(Credential)
        .filter(Credential.user_id == user.id, Credential.provider == "github")
        .first()
    )
    if not cred:
        cred = Credential(id=new_uuid(), user_id=user.id, provider="github")
        db.add(cred)
    cred.external_id = body.username.strip()
    if body.token:
        cred.access_token_enc = encrypt_secret(body.token.strip())
    cred.scopes = "read:user, repo"
    cred.status = "connected"
    db.commit()
    return {"ok": True, "status": "connected", "username": cred.external_id}


@router.get("/google/start")
def google_oauth_start(user: User = Depends(get_current_user)):
    settings = get_settings()
    if not settings.GOOGLE_CLIENT_ID or not settings.GOOGLE_CLIENT_SECRET:
        raise HTTPException(
            status_code=400,
            detail="GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET are not configured in .env",
        )
    state = create_access_token(user.id, extra={"purpose": "google_oauth"}, expires_hours=1)
    redirect_uri = f"{settings.FRONTEND_ORIGIN}/api/v1/connect/google/callback"
    params = {
        "client_id": settings.GOOGLE_CLIENT_ID,
        "redirect_uri": redirect_uri,
        "response_type": "code",
        "scope": "https://www.googleapis.com/auth/gmail.readonly https://www.googleapis.com/auth/gmail.modify https://www.googleapis.com/auth/calendar.events",
        "access_type": "offline",
        "prompt": "consent",
        "state": state,
    }
    return RedirectResponse(f"https://accounts.google.com/o/oauth2/v2/auth?{urlencode(params)}")


@router.get("/google/callback")
async def google_oauth_callback(
    code: str = Query(...),
    state: str = Query(...),
    db: Session = Depends(get_db),
):
    settings = get_settings()
    payload = decode_access_token(state)
    if not payload or payload.get("purpose") != "google_oauth" or not payload.get("sub"):
        raise HTTPException(status_code=400, detail="Invalid OAuth state")
    user_id = payload["sub"]
    redirect_uri = f"{settings.FRONTEND_ORIGIN}/api/v1/connect/google/callback"

    async with httpx.AsyncClient(timeout=20.0) as client:
        resp = await client.post(
            "https://oauth2.googleapis.com/token",
            data={
                "code": code,
                "client_id": settings.GOOGLE_CLIENT_ID,
                "client_secret": settings.GOOGLE_CLIENT_SECRET,
                "redirect_uri": redirect_uri,
                "grant_type": "authorization_code",
            },
        )
        if resp.status_code != 200:
            raise HTTPException(status_code=400, detail=f"Google token exchange failed: {resp.text[:200]}")
        tokens = resp.json()

    cred = (
        db.query(Credential)
        .filter(Credential.user_id == user_id, Credential.provider == "google")
        .first()
    )
    if not cred:
        cred = Credential(id=new_uuid(), user_id=user_id, provider="google")
        db.add(cred)

    cred.access_token_enc = encrypt_secret(tokens.get("access_token"))
    if tokens.get("refresh_token"):
        cred.refresh_token_enc = encrypt_secret(tokens["refresh_token"])
    cred.scopes = tokens.get("scope", "gmail.readonly gmail.modify calendar.events")
    if tokens.get("expires_in"):
        cred.expires_at = datetime.now(timezone.utc) + timedelta(seconds=int(tokens["expires_in"]))
    cred.status = "connected"
    db.commit()

    return RedirectResponse(f"{settings.FRONTEND_ORIGIN}/connect?google=connected")


@router.post("/{provider}/test")
def test_connection(provider: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    cred = (
        db.query(Credential)
        .filter(Credential.user_id == user.id, Credential.provider == provider)
        .first()
    )
    if not cred or cred.status != "connected":
        raise HTTPException(status_code=400, detail=f"{provider} is not connected")
    return {"ok": True, "provider": provider, "status": cred.status}


@router.delete("/{provider}")
def disconnect_provider(provider: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    deleted = (
        db.query(Credential)
        .filter(Credential.user_id == user.id, Credential.provider == provider)
        .delete()
    )
    db.commit()
    return {"ok": True, "deleted": deleted}
