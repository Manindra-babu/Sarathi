import json
from collections import Counter
from typing import Any

from core.events import event_bus
from core.llm_router import llm_router
from graph.state import SarathiState
from integrations.gmail import (
    fetch_recent_gmail_messages,
    get_valid_google_token,
    heuristic_classify_email,
)

CHECKED_CATEGORIES = ["interviews", "offers", "hackathons", "deadlines"]


async def _extract_block_target(prompt: str) -> str | None:
    low = (prompt or "").lower()
    if not any(k in low for k in ("block", "unsubscribe", "mute", "stop emails from")):
        return None
    res = await llm_router.generate(
        f'Extract ONLY the sender name or domain to block from: "{prompt}". '
        'Return strict JSON: {"sender": "..."}.',
        task="fast",
        json_mode=True,
    )
    try:
        s = (json.loads(res.text).get("sender") or "").strip()
        if s:
            return s
    except Exception:
        pass
    return None


async def gmail_agent_node(state: SarathiState) -> dict[str, Any]:
    run_id = state["run_id"]
    user_id = state["user_id"]
    prompt = state.get("prompt") or ""
    await event_bus.emit(run_id, "node.started", node="gmail")

    token = await get_valid_google_token(user_id)
    block_target = await _extract_block_target(prompt)

    critical_items: list[dict[str, Any]] = []
    counts = {"spam": 0, "bulk": 0, "normal": 0, "critical": 0}
    bulk_senders: Counter[str] = Counter()
    dates: list[str] = []
    triaged_count = 0
    block_request: dict[str, Any] | None = None

    if token:
        try:
            if block_target:
                matched = await fetch_recent_gmail_messages(token, max_results=15, q=f'"{block_target}"')
                triaged_count = len(matched)
                for m in matched:
                    if m.get("date"):
                        dates.append(m["date"])
                block_request = {
                    "pattern": block_target,
                    "matched_count": len(matched),
                    "message_ids": [m["id"] for m in matched],
                    "sample_subjects": [m["subject"] for m in matched[:3]],
                }
                await event_bus.emit(
                    run_id,
                    "node.log",
                    node="gmail",
                    message=f"Found {len(matched)} email(s) matching '{block_target}'",
                )
            else:
                messages = await fetch_recent_gmail_messages(token, max_results=15)
                triaged_count = len(messages)
                for msg in messages:
                    if msg.get("date"):
                        dates.append(msg["date"])
                    label = heuristic_classify_email(msg["subject"], msg["snippet"], msg["sender"])
                    counts[label] = counts.get(label, 0) + 1
                    if label == "bulk" and msg.get("sender"):
                        bulk_senders[msg["sender"].split("<")[0].strip() or msg["sender"]] += 1
                    if label == "critical":
                        extract = await llm_router.generate(
                            f"Extract JSON {{type, company, title, start_iso, action}} from email:\nSubject: {msg['subject']}\nFrom: {msg['sender']}\nSnippet: {msg['snippet']}",
                            task="deep",
                            json_mode=True,
                        )
                        try:
                            data = json.loads(extract.text)
                        except Exception:
                            data = {"title": msg["subject"], "type": "deadline"}
                        critical_items.append({**msg, "extracted": data})
        except Exception as exc:
            await event_bus.emit(run_id, "node.log", node="gmail", message=f"Gmail API error: {exc}")
    else:
        await event_bus.emit(
            run_id,
            "node.log",
            node="gmail",
            message="Google not connected; connect Gmail in Connect -> Gmail for live inbox triage.",
        )

    date_range = f"{dates[-1][:16]} to {dates[0][:16]}" if len(dates) >= 2 else (dates[0][:16] if dates else "recent inbox")
    top_bulk = [s for s, _ in bulk_senders.most_common(3)]

    await event_bus.emit(
        run_id,
        "node.completed",
        node="gmail",
        model="groq+gemini" if (critical_items or block_target) else "heuristic",
    )
    return {
        "results": {
            "gmail_triage": {
                "triaged_count": triaged_count,
                "counts": counts,
                "top_bulk_senders": top_bulk,
                "checked_categories": CHECKED_CATEGORIES,
                "date_range": date_range,
                "critical": critical_items,
                "block_request": block_request,
                "connected": bool(token),
            }
        }
    }
