from typing import Literal

from fastapi import APIRouter, Depends, Header, HTTPException, Request
from pydantic import BaseModel
from sqlalchemy.orm import Session

from analytics.duckdb_queries import get_dashboard_stats
from core.config import get_settings
from core.security import decrypt_secret
from db.models import Credential, EmailItem, Profile, User, new_uuid
from db.session import get_db
from integrations.github import fetch_github_profile, match_job_to_profile
from integrations.nominatim import geocode_place
from integrations.osrm import compute_route
from integrations.tavily import search_web_tavily
from integrations.telegram import consume_link_code
from routers.approvals import process_approval_decision
from routers.deps import get_current_user

router = APIRouter(tags=["workflows"])


class RouteSearchBody(BaseModel):
    query: str
    lat: float | None = None
    lng: float | None = None
    mode: Literal["driving", "walking", "cycling"] = "driving"


class GitHubMatchBody(BaseModel):
    job_text: str
    username: str | None = None


@router.get("/gmail/items")
def list_gmail_items(
    label: str = "critical",
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    rows = (
        db.query(EmailItem)
        .filter(EmailItem.user_id == user.id, EmailItem.label == label)
        .order_by(EmailItem.received_at.desc())
        .limit(30)
        .all()
    )
    return [
        {
            "id": r.id,
            "sender": r.sender,
            "subject": r.subject,
            "label": r.label,
            "category": r.category,
            "handled": bool(r.handled),
        }
        for r in rows
    ]


@router.post("/route/search")
async def search_route(
    body: RouteSearchBody,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    lat, lng = body.lat, body.lng
    if lat is None or lng is None:
        prof = db.query(Profile).filter(Profile.user_id == user.id).first()
        if prof and prof.location_lat and prof.location_lng:
            lat, lng = prof.location_lat, prof.location_lng
        elif prof and prof.location_label:
            geo = await geocode_place(prof.location_label, limit=1)
            if geo:
                lat, lng = geo[0]["lat"], geo[0]["lng"]
                prof.location_lat, prof.location_lng = lat, lng
                db.commit()
    if lat is None or lng is None:
        lat, lng = 12.9716, 77.5946

    places = await geocode_place(body.query, limit=5, lat=lat, lng=lng)
    results = []
    for p in places:
        try:
            route = await compute_route(lat, lng, p["lat"], p["lng"], mode=body.mode)
        except Exception:
            route = {"distance_km": 0.0, "duration_min": 0.0, "geometry": None}
        results.append({**p, **route})
    results.sort(key=lambda x: x.get("duration_min", 9999))

    web_results = []
    if not results:
        prof = db.query(Profile).filter(Profile.user_id == user.id).first()
        city = prof.location_label if prof and prof.location_label else "Giddalur, India"
        try:
            web_results = await search_web_tavily(f"{body.query} near {city}", max_results=4)
        except Exception:
            web_results = []

    return {
        "origin": {"lat": lat, "lng": lng},
        "mode": body.mode,
        "results": results,
        "web_results": web_results,
    }


@router.post("/github/match")
async def github_match(
    body: GitHubMatchBody,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    cred = (
        db.query(Credential)
        .filter(Credential.user_id == user.id, Credential.provider == "github")
        .first()
    )
    token = (decrypt_secret(cred.access_token_enc) if cred else None) or get_settings().GITHUB_TOKEN or None
    username = body.username or (cred.external_id if cred else None)
    if not username and not token:
        raise HTTPException(status_code=400, detail="Connect GitHub or provide a GitHub username.")
    profile = await fetch_github_profile(token=token, username=username)
    return match_job_to_profile(body.job_text, profile)


@router.get("/stats")
def dashboard_stats(user: User = Depends(get_current_user)):
    return get_dashboard_stats(user.id)


@router.post("/telegram/webhook")
async def telegram_webhook(
    request: Request,
    x_telegram_bot_api_secret_token: str | None = Header(default=None),
    db: Session = Depends(get_db),
):
    settings = get_settings()
    if settings.TELEGRAM_WEBHOOK_SECRET and x_telegram_bot_api_secret_token != settings.TELEGRAM_WEBHOOK_SECRET:
        raise HTTPException(status_code=403, detail="Invalid webhook secret")

    update = await request.json()
    message = update.get("message")
    if message and message.get("text", "").startswith("/start "):
        code = message["text"].split(" ", 1)[1].strip()
        chat_id = str(message["chat"]["id"])
        user_id = consume_link_code(code)
        if user_id:
            cred = (
                db.query(Credential)
                .filter(Credential.user_id == user_id, Credential.provider == "telegram")
                .first()
            )
            if not cred:
                cred = Credential(id=new_uuid(), user_id=user_id, provider="telegram")
                db.add(cred)
            cred.external_id = chat_id
            cred.status = "connected"
            db.commit()
        return {"ok": True}

    cb = update.get("callback_query")
    if cb and cb.get("data", "").startswith("act:"):
        parts = cb["data"].split(":")
        if len(parts) == 4:
            _, action_id, decision, nonce = parts
            await process_approval_decision(
                action_id=action_id,
                decision=decision,
                nonce=nonce,
                decided_via="telegram",
            )
    return {"ok": True}
