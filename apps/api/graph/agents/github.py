from typing import Any

from core.config import get_settings
from core.events import event_bus
from core.security import decrypt_secret
from db.models import Credential
from db.session import SessionLocal
from graph.state import SarathiState
from integrations.github import extract_role_requirements, fetch_github_profile, match_job_to_profile


async def github_agent_node(state: SarathiState) -> dict[str, Any]:
    run_id = state["run_id"]
    user_id = state["user_id"]
    prompt = state.get("prompt") or ""
    await event_bus.emit(run_id, "node.started", node="github")

    db = SessionLocal()
    try:
        cred = (
            db.query(Credential)
            .filter(Credential.user_id == user_id, Credential.provider == "github")
            .first()
        )
        token = (decrypt_secret(cred.access_token_enc) if cred else None) or get_settings().GITHUB_TOKEN or None
        username = cred.external_id if cred else None
    finally:
        db.close()

    profile = await fetch_github_profile(token=token, username=username)
    match_report = None
    if profile.get("username"):
        reqs = await extract_role_requirements(prompt)
        match_report = match_job_to_profile(prompt, profile, requirements=reqs)

    await event_bus.emit(run_id, "node.completed", node="github", model="github-rest")
    return {"results": {"github_intel": {"profile": profile, "match": match_report}}}
