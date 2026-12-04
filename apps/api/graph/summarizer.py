import html
import json
from datetime import datetime, timezone
from typing import Any

from core.events import event_bus
from db.models import Credential, Run
from db.session import SessionLocal
from graph.state import SarathiState
from integrations.telegram import send_telegram_message


def _build_workflow_sections(results: dict[str, Any], workflow_statuses: dict[str, str], prompt: str = "") -> list[dict[str, Any]]:
    sections: list[dict[str, Any]] = []
    low_p = (prompt or "").lower()

    if "gmail_triage" in results and (
        results["gmail_triage"].get("triaged_count", 0) > 0
        or any(k in low_p for k in ("gmail", "inbox", "email", "triage"))
    ):
        g = results["gmail_triage"]
        counts = g.get("counts", {})
        crit = len(g.get("critical", []))
        is_ok = g.get("connected", True) or bool(results.get("executed"))
        top_bulk = ", ".join(g.get("top_bulk_senders", [])[:3]) or "none"
        checked = ", ".join(g.get("checked_categories", ["interviews", "offers", "hackathons", "deadlines"]))
        breq = g.get("block_request")
        if breq:
            lines = [
                f"Matched {breq.get('matched_count', 0)} email(s) for '{breq.get('pattern')}' ({g.get('date_range', 'recent')}).",
            ]
            if breq.get("sample_subjects"):
                lines.append("Samples: " + "; ".join(breq["sample_subjects"][:2]))
        else:
            lines = [
                f"Scanned {g.get('triaged_count', 0)} email(s) ({g.get('date_range', 'recent')}): "
                f"{counts.get('critical', crit)} critical, {counts.get('normal', 0)} normal, "
                f"{counts.get('bulk', 0)} bulk, {counts.get('spam', 0)} spam.",
                f"Top bulk senders: {top_bulk}.",
            ]
            if crit == 0:
                lines.append(f"Checked for: {checked} — none matched.")
        sections.append(
            {
                "title": "Gmail",
                "status": "Done" if is_ok else "Partial",
                "priority": 1 if crit > 0 else 3,
                "lines": lines,
            }
        )

    if "github_intel" in results:
        gh = results["github_intel"]
        match = gh.get("match")
        if match:
            proof_list = [
                f"{m['skill']}: {', '.join(m.get('proof_details') or m.get('proof_repos') or [])}"
                for m in match.get("matched", [])[:4]
            ]
            matched_str = "; ".join(proof_list) or "none"
            missing_str = ", ".join(match.get("missing", [])[:6]) or "none"
            lines = [
                f"Overall {match.get('fit_score', 0)}% ({match.get('formula', '')}) · "
                f"Must-haves {match.get('must_have_score', 0)}% · Nice-to-haves {match.get('nice_to_have_score', 0)}%.",
                f"Matched: {matched_str}.",
                f"Missing: {missing_str}.",
            ]
            if match.get("used_default_role"):
                lines.append("Using default role profile (no job description provided).")
            sections.append(
                {
                    "title": "GitHub fit",
                    "status": "Done",
                    "priority": 2,
                    "used_default_role": bool(match.get("used_default_role")),
                    "lines": lines,
                }
            )
        else:
            sections.append(
                {
                    "title": "GitHub fit",
                    "status": "Partial",
                    "priority": 4,
                    "lines": ["Could not analyze GitHub profile (connect GitHub in Connect)."],
                }
            )

    if "route_plan" in results:
        rp = results["route_plan"]
        places = rp.get("places", [])
        if places:
            radius = places[0].get("search_radius_km")
            lines = []
            for p in places[:5]:
                walk_m = p.get("walking_min")
                drive_m = p.get("driving_min")
                eta_str = (
                    f"{walk_m} min walk / {drive_m} min drive"
                    if walk_m is not None and drive_m is not None
                    else f"~{p.get('duration_min', '?')} min ({p.get('default_mode', 'driving')})"
                )
                open_txt = (
                    "Open now"
                    if p.get("open_now") is True
                    else ("Closed" if p.get("open_now") is False else p.get("opening_hours", "hours not found"))
                )
                lines.append(f"{p['name']} ({p.get('branch', '')[:32]}) — {p.get('distance_km', '?')} km · {eta_str} · {open_txt}")
            if radius:
                lines.append(f"Search radius: {radius} km.")
            sections.append(
                {
                    "title": "Nearby places",
                    "status": "Done",
                    "priority": 2,
                    "places": [
                        {"name": p["name"], "map_url": p.get("map_url")} for p in places[:5] if p.get("map_url")
                    ],
                    "lines": lines,
                }
            )
        else:
            sections.append(
                {
                    "title": "Nearby places",
                    "status": "Partial",
                    "priority": 4,
                    "lines": [f"No mapped results found for '{rp.get('query', '')}' near your location."],
                }
            )

    if "web_verify" in results:
        wv = results["web_verify"]
        sub = wv.get("sub_intent")
        title = "Hackathons" if sub == "list_live_events" else "Web verification"
        if wv.get("ok"):
            events = wv.get("events", [])
            if events:
                lines = [
                    f"{e['name']} · Deadline: {e.get('deadline', 'Open')} · {e.get('mode', 'online')} — {e['url']}"
                    for e in events[:4]
                ]
            else:
                lines = [wv.get("summary", "Web verification complete.")]
            sections.append(
                {
                    "title": title,
                    "status": "Done",
                    "priority": 1,
                    "attempt_log": wv.get("attempt_log"),
                    "lines": lines,
                }
            )
        else:
            reason = wv.get("unverified_reason") or "Could not confirm live results matching your request."
            sections.append(
                {
                    "title": title,
                    "status": "Couldn't confirm",
                    "priority": 5,
                    "attempt_log": wv.get("attempt_log"),
                    "lines": [reason],
                }
            )

    if "executed" in results:
        sections.append(
            {
                "title": "Executed actions",
                "status": "Done",
                "priority": 0,
                "lines": [f"Executed {len(results['executed'])} approved action(s)."],
            }
        )

    sections.sort(key=lambda s: s["priority"])
    return sections


def _format_telegram_summary(sections: list[dict[str, Any]]) -> str:
    blocks = ["<b>Sarathi — Run Summary</b>"]
    for sec in sections:
        header = f"<b>{html.escape(sec['title'])}</b> [{html.escape(sec['status'])}]"
        body = "\n".join(f"• {html.escape(line)}" for line in sec["lines"] if line)
        blocks.append(f"{header}\n{body}")
    return "\n\n".join(blocks)[:3800]


async def summarizer_node(state: SarathiState) -> dict[str, Any]:
    run_id = state["run_id"]
    await event_bus.emit(run_id, "node.started", node="summarizer")

    results = state.get("results", {})
    wf_statuses = state.get("workflow_statuses", {})
    sections = _build_workflow_sections(results, wf_statuses, state.get("prompt") or "")

    any_partial = any(v == "partial" for v in wf_statuses.values()) or any(
        s["status"] in ("Partial", "Couldn't confirm", "Failed") for s in sections
    )
    final_status = "partial" if any_partial else "done"

    summary_lines = [
        f"[{sec['title']} · {sec['status']}] " + " ".join(l for l in sec["lines"] if l)
        for sec in sections
    ]
    summary_text = "\n".join(summary_lines) or "Run completed."
    stored_payload = json.dumps({"text": summary_text, "sections": sections})

    db = SessionLocal()
    chat_id: str | None = None
    try:
        run_row = db.query(Run).filter(Run.id == run_id).first()
        if run_row:
            run_row.status = final_status
            run_row.summary = stored_payload
            run_row.finished_at = datetime.now(timezone.utc)
        if "telegram" in (state.get("prompt") or "").lower() or state.get("trigger") == "webhook":
            tg = (
                db.query(Credential)
                .filter(Credential.user_id == state["user_id"], Credential.provider == "telegram")
                .first()
            )
            chat_id = tg.external_id if tg else None
        db.commit()
    finally:
        db.close()

    if chat_id:
        await send_telegram_message(chat_id, _format_telegram_summary(sections))

    from core.memory import channel_for_trigger, memory_store

    channel = channel_for_trigger(state.get("trigger"))
    user_id = state.get("user_id", "")
    prompt_text = state.get("prompt") or ""
    route_res = results.get("route_plan") or {}
    meta: dict[str, Any] = {
        "run_id": run_id,
        "intents": state.get("intent", []),
        "status": final_status,
    }
    if route_res.get("query"):
        meta["place_query"] = route_res["query"]
    if prompt_text:
        await memory_store.append_turn(user_id, channel, "user", prompt_text, metadata=meta)
    await memory_store.append_turn(user_id, channel, "assistant", summary_text, metadata=meta)

    await event_bus.emit(run_id, "node.completed", node="summarizer", model="summarizer")
    await event_bus.emit(run_id, "run.completed", status=final_status, summary=summary_text)
    return {"status": final_status, "summary": summary_text}
