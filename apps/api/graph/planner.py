from typing import Any

from core.events import event_bus
from core.llm_router import llm_router
from graph.state import SarathiState


async def planner_node(state: SarathiState) -> dict[str, Any]:
    run_id = state["run_id"]
    intents = state.get("intent", [])
    await event_bus.emit(run_id, "node.started", node="planner")

    plan = [{"step": i + 1, "agent": intent, "status": "pending"} for i, intent in enumerate(intents)]
    model_used = "direct"

    if len(intents) > 1 and state.get("prompt"):
        res = await llm_router.generate(
            f"Create a concise 1-line execution note for intents {intents} on: {state['prompt']}",
            task="deep",
        )
        model_used = res.model
        await event_bus.emit(run_id, "node.log", node="planner", message=res.text[:160])

    await event_bus.emit(run_id, "node.completed", node="planner", model=model_used)
    return {"plan": plan}
