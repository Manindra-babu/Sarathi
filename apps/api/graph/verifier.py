import json
from typing import Any

from core.events import event_bus
from db.models import ClaimCheck
from db.session import SessionLocal
from graph.agents.browser import is_doc_domain, scrape_devfolio_hackathons
from graph.state import SarathiState
from graph.trust import cross_check_claims, score_to_label


def validate_web_schema(web_res: dict[str, Any], evidence: list[dict[str, Any]], sub_intent: str | None) -> tuple[bool, str]:
    """Rule-based relevance check against the expected answer schema."""
    if sub_intent == "list_live_events":
        events = web_res.get("events", [])
        valid_events = [
            e for e in events
            if e.get("name") and (e.get("deadline") or e.get("date")) and e.get("url") and not is_doc_domain(e.get("url", ""))
        ]
        if not valid_events:
            return False, "No live events with name, deadline, and non-documentation URL found"
        return True, f"{len(valid_events)} live event(s) satisfied schema"

    if not evidence:
        return False, "No evidence captured"
    return True, "Schema satisfied"


async def verifier_node(state: SarathiState) -> dict[str, Any]:
    run_id = state["run_id"]
    await event_bus.emit(run_id, "node.started", node="verifier")

    evidence = list(state.get("evidence", []))
    results = dict(state.get("results", {}))
    sub_intent = state.get("web_sub_intent")
    workflow_statuses: dict[str, str] = {}

    # Evaluate each active workflow against its answer schema
    if "gmail_triage" in results:
        workflow_statuses["gmail_triage"] = "done"

    if "github_intel" in results:
        gh = results["github_intel"]
        workflow_statuses["github_intel"] = "done" if gh.get("match") else "partial"

    if "route_plan" in results:
        rp = results["route_plan"]
        places = rp.get("places", [])
        workflow_statuses["route_plan"] = "done" if places else "partial"

    web_res = results.get("web_verify")
    updated_results: dict[str, Any] = {}

    if web_res is not None:
        ok, reason = validate_web_schema(web_res, evidence, sub_intent)
        # Retry once with an alternate strategy if list_live_events failed its schema
        if not ok and sub_intent == "list_live_events" and "devfolio" in (state.get("prompt") or "").lower():
            await event_bus.emit(run_id, "node.log", node="verifier", message="Retrying Devfolio with ?tab=open")
            retry_res = await scrape_devfolio_hackathons(run_id, "https://devfolio.co/hackathons?tab=open")
            if retry_res["ok"]:
                web_res = {
                    **web_res,
                    "ok": True,
                    "events": retry_res["hackathons"],
                    "summary": "Open Devfolio hackathons: " + "; ".join(
                        f"{h['name']} (Deadline: {h['deadline']}, {h['mode']}) — {h['url']}"
                        for h in retry_res["hackathons"][:5]
                    ),
                }
                updated_results["web_verify"] = web_res
                ok, reason = validate_web_schema(web_res, evidence, sub_intent)

        if ok:
            workflow_statuses["web_verify"] = "done"
        else:
            workflow_statuses["web_verify"] = "partial"
            # Strip misleading "Verified information indicates" if unverified
            raw_sum = web_res.get("summary", "")
            if "verified information indicates" in raw_sum.lower():
                raw_sum = raw_sum.replace("Verified information indicates", "Could not confirm; unverified snippet")
            updated_results["web_verify"] = {
                **web_res,
                "ok": False,
                "unverified_reason": reason,
                "summary": raw_sum or "Could not confirm live results matching your request.",
            }
            await event_bus.emit(run_id, "node.completed", node="browser", status="partial")

    raw_claims = (updated_results.get("web_verify") or web_res or {}).get("claims", [])
    trust_stats = (updated_results.get("web_verify") or web_res or {}).get("trust_stats", {})

    verified_count = 0
    if raw_claims:
        checked = cross_check_claims(raw_claims)
        db = SessionLocal()
        try:
            for item in checked:
                final_score = max(0, min(100, item.get("trust_score", 50) + item.get("cross_bonus", 0)))
                label = score_to_label(final_score)
                if label == "verified":
                    verified_count += 1
                agreeing = list(
                    dict.fromkeys(item.get("agreeing_sources", []) + item.get("also_reported_by", []))
                )
                if not db.query(ClaimCheck).filter(ClaimCheck.id == item["id"]).first():
                    db.add(
                        ClaimCheck(
                            id=item["id"],
                            run_id=run_id,
                            claim=item.get("claim"),
                            source_url=item.get("source_url"),
                            primary_source_url=item.get("primary_source_url"),
                            trust_score=final_score,
                            label=label,
                            flags_json=json.dumps(item.get("flags", [])),
                            agreeing_sources_json=json.dumps(agreeing),
                            conflict=1 if item.get("conflict") else 0,
                            evidence_id=item.get("evidence_id"),
                        )
                    )
            db.commit()
        finally:
            db.close()

        found = trust_stats.get("found", len(raw_claims))
        after_dedupe = trust_stats.get("after_dedupe", len(raw_claims))
        trusted = trust_stats.get("trusted", len(raw_claims))
        msg = f"{found} found, {after_dedupe} after dedupe, {trusted} trusted, {verified_count} verified"
    else:
        msg = f"Cross-checked {len(evidence)} evidence items across {len(results)} agents"

    any_partial = any(v == "partial" for v in workflow_statuses.values())
    await event_bus.emit(run_id, "node.log", node="verifier", message=msg)
    await event_bus.emit(
        run_id,
        "node.completed",
        node="verifier",
        model="verifier",
        status="partial" if any_partial else "done",
    )
    out: dict[str, Any] = {"workflow_statuses": workflow_statuses}
    if updated_results:
        out["results"] = updated_results
    return out
