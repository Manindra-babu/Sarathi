import json
from typing import Any

from core.events import event_bus
from core.llm_router import llm_router
from core.memory import channel_for_trigger, format_memory_context, memory_store
from graph.state import SarathiState

VALID_INTENTS = {"gmail_triage", "web_verify", "route_plan", "github_intel", "monitor"}
VALID_SUB_INTENTS = {"list_live_events", "explain_how", "verify_single_claim"}


def _infer_web_sub_intent(prompt: str) -> str:
    low = (prompt or "").lower()
    if any(k in low for k in ("hackathon", "hackathons", "openings", "events", "bounties", "competitions", "devfolio", "devpost", "unstop")):
        if any(k in low for k in ("how to", "guide", "setup", "documentation", "docs", "organize")):
            return "explain_how"
        return "list_live_events"
    if any(k in low for k in ("how to", "guide", "explain", "documentation", "tutorial")):
        return "explain_how"
    return "verify_single_claim"


async def router_node(state: SarathiState) -> dict[str, Any]:
    run_id = state["run_id"]
    prompt = state.get("prompt") or ""
    await event_bus.emit(run_id, "node.started", node="router")

    channel = channel_for_trigger(state.get("trigger"))
    recent_turns = await memory_store.get_recent_turns(state.get("user_id", ""), channel=channel, limit=4)
    prefs = await memory_store.get_preferences(state.get("user_id", ""))
    memory_ctx = format_memory_context(recent_turns, prefs)

    system = (
        "Classify the user's request into one or more intents from: "
        "gmail_triage, web_verify, route_plan, github_intel, monitor. "
        "If web_verify applies, also set web_sub_intent to one of: "
        "list_live_events (find current/open hackathons or live events), "
        "explain_how (documentation/how-to), verify_single_claim (verify a specific fact). "
        'Return strict JSON: {"intents": ["..."], "web_sub_intent": "..."}.'
    )
    classify_input = f"{memory_ctx}\n\nCurrent request: {prompt}" if memory_ctx else prompt
    res = await llm_router.generate(classify_input, system=system, task="fast", json_mode=True)

    intents: list[str] = []
    web_sub_intent: str | None = None
    try:
        parsed = json.loads(res.text)
        raw = parsed.get("intents", [])
        intents = [i for i in raw if i in VALID_INTENTS]
        sub = parsed.get("web_sub_intent")
        if sub in VALID_SUB_INTENTS:
            web_sub_intent = sub
    except Exception:
        intents = []

    if not intents:
        low = prompt.lower()
        if any(k in low for k in ("gmail", "email", "inbox", "interview", "triage")):
            intents.append("gmail_triage")
        if any(k in low for k in ("route", "near", "eta", "distance", "pharmacy", "office", "bank", "hospital")):
            intents.append("route_plan")
        if any(k in low for k in ("github", "repo", "skill", "job", "match", "release")):
            intents.append("github_intel")
        if any(k in low for k in ("watch", "monitor")):
            intents.append("monitor")
        if not intents and any(k in low for k in ("km", "kms", "radius", "kilometer")) and (
            prefs.get("last_place_query")
            or any((t.get("metadata") or {}).get("intents") == ["route_plan"] for t in recent_turns)
        ):
            intents.append("route_plan")
        if any(k in low for k in ("verify", "hackathon", "devfolio", "open", "website", "check")) or not intents:
            if "web_verify" not in intents:
                intents.append("web_verify")

    # Rule override: explicit calendar-only requests shouldn't trigger web_verify
    low_p = prompt.lower()
    if any(k in low_p for k in ("add to calendar", "remind me", "mark on calendar")) and not any(
        k in low_p for k in ("verify", "hackathon", "devfolio", "search", "website")
    ):
        intents = [i for i in intents if i != "web_verify"] or ["gmail_triage"]

    if "web_verify" in intents and not web_sub_intent:
        web_sub_intent = _infer_web_sub_intent(prompt)

    # Rule override: "verify Devfolio hackathons" / "find open hackathons" must map to list_live_events
    if "web_verify" in intents and _infer_web_sub_intent(prompt) == "list_live_events":
        web_sub_intent = "list_live_events"

    await event_bus.emit(
        run_id,
        "node.log",
        node="router",
        message=f"Intents: {', '.join(intents)}" + (f" (sub: {web_sub_intent})" if web_sub_intent else ""),
    )
    await event_bus.emit(run_id, "node.completed", node="router", model=res.model)
    return {"intent": intents, "web_sub_intent": web_sub_intent, "status": "running"}
