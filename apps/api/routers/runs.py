import asyncio
import json
from datetime import datetime, timezone

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from fastapi.responses import FileResponse, StreamingResponse
from pydantic import BaseModel
from sqlalchemy.orm import Session

from core.config import get_settings
from core.events import event_bus
from db.models import ClaimCheck, Evidence, PendingAction, Run, RunStep, User, new_uuid
from db.session import SessionLocal, get_checkpointer, get_db
from graph.supervisor import build_sarathi_graph
from routers.deps import get_current_user

router = APIRouter(prefix="/runs", tags=["runs"])


class StartRunBody(BaseModel):
    prompt: str
    trigger: str = "user"


async def _execute_run_task(run_id: str, user_id: str, prompt: str, trigger: str) -> None:
    try:
        async with get_checkpointer() as checkpointer:
            graph = build_sarathi_graph(checkpointer=checkpointer)
            config = {"configurable": {"thread_id": run_id}}
            initial_state = {
                "run_id": run_id,
                "user_id": user_id,
                "trigger": trigger,
                "prompt": prompt,
                "intent": [],
                "plan": [],
                "results": {},
                "evidence": [],
                "pending_actions": [],
                "approvals": {},
                "errors": [],
                "status": "planning",
                "summary": None,
            }
            final_state = await graph.ainvoke(initial_state, config=config)

            # Persist any evidence added during run
            db = SessionLocal()
            try:
                for ev in final_state.get("evidence", []):
                    if not db.query(Evidence).filter(Evidence.id == ev["id"]).first():
                        db.add(
                            Evidence(
                                id=ev["id"],
                                run_id=run_id,
                                kind=ev.get("kind", "url"),
                                url=ev.get("url"),
                                storage_key=ev.get("storage_key"),
                                claim=ev.get("claim"),
                                confidence=ev.get("confidence"),
                            )
                        )
                run_row = db.query(Run).filter(Run.id == run_id).first()
                if run_row:
                    run_row.intents_json = json.dumps(final_state.get("intent", []))
                db.commit()
            finally:
                db.close()
    except Exception as exc:
        db = SessionLocal()
        try:
            run_row = db.query(Run).filter(Run.id == run_id).first()
            if run_row:
                run_row.status = "failed"
                run_row.summary = f"Run failed: {exc}"
                run_row.finished_at = datetime.now(timezone.utc)
                db.commit()
        finally:
            db.close()
        await event_bus.emit(run_id, "run.completed", status="failed", summary=str(exc))


@router.post("")
async def start_run(
    body: StartRunBody,
    background_tasks: BackgroundTasks,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    run_id = new_uuid()
    row = Run(
        id=run_id,
        user_id=user.id,
        trigger=body.trigger,
        prompt=body.prompt,
        status="planning",
        thread_id=run_id,
    )
    db.add(row)
    db.commit()
    background_tasks.add_task(_execute_run_task, run_id, user.id, body.prompt, body.trigger)
    return {"run_id": run_id, "status": "planning"}


@router.get("")
def list_runs(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = db.query(Run).filter(Run.user_id == user.id).order_by(Run.started_at.desc()).limit(30).all()
    return [
        {
            "id": r.id,
            "prompt": r.prompt,
            "intents": json.loads(r.intents_json) if r.intents_json else [],
            "status": r.status,
            "summary": r.summary,
            "started_at": r.started_at.isoformat() if r.started_at else None,
            "finished_at": r.finished_at.isoformat() if r.finished_at else None,
        }
        for r in rows
    ]


@router.get("/{run_id}")
def get_run(run_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    r = db.query(Run).filter(Run.id == run_id, Run.user_id == user.id).first()
    if not r:
        raise HTTPException(status_code=404, detail="Run not found")
    evs = db.query(Evidence).filter(Evidence.run_id == run_id).all()
    acts = db.query(PendingAction).filter(PendingAction.run_id == run_id).all()
    steps = db.query(RunStep).filter(RunStep.run_id == run_id).all()
    claims = db.query(ClaimCheck).filter(ClaimCheck.run_id == run_id).all()

    summary_text = r.summary
    summary_sections = []
    if r.summary and r.summary.startswith("{"):
        try:
            parsed_sum = json.loads(r.summary)
            summary_text = parsed_sum.get("text", r.summary)
            summary_sections = parsed_sum.get("sections", [])
        except Exception:
            pass

    return {
        "id": r.id,
        "prompt": r.prompt,
        "intents": json.loads(r.intents_json) if r.intents_json else [],
        "status": r.status,
        "summary": summary_text,
        "summary_sections": summary_sections,
        "started_at": r.started_at.isoformat() if r.started_at else None,
        "finished_at": r.finished_at.isoformat() if r.finished_at else None,
        "evidence": [
            {
                "id": e.id,
                "kind": e.kind,
                "url": f"/api/v1/runs/{run_id}/screenshots/{e.storage_key}" if e.storage_key else e.url,
                "source_url": e.url,
                "claim": e.claim,
                "confidence": e.confidence,
                "captured_at": e.captured_at.isoformat() if e.captured_at else None,
            }
            for e in evs
        ],
        "pending_actions": [
            {
                "id": a.id,
                "type": a.type,
                "status": a.status,
                "preview": json.loads(a.preview_json) if a.preview_json else {},
                "payload": json.loads(a.payload_json),
            }
            for a in acts
        ],
        "steps": [{"id": s.id, "node": s.node, "status": s.status, "model": s.model} for s in steps],
        "claims": [
            {
                "id": c.id,
                "claim": c.claim,
                "source_url": c.source_url,
                "primary_source_url": c.primary_source_url,
                "trust_score": c.trust_score,
                "label": c.label,
                "flags": json.loads(c.flags_json) if c.flags_json else [],
                "agreeing_sources": json.loads(c.agreeing_sources_json) if c.agreeing_sources_json else [],
                "conflict": bool(c.conflict),
                "evidence_id": c.evidence_id,
                "checked_at": c.checked_at.isoformat() if c.checked_at else None,
            }
            for c in claims
        ],
    }


@router.get("/{run_id}/claims")
def get_run_claims(run_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    r = db.query(Run).filter(Run.id == run_id, Run.user_id == user.id).first()
    if not r:
        raise HTTPException(status_code=404, detail="Run not found")
    claims = db.query(ClaimCheck).filter(ClaimCheck.run_id == run_id).all()
    return [
        {
            "id": c.id,
            "claim": c.claim,
            "source_url": c.source_url,
            "primary_source_url": c.primary_source_url,
            "trust_score": c.trust_score,
            "label": c.label,
            "flags": json.loads(c.flags_json) if c.flags_json else [],
            "agreeing_sources": json.loads(c.agreeing_sources_json) if c.agreeing_sources_json else [],
            "conflict": bool(c.conflict),
            "evidence_id": c.evidence_id,
            "checked_at": c.checked_at.isoformat() if c.checked_at else None,
        }
        for c in claims
    ]


@router.get("/{run_id}/stream")
async def stream_run(run_id: str, user: User = Depends(get_current_user)):
    async def event_gen():
        async for ev in event_bus.subscribe(run_id):
            yield f"data: {json.dumps(ev)}\n\n"
            await asyncio.sleep(0)

    return StreamingResponse(event_gen(), media_type="text/event-stream")


@router.post("/{run_id}/cancel")
async def cancel_run(run_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    r = db.query(Run).filter(Run.id == run_id, Run.user_id == user.id).first()
    if not r:
        raise HTTPException(status_code=404, detail="Run not found")
    r.status = "cancelled"
    r.finished_at = datetime.now(timezone.utc)
    db.commit()
    await event_bus.emit(run_id, "run.cancelled", status="cancelled")
    return {"ok": True, "status": "cancelled"}


@router.get("/{run_id}/screenshots/{filename}")
def get_screenshot(run_id: str, filename: str, user: User = Depends(get_current_user)):
    settings = get_settings()
    safe_name = filename.replace("..", "").replace("/", "").replace("\\", "")
    path = settings.screenshot_path / safe_name
    if not path.exists():
        raise HTTPException(status_code=404, detail="Screenshot not found")
    return FileResponse(path, media_type="image/png")
