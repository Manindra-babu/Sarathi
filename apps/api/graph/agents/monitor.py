from typing import Any

from core.events import event_bus
from db.models import Watch
from db.session import SessionLocal
from graph.state import SarathiState


async def monitor_agent_node(state: SarathiState) -> dict[str, Any]:
    run_id = state["run_id"]
    user_id = state["user_id"]
    await event_bus.emit(run_id, "node.started", node="monitor")

    db = SessionLocal()
    try:
        watches = db.query(Watch).filter(Watch.user_id == user_id, Watch.enabled == 1).all()
        items = [{"id": w.id, "kind": w.kind, "target": w.target, "cron": w.schedule_cron} for w in watches]
    finally:
        db.close()

    await event_bus.emit(run_id, "node.completed", node="monitor", model="apscheduler")
    return {"results": {"monitor": {"active_watches": len(items), "watches": items}}}
