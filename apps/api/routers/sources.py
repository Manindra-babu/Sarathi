from datetime import datetime, timezone
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from db.models import Blocklist, SourceReputation, User
from db.session import get_db
from routers.deps import get_current_user

router = APIRouter(prefix="/sources", tags=["sources"])


class SourceVoteBody(BaseModel):
    vote: Literal["trust", "fake", "block"]


def _normalize_domain(domain: str) -> str:
    d = domain.strip().lower()
    if d.startswith("www."):
        d = d[4:]
    return d


@router.post("/{domain}/vote")
def vote_source(
    domain: str,
    body: SourceVoteBody,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    norm = _normalize_domain(domain)
    if not norm or "." not in norm:
        raise HTTPException(status_code=400, detail="Invalid domain")

    rep = (
        db.query(SourceReputation)
        .filter(SourceReputation.user_id == user.id, SourceReputation.domain == norm)
        .first()
    )
    if not rep:
        rep = SourceReputation(
            user_id=user.id,
            domain=norm,
            base_score=50,
            user_vote=0,
            verified_count=0,
            flagged_count=0,
        )
        db.add(rep)

    now = datetime.now(timezone.utc)
    rep.last_checked_at = now

    if body.vote == "trust":
        rep.user_vote = 1
        rep.verified_count = (rep.verified_count or 0) + 1
        db.query(Blocklist).filter(
            Blocklist.user_id == user.id,
            Blocklist.pattern == norm,
            Blocklist.kind == "domain",
        ).delete()
    else:
        rep.user_vote = -1
        rep.flagged_count = (rep.flagged_count or 0) + 1
        existing_block = (
            db.query(Blocklist)
            .filter(
                Blocklist.user_id == user.id,
                Blocklist.pattern == norm,
                Blocklist.kind == "domain",
            )
            .first()
        )
        if not existing_block:
            db.add(Blocklist(user_id=user.id, pattern=norm, kind="domain"))

    db.commit()
    return {
        "ok": True,
        "domain": norm,
        "vote": body.vote,
        "user_vote": rep.user_vote,
        "blocked": body.vote in ("fake", "block"),
    }


@router.get("/blocklist")
def get_blocklist(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    rows = db.query(Blocklist).filter(Blocklist.user_id == user.id).all()
    rep_rows = (
        db.query(SourceReputation)
        .filter(SourceReputation.user_id == user.id, SourceReputation.user_vote == -1)
        .all()
    )
    items = [{"pattern": r.pattern, "kind": r.kind} for r in rows]
    seen = {(r.pattern, r.kind) for r in rows}
    for rep in rep_rows:
        if (rep.domain, "domain") not in seen:
            items.append({"pattern": rep.domain, "kind": "domain"})
    return {"items": items}
