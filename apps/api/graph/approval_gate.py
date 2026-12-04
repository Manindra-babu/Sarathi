from typing import Any

from core.events import event_bus
from graph.state import SarathiState


async def approval_gate_node(state: SarathiState) -> dict[str, Any]:
    """
    Marker node before interrupt_before=["executor"].
    LangGraph checkpoints right after this node before entering executor.
    """
    run_id = state["run_id"]
    await event_bus.emit(run_id, "node.started", node="approval_gate")
    await event_bus.emit(run_id, "node.log", node="approval_gate", message="Waiting for human approval")
    await event_bus.emit(run_id, "node.completed", node="approval_gate", model="hitl")
    return {"status": "waiting_approval"}
