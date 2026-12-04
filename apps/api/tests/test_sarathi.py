import asyncio
import json

import pytest
from fastapi.testclient import TestClient

from core.llm_router import llm_router
from db.models import PendingAction, Run
from db.session import SessionLocal, init_db
from main import app
from scheduler.probes import is_duplicate_alert


@pytest.fixture(scope="module")
def client():
    init_db()
    with TestClient(app) as c:
        yield c


def test_health(client: TestClient):
    resp = client.get("/api/v1/health")
    assert resp.status_code == 200
    assert resp.json()["status"] == "ok"


def test_auth_and_hitl_pause_resume(client: TestClient):
    # Register user
    reg = client.post(
        "/api/v1/auth/register",
        json={"email": "arjun@sarathi.dev", "password": "secret-password", "display_name": "Arjun"},
    )
    assert reg.status_code in (200, 409)
    if reg.status_code == 409:
        login = client.post(
            "/api/v1/auth/login",
            json={"email": "arjun@sarathi.dev", "password": "secret-password"},
        )
        assert login.status_code == 200

    # Start a run that proposes a calendar action
    start = client.post(
        "/api/v1/runs",
        json={"prompt": "Add to calendar: Zoho interview Friday 11 AM"},
    )
    assert start.status_code == 200
    run_id = start.json()["run_id"]

    # Wait briefly for background task to hit approval gate
    import time
    for _ in range(20):
        detail = client.get(f"/api/v1/runs/{run_id}").json()
        if detail["status"] in ("waiting_approval", "done", "failed"):
            break
        time.sleep(0.1)

    assert detail["status"] == "waiting_approval"
    assert len(detail["pending_actions"]) == 1
    action_id = detail["pending_actions"][0]["id"]
    assert detail["pending_actions"][0]["status"] == "pending"

    # Approve action -> resumes LangGraph from checkpoint -> executes -> done
    appr = client.post(f"/api/v1/approvals/{action_id}/approve")
    assert appr.status_code == 200

    # Idempotent double-tap check
    appr2 = client.post(f"/api/v1/approvals/{action_id}/approve")
    assert appr2.status_code == 200
    assert "idempotent" in appr2.json()["message"].lower()

    final_detail = client.get(f"/api/v1/runs/{run_id}").json()
    assert final_detail["status"] == "done"
    assert final_detail["pending_actions"][0]["status"] == "executed"


@pytest.mark.asyncio
async def test_llm_router_offline_fallback(monkeypatch):
    from core.config import get_settings

    settings = get_settings()
    monkeypatch.setattr(settings, "GROQ_API_KEY", "")
    monkeypatch.setattr(settings, "GEMINI_API_KEY", "")
    monkeypatch.setattr(settings, "OLLAMA_BASE_URL", "http://127.0.0.1:9")

    res = await llm_router.generate("Check my gmail inbox for interviews", json_mode=True)
    assert res.provider == "local"
    assert res.model == "heuristic-fallback"
    data = json.loads(res.text)
    assert "gmail_triage" in data["intents"]


def test_dedupe_prevents_duplicate_alerts():
    key = "dedupe:test-user:abc123"
    assert is_duplicate_alert(key) is False
    assert is_duplicate_alert(key) is True


# --- Acceptance Tests ---

@pytest.mark.asyncio
async def test_1_devfolio_sub_intent_and_no_doc_domains(monkeypatch):
    from graph.router import router_node
    from graph.agents import browser as browser_mod

    state = {
        "run_id": "run_t1",
        "user_id": "u1",
        "trigger": "user",
        "prompt": "Triage my gmail inbox, match my GitHub repos to a Python backend role, find banks near me, and verify Devfolio hackathons",
        "intent": [],
        "web_sub_intent": None,
        "plan": [],
        "results": {},
        "evidence": [],
        "pending_actions": [],
        "approvals": {},
        "errors": [],
        "workflow_statuses": {},
        "status": "planning",
        "summary": None,
    }
    r_out = await router_node(state)
    assert "web_verify" in r_out["intent"]
    assert r_out["web_sub_intent"] == "list_live_events"
    assert browser_mod.is_doc_domain("https://guide.devfolio.co/docs/guide/setup") is True

    async def fake_scrape(run_id, listing_url="https://devfolio.co/hackathons"):
        return {
            "ok": True,
            "hackathons": [
                {"name": "ETHIndia 2026", "deadline": "Dec 15, 2026", "mode": "offline", "url": "https://ethindia.devfolio.co"}
            ],
            "screenshot_key": "devfolio_test.png",
            "url": listing_url,
            "error": None,
        }

    monkeypatch.setattr(browser_mod, "scrape_devfolio_hackathons", fake_scrape)
    b_out = await browser_mod.browser_agent_node({**state, **r_out})
    events = b_out["results"]["web_verify"]["events"]
    assert len(events) == 1
    assert events[0]["name"] == "ETHIndia 2026"
    assert events[0]["deadline"]
    assert "guide.devfolio.co" not in events[0]["url"]
    assert b_out["evidence"][0]["kind"] == "screenshot"


@pytest.mark.asyncio
async def test_2_and_3_devfolio_failure_sets_partial_status(monkeypatch):
    from graph.verifier import verifier_node
    from graph.summarizer import summarizer_node
    from graph import verifier as verifier_mod

    async def fail_scrape(run_id, listing_url="https://devfolio.co/hackathons"):
        return {"ok": False, "hackathons": [], "screenshot_key": None, "url": listing_url, "error": "Timeout"}

    monkeypatch.setattr(verifier_mod, "scrape_devfolio_hackathons", fail_scrape)

    state = {
        "run_id": "run_t2",
        "user_id": "u1",
        "trigger": "user",
        "prompt": "verify Devfolio hackathons",
        "intent": ["web_verify"],
        "web_sub_intent": "list_live_events",
        "plan": [],
        "results": {"web_verify": {"sub_intent": "list_live_events", "ok": False, "events": [], "summary": "Could not confirm"}},
        "evidence": [],
        "pending_actions": [],
        "approvals": {},
        "errors": [],
        "workflow_statuses": {},
        "status": "running",
        "summary": None,
    }
    v_out = await verifier_node(state)
    assert v_out["workflow_statuses"]["web_verify"] == "partial"
    merged_state = {**state, **v_out, "results": {**state["results"], **v_out.get("results", {})}}
    s_out = await summarizer_node(merged_state)
    assert s_out["status"] == "partial"
    assert "Couldn't confirm" in s_out["summary"]


def test_4_github_match_never_100_with_missing_must_haves():
    from integrations.github import match_job_to_profile

    profile = {
        "username": "dev1",
        "skills": ["Python"],
        "repos": [{"name": "my-script", "language": "Python", "description": "", "topics": [], "dep_text": ""}],
    }
    res = match_job_to_profile("Python backend role", profile)
    assert res["fit_score"] < 100
    assert len(res["missing"]) > 0
    py_match = next(m for m in res["matched"] if m["skill"] == "python")
    assert "my-script" in py_match["proof_repos"]


def test_5_route_filters_highway_refs():
    from integrations.nominatim import is_valid_bank_result

    assert is_valid_bank_result("NH544D", "secondary", "highway") is False
    assert is_valid_bank_result("SH 12", "primary", "highway") is False
    assert is_valid_bank_result("State Bank of India", "bank", "amenity") is True


def test_6_lookalike_domain_suspicious_and_non_actionable():
    from graph.trust import is_actionable_label, score_domain, score_to_label

    res = score_domain("https://devfol1o.co/hack", "devfol1o.co", pass_type="open")
    label = score_to_label(res["score"])
    assert label == "suspicious"
    assert res["rejected"] is True
    assert is_actionable_label(label) is False


def test_7_dedupe_collapses_urls_and_syndicated_copies():
    from graph.trust import dedupe_candidates

    items = [
        {"url": "https://devfolio.co/hackathons?utm_source=x", "title": "Hackathon X Opens Today", "content": "Join Hackathon X for AI builders"},
        {"url": "https://devfolio.co/hackathons/", "title": "Hackathon X Opens Today", "content": "Join Hackathon X for AI builders"},
        {"url": "https://mirror.example.com/news", "title": "Hackathon X Opens Today", "content": "Join Hackathon X for AI builders now"},
    ]
    deduped, collapsed = dedupe_candidates(items)
    assert len(deduped) == 1
    assert collapsed == 2


def test_8_truncate_words_never_cuts_mid_word():
    from graph.agents.browser import truncate_words

    out = truncate_words("Confirming your hackathon details and registration", 20)
    assert out.endswith("…")
    assert "hack" not in out or "hackathon" in out


def test_github_framework_requires_dependency_file():
    from integrations.github import match_job_to_profile

    # Repo name has "fastapi" in name, but NO requirements.txt / pyproject.toml -> should NOT count framework
    profile = {
        "username": "dev2",
        "skills": ["Python"],
        "repos": [{"name": "fastapi-demo", "language": "Python", "description": "", "topics": [], "dep_text": ""}],
    }
    res = match_job_to_profile("Python backend role", profile)
    assert "web framework (fastapi/django/flask)" in res["missing"]
    assert res["must_have_score"] < 100

    # Now with requirements.txt containing fastapi -> counts with proof_details
    profile["repos"][0]["dep_text"] = "requirements.txt:fastapi==0.115.0\nsqlalchemy==2.0"
    res2 = match_job_to_profile("Python backend role", profile)
    fw = next(m for m in res2["matched"] if "web framework" in m["skill"])
    assert "fastapi-demo (requirements.txt)" in fw["proof_details"]


@pytest.mark.asyncio
async def test_live_devfolio_scrape_if_reachable():
    import httpx
    from graph.agents.browser import scrape_devfolio_hackathons

    try:
        r = httpx.get("https://devfolio.co/hackathons", timeout=10.0)
        reachable = r.status_code < 500
    except Exception:
        reachable = False

    if not reachable:
        pytest.skip("devfolio.co not reachable")

    res = await scrape_devfolio_hackathons("live_test_devfolio")
    assert res["screenshot_key"] is not None
    assert res["attempt_log"] is not None
    assert res["ok"] is True and len(res["hackathons"]) > 0, f"Live Devfolio scrape returned 0 hackathons: {res['attempt_log']}"


def test_source_trust_pipeline_and_voting(client: TestClient):
    from graph.trust import (
        check_content_red_flags,
        dedupe_candidates,
        infer_topic_and_domains,
        score_domain,
        score_to_label,
    )

    # Gate 1: topic filtering
    cfg = infer_topic_and_domains("Find hackathons closing this month", ["spam.xyz"])
    assert "devfolio.co" in cfg["include_domains"]
    assert "spam.xyz" in cfg["exclude_domains"]

    # Gate 2: URL & syndication dedupe
    deduped, collapsed = dedupe_candidates(
        [
            {"url": "https://devfolio.co/hack?utm_source=x", "title": "Hackathon 2026", "content": "Build AI apps"},
            {"url": "https://www.devfolio.co/hack/", "title": "Hackathon 2026", "content": "Build AI apps"},
        ]
    )
    assert len(deduped) == 1
    assert collapsed == 1

    # Gate 3 & 4: lookalike + scam red flags
    lookalike = score_domain("https://devfol1o.co/hack", "devfol1o.co", pass_type="open")
    assert lookalike["score"] < 40
    rf = check_content_red_flags("Pay Rs 500 registration fee on WhatsApp only! Guaranteed job.")
    assert rf["penalty"] >= 50
    assert score_to_label(20) == "suspicious"

    # Vote & blocklist API
    client.post(
        "/api/v1/auth/login",
        json={"email": "arjun@sarathi.dev", "password": "secret-password"},
    )
    vote_resp = client.post("/api/v1/sources/fake-hack.xyz/vote", json={"vote": "fake"})
    assert vote_resp.status_code == 200
    assert vote_resp.json()["blocked"] is True

    bl_resp = client.get("/api/v1/sources/blocklist")
    assert bl_resp.status_code == 200
    patterns = [item["pattern"] for item in bl_resp.json()["items"]]
    assert "fake-hack.xyz" in patterns


@pytest.mark.asyncio
async def test_memory_store_db_fallback_and_redis():
    from core.memory import MemoryStore
    from db.models import User
    from db.session import SessionLocal

    db = SessionLocal()
    try:
        user = db.query(User).first()
        if not user:
            user = User(email="mem@sarathi.dev", display_name="Mem")
            db.add(user)
            db.commit()
            db.refresh(user)
        user_id = user.id
    finally:
        db.close()

    store = MemoryStore()
    store.set_redis_client(None)

    # DB fallback write + read
    await store.append_turn(user_id, "telegram", "user", "List nearby banks", {"intents": ["route_plan"]})
    await store.append_turn(user_id, "telegram", "assistant", "Found 2 banks.", {"intents": ["route_plan"]})
    turns = await store.get_recent_turns(user_id, channel="telegram", limit=4)
    assert len(turns) >= 2
    assert turns[-2]["content"] == "List nearby banks"
    assert turns[-1]["role"] == "assistant"

    await store.set_preference(user_id, "last_place_query", "bank", source="auto")
    prefs = await store.get_preferences(user_id)
    assert prefs["last_place_query"] == "bank"

    # Simulated Redis client + error fallback to DB
    class FakeRedis:
        def __init__(self):
            self.lists: dict[str, list[str]] = {}
            self.hashes: dict[str, dict[str, str]] = {}

        async def rpush(self, key, *vals):
            self.lists.setdefault(key, []).extend(vals)

        async def ltrim(self, key, start, end):
            self.lists[key] = self.lists[key][start:]

        async def expire(self, key, ttl):
            return True

        async def delete(self, key):
            self.lists.pop(key, None)

        async def lrange(self, key, start, end):
            items = self.lists.get(key, [])
            return items[start:] if start < 0 else items[start : end + 1]

        async def hset(self, key, field=None, value=None, mapping=None):
            h = self.hashes.setdefault(key, {})
            if mapping:
                h.update(mapping)
            elif field is not None:
                h[field] = value

        async def hgetall(self, key):
            return dict(self.hashes.get(key, {}))

    fake = FakeRedis()
    store.set_redis_client(fake)
    await store.append_turn(user_id, "telegram", "user", "make it 30km", {"intents": ["route_plan"]})
    redis_turns = await store.get_recent_turns(user_id, channel="telegram", limit=4)
    assert redis_turns[-1]["content"] == "make it 30km"


def test_route_extract_radius_km():
    from graph.agents.route import _extract_radius_km

    assert _extract_radius_km("I want the banks radius 30km") == 30.0
    assert _extract_radius_km("hospitals within 12.5 km") == 12.5
    assert _extract_radius_km("List nearby banks") is None
