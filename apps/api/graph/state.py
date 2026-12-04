from operator import add
from typing import Annotated, Any, Literal, TypedDict


def merge_dicts(left: dict[str, Any] | None, right: dict[str, Any] | None) -> dict[str, Any]:
    merged = dict(left or {})
    if right:
        merged.update(right)
    return merged


class SarathiState(TypedDict):
    run_id: str
    user_id: str
    trigger: Literal["user", "schedule", "webhook"]
    prompt: str | None
    intent: list[str]
    web_sub_intent: Literal["list_live_events", "explain_how", "verify_single_claim"] | None
    plan: list[dict[str, Any]]
    results: Annotated[dict[str, Any], merge_dicts]
    evidence: Annotated[list[dict[str, Any]], add]
    pending_actions: list[dict[str, Any]]
    approvals: dict[str, str]
    errors: Annotated[list[str], add]
    workflow_statuses: Annotated[dict[str, str], merge_dicts]
    status: Literal["planning", "running", "waiting_approval", "done", "partial", "failed", "cancelled"]
    summary: str | None
