import json
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from db.models import User, Watch, WatchEvent, new_uuid
from db.session import get_db
from routers.deps import get_current_user
from scheduler.probes import run_cheap_probe

router = APIRouter(prefix="/watches", tags=["watches"])


class CreateWatchBody(BaseModel):
    kind: str  # web_page | search | inbox_rule | github_lib
    target: str
    schedule_cron: str = "*/30 * * * *"
    condition: dict[str, Any] | None = None
    notify: dict[str, bool] | None = None
    require_approval: bool = True


class UpdateWatchBody(BaseModel):
    enabled: bool | None = None
    schedule_cron: str | None = None


@router.get("")
def list_watches(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = db.query(Watch).filter(Watch.user_id == user.id).all()
    return [
        {
            "id": w.id,
            "kind": w.kind,
            "target": w.target,
            "schedule_cron": w.schedule_cron,
            "enabled": bool(w.enabled),
            "require_approval": bool(w.require_approval),
            "last_checked_at": w.last_checked_at.isoformat() if w.last_checked_at else None,
            "last_changed_at": w.last_changed_at.isoformat() if w.last_changed_at else None,
        }
        for w in rows
    ]


@router.post("")
def create_watch(body: CreateWatchBody, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    w = Watch(
        id=new_uuid(),
        user_id=user.id,
        kind=body.kind,
        target=body.target,
        schedule_cron=body.schedule_cron,
        condition_json=json.dumps(body.condition or {}),
        notify_json=json.dumps(body.notify or {"web": True, "telegram": True}),
        require_approval=1 if body.require_approval else 0,
        enabled=1,
    )
    db.add(w)
    db.commit()
    return {"id": w.id, "kind": w.kind, "target": w.target}


@router.patch("/{watch_id}")
def update_watch(
    watch_id: str,
    body: UpdateWatchBody,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    w = db.query(Watch).filter(Watch.id == watch_id, Watch.user_id == user.id).first()
    if not w:
        raise HTTPException(status_code=404, detail="Watch not found")
    if body.enabled is not None:
        w.enabled = 1 if body.enabled else 0
    if body.schedule_cron is not None:
        w.schedule_cron = body.schedule_cron
    db.commit()
    return {"ok": True, "enabled": bool(w.enabled)}


@router.delete("/{watch_id}")
def delete_watch(watch_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    db.query(WatchEvent).filter(WatchEvent.watch_id == watch_id).delete()
    deleted = db.query(Watch).filter(Watch.id == watch_id, Watch.user_id == user.id).delete()
    db.commit()
    if not deleted:
        raise HTTPException(status_code=404, detail="Watch not found")
    return {"ok": True}


@router.post("/{watch_id}/check")
async def check_watch_now(watch_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    w = db.query(Watch).filter(Watch.id == watch_id, Watch.user_id == user.id).first()
    if not w:
        raise HTTPException(status_code=404, detail="Watch not found")
    changed = await run_cheap_probe(watch_id)
    return {"ok": True, "changed": changed}


@router.get("/{watch_id}/events")
def list_watch_events(watch_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    w = db.query(Watch).filter(Watch.id == watch_id, Watch.user_id == user.id).first()
    if not w:
        raise HTTPException(status_code=404, detail="Watch not found")
    events = (
        db.query(WatchEvent)
        .filter(WatchEvent.watch_id == watch_id)
        .order_by(WatchEvent.created_at.desc())
        .limit(25)
        .all()
    )
    return [
        {
            "id": e.id,
            "diff_summary": e.diff_summary,
            "created_at": e.created_at.isoformat() if e.created_at else None,
        }
        for e in events
    ]
