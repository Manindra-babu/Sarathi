import json
from datetime import datetime, timezone
from typing import Any

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from core.events import event_bus
from db.models import AuditLog, PendingAction, Run, User
from db.session import SessionLocal, get_checkpointer, get_db
from graph.supervisor import build_sarathi_graph
from routers.deps import get_current_user

router = APIRouter(prefix="/approvals", tags=["approvals"])


class ApproveBody(BaseModel):
    edited_payload: dict[str, Any] | None = None


async def _resume_graph_after_approval(run_id: str) -> None:
    try:
        async with get_checkpointer() as checkpointer:
            graph = build_sarathi_graph(checkpointer=checkpointer)
            config = {"configurable": {"thread_id": run_id}}
            await graph.ainvoke(None, config=config)
    except Exception as exc:
        db = SessionLocal()
        try:
            run_row = db.query(Run).filter(Run.id == run_id).first()
            if run_row:
                run_row.status = "failed"
                run_row.summary = f"Resume failed: {exc}"
                run_row.finished_at = datetime.now(timezone.utc)
                db.commit()
        finally:
            db.close()
        await event_bus.emit(run_id, "run.completed", status="failed", summary=f"Resume failed: {exc}")


async def process_approval_decision(
    *,
    action_id: str,
    decision: str,  # "approve" | "reject"
    user_id: str | None = None,
    nonce: str | None = None,
    edited_payload: dict[str, Any] | None = None,
    decided_via: str = "web",
) -> tuple[bool, str]:
    db = SessionLocal()
    run_id_to_resume: str | None = None
    try:
        query = db.query(PendingAction).filter(PendingAction.id == action_id)
        if user_id:
            query = query.filter(PendingAction.user_id == user_id)
        act = query.first()
        if not act:
            return False, "Action not found."
        if nonce and act.nonce != nonce:
            return False, "Invalid approval nonce."
        if act.status != "pending":
            return True, f"Already {act.status} (idempotent)."

        now = datetime.now(timezone.utc)
        act.decided_at = now
        act.decided_via = decided_via

        if decision == "approve":
            if edited_payload:
                act.payload_json = json.dumps(edited_payload)
            act.status = "approved"
            run_id_to_resume = act.run_id
            db.add(
                AuditLog(
                    user_id=act.user_id,
                    actor=decided_via,
                    action="approval.approved",
                    ref_id=act.id,
                    detail_json=json.dumps({"run_id": act.run_id}),
                )
            )
            db.commit()
        else:
            act.status = "rejected"
            run_row = db.query(Run).filter(Run.id == act.run_id).first()
            if run_row:
                run_row.status = "done"
                run_row.summary = "Action rejected by user."
                run_row.finished_at = now
            db.add(
                AuditLog(
                    user_id=act.user_id,
                    actor=decided_via,
                    action="approval.rejected",
                    ref_id=act.id,
                    detail_json=json.dumps({"run_id": act.run_id}),
                )
            )
            db.commit()
            await event_bus.emit(act.run_id, "run.completed", status="done", summary="Action rejected by user.")
            return True, "❌ Action cancelled."
    finally:
        db.close()

    if run_id_to_resume:
        await _resume_graph_after_approval(run_id_to_resume)
    return True, f"✅ Approved and executed at {datetime.now(timezone.utc).strftime('%H:%M UTC')}"


@router.get("")
def list_approvals(
    status: str = "pending",
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    q = db.query(PendingAction).filter(PendingAction.user_id == user.id)
    if status != "all":
        q = q.filter(PendingAction.status == status)
    rows = q.order_by(PendingAction.expires_at.desc()).all()
    return [
        {
            "id": a.id,
            "run_id": a.run_id,
            "type": a.type,
            "status": a.status,
            "preview": json.loads(a.preview_json) if a.preview_json else {},
            "payload": json.loads(a.payload_json),
            "expires_at": a.expires_at.isoformat() if a.expires_at else None,
        }
        for a in rows
    ]


@router.post("/{action_id}/approve")
async def approve_action(
    action_id: str,
    body: ApproveBody | None = None,
    background_tasks: BackgroundTasks = None,
    user: User = Depends(get_current_user),
):
    ok, msg = await process_approval_decision(
        action_id=action_id,
        decision="approve",
        user_id=user.id,
        edited_payload=body.edited_payload if body else None,
        decided_via="web",
    )
    if not ok:
        raise HTTPException(status_code=404, detail=msg)
    return {"ok": True, "message": msg}


@router.post("/{action_id}/reject")
async def reject_action(action_id: str, user: User = Depends(get_current_user)):
    ok, msg = await process_approval_decision(
        action_id=action_id,
        decision="reject",
        user_id=user.id,
        decided_via="web",
    )
    if not ok:
        raise HTTPException(status_code=404, detail=msg)
    return {"ok": True, "message": msg}
