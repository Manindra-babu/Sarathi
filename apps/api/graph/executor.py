import json
from typing import Any

from core.events import event_bus
from db.models import AuditLog, Blocklist, PendingAction
from db.session import SessionLocal
from graph.state import SarathiState
from integrations.gcal import create_calendar_event
from integrations.gmail import apply_gmail_label, archive_and_block_gmail_messages, get_valid_google_token


async def executor_node(state: SarathiState) -> dict[str, Any]:
    """
    Backend-enforced HITL: only executes actions whose PendingAction.status == 'approved'.
    """
    run_id = state["run_id"]
    user_id = state["user_id"]
    await event_bus.emit(run_id, "node.started", node="executor")

    google_token = await get_valid_google_token(user_id)
    db = SessionLocal()
    executed_results: list[dict[str, Any]] = []
    try:
        actions = (
            db.query(PendingAction)
            .filter(PendingAction.run_id == run_id, PendingAction.status == "approved")
            .all()
        )

        for act in actions:
            payload = json.loads(act.payload_json)
            if act.type == "calendar.create":
                evt = await create_calendar_event(google_token or "", payload)
                if google_token and payload.get("message_id"):
                    await apply_gmail_label(google_token, payload["message_id"], "Sarathi/Handled")
                act.status = "executed"
                executed_results.append({"action_id": act.id, "type": act.type, "result": evt})
            elif act.type == "gmail.block":
                pat = (payload.get("pattern") or "").strip().lower()
                if pat and not db.query(Blocklist).filter(Blocklist.user_id == user_id, Blocklist.pattern == pat).first():
                    db.add(Blocklist(user_id=user_id, pattern=pat, kind="sender"))
                moved = 0
                if google_token and payload.get("message_ids"):
                    moved = await archive_and_block_gmail_messages(google_token, payload["message_ids"])
                act.status = "executed"
                executed_results.append({"action_id": act.id, "type": act.type, "result": {"blocked": pat, "archived": moved}})
            else:
                act.status = "executed"
                executed_results.append({"action_id": act.id, "type": act.type, "result": {"status": "executed"}})

            db.add(
                AuditLog(
                    user_id=user_id,
                    actor="executor",
                    action=f"execute:{act.type}",
                    ref_id=act.id,
                    detail_json=json.dumps({"run_id": run_id}),
                )
            )
        db.commit()
    finally:
        db.close()

    await event_bus.emit(
        run_id,
        "node.log",
        node="executor",
        message=f"Executed {len(executed_results)} approved action(s)",
    )
    await event_bus.emit(run_id, "node.completed", node="executor", model="executor")
    return {"results": {"executed": executed_results}, "status": "running"}
