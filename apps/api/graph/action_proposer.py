import json
import re
import secrets
from datetime import datetime, timedelta, timezone
from typing import Any
from zoneinfo import ZoneInfo

from core.events import event_bus
from core.llm_router import llm_router
from db.models import ClaimCheck, Credential, PendingAction, Run, new_uuid
from db.session import SessionLocal
from graph.state import SarathiState
from graph.trust.labels import is_actionable_label
from integrations.telegram import build_approval_keyboard, send_telegram_message


async def _parse_calendar_request(raw_prompt: str, tz_name: str = "Asia/Kolkata") -> dict[str, str]:
    now_local = datetime.now(ZoneInfo(tz_name))
    sys_msg = (
        f"Current local datetime is {now_local.isoformat()} ({tz_name}). "
        'Extract JSON {"title": "...", "start_iso": "YYYY-MM-DDTHH:MM:SS+05:30", "end_iso": "YYYY-MM-DDTHH:MM:SS+05:30", "when_label": "..."} '
        "from the user's calendar request. Strip prefixes like 'Add to calendar:'. Default duration is 1 hour."
    )
    res = await llm_router.generate(raw_prompt, system=sys_msg, task="fast", json_mode=True)
    try:
        data = json.loads(res.text)
        if data.get("title") and data.get("start_iso"):
            start_dt = datetime.fromisoformat(data["start_iso"])
            end_dt = datetime.fromisoformat(data["end_iso"]) if data.get("end_iso") else start_dt + timedelta(hours=1)
            return {
                "title": str(data["title"]).strip()[:100],
                "start_iso": start_dt.isoformat(),
                "end_iso": end_dt.isoformat(),
                "when": data.get("when_label") or start_dt.strftime("%a %d %b, %I:%M %p IST"),
            }
    except Exception:
        pass

    # Deterministic fallback if LLM is offline
    title = re.sub(r"^(?:add to calendar|schedule|mark on calendar|remind me)\s*:?\s*", "", raw_prompt, flags=re.I).strip() or "Sarathi Event"
    target_dt = (now_local + timedelta(days=1)).replace(hour=10, minute=0, second=0, microsecond=0)
    tm = re.search(r"(\d{1,2})(?::(\d{2}))?\s*(am|pm)", raw_prompt, re.I)
    if tm:
        hr = int(tm.group(1))
        mn = int(tm.group(2) or 0)
        ampm = tm.group(3).lower()
        if ampm == "pm" and hr < 12:
            hr += 12
        elif ampm == "am" and hr == 12:
            hr = 0
        target_dt = target_dt.replace(hour=hr, minute=mn)
    return {
        "title": title[:100],
        "start_iso": target_dt.isoformat(),
        "end_iso": (target_dt + timedelta(hours=1)).isoformat(),
        "when": target_dt.strftime("%a %d %b, %I:%M %p IST"),
    }


async def action_proposer_node(state: SarathiState) -> dict[str, Any]:
    run_id = state["run_id"]
    user_id = state["user_id"]
    results = state.get("results", {})
    prompt = (state.get("prompt") or "").lower()

    await event_bus.emit(run_id, "node.started", node="action_proposer")

    proposed: list[dict[str, Any]] = []

    # 1. Propose calendar events from critical Gmail items
    gmail_res = results.get("gmail_triage", {})
    for item in gmail_res.get("critical", []):
        ext = item.get("extracted", {})
        proposed.append(
            {
                "type": "calendar.create",
                "payload": {
                    "title": ext.get("title") or item.get("subject", "Interview / Deadline"),
                    "start_iso": ext.get("start_iso"),
                    "description": f"From: {item.get('sender', '')}\n{item.get('snippet', '')}",
                    "message_id": item.get("id"),
                },
                "preview": {
                    "title": ext.get("title") or item.get("subject", "Interview / Deadline"),
                    "source": item.get("sender", ""),
                    "when": ext.get("start_iso") or "Tomorrow 11:00 IST",
                    "reminders": ["1 day before", "2 hours before", "15 min before"],
                },
            }
        )

    # 1b. Propose blocking & archiving matched Gmail sender if requested
    block_req = gmail_res.get("block_request")
    if block_req and block_req.get("pattern"):
        pat = block_req["pattern"]
        cnt = block_req.get("matched_count", 0)
        proposed.append(
            {
                "type": "gmail.block",
                "payload": {
                    "pattern": pat,
                    "message_ids": block_req.get("message_ids", []),
                },
                "preview": {
                    "title": f"Block '{pat}' & archive {cnt} email(s)",
                    "source": f"{cnt} matching email(s) in Gmail",
                    "when": "Immediate on approval",
                },
            }
        )

    # 2. If user explicitly asked to add/mark/schedule/submit, propose an action for HITL
    # Hard rule: never propose actions from unverified or suspicious web claims
    web_claims = results.get("web_verify", {}).get("claims", [])
    has_untrusted_only = bool(web_claims) and not any(is_actionable_label(c.get("label", "")) for c in web_claims)
    if not proposed and not has_untrusted_only and any(k in prompt for k in ("add to calendar", "schedule", "mark on calendar", "remind me")):
        parsed = await _parse_calendar_request(state.get("prompt") or "Sarathi Event")
        proposed.append(
            {
                "type": "calendar.create",
                "payload": {
                    "title": parsed["title"],
                    "start_iso": parsed["start_iso"],
                    "end_iso": parsed["end_iso"],
                    "timezone": "Asia/Kolkata",
                    "description": "Created by Sarathi",
                },
                "preview": {
                    "title": parsed["title"],
                    "when": parsed["when"],
                    "reminders": ["1 day before", "2 hours before", "15 min before"],
                },
            }
        )

    persisted: list[dict[str, Any]] = []
    if proposed:
        db = SessionLocal()
        try:
            tg_cred = (
                db.query(Credential)
                .filter(Credential.user_id == user_id, Credential.provider == "telegram")
                .first()
            )
            chat_id = tg_cred.external_id if tg_cred else None

            for p in proposed:
                action_id = new_uuid()
                nonce = secrets.token_hex(6)
                row = PendingAction(
                    id=action_id,
                    run_id=run_id,
                    user_id=user_id,
                    type=p["type"],
                    payload_json=json.dumps(p["payload"]),
                    preview_json=json.dumps(p["preview"]),
                    status="pending",
                    nonce=nonce,
                    expires_at=datetime.now(timezone.utc) + timedelta(hours=48),
                )
                db.add(row)
                persisted.append({"id": action_id, "type": p["type"], "preview": p["preview"], "nonce": nonce})
                await event_bus.emit(
                    run_id,
                    "approval.required",
                    action_id=action_id,
                    action_type=p["type"],
                    preview=p["preview"],
                )
                if chat_id:
                    title = p["preview"].get("title", p["type"])
                    await send_telegram_message(
                        chat_id,
                        f"🟡 <b>Sarathi needs your approval</b>\n{p['type']}: <b>{title}</b>",
                        reply_markup=build_approval_keyboard(action_id, nonce),
                    )

            run_row = db.query(Run).filter(Run.id == run_id).first()
            if run_row:
                run_row.status = "waiting_approval"
            db.commit()
        finally:
            db.close()

    await event_bus.emit(run_id, "node.completed", node="action_proposer", model="policy")
    return {
        "pending_actions": persisted,
        "status": "waiting_approval" if persisted else "running",
    }
