import asyncio
import json
import re
import uuid
from datetime import datetime, timezone
from typing import Any
from urllib.parse import urlparse

import structlog

from core.config import get_settings
from core.events import event_bus
from core.llm_router import llm_router
from db.models import Blocklist, SourceReputation
from db.session import SessionLocal
from graph.state import SarathiState
from graph.trust import (
    analyze_live_page_links,
    check_content_red_flags,
    dedupe_candidates,
    extract_domain,
    infer_topic_and_domains,
    score_domain,
    score_to_label,
)
from integrations.tavily import search_web_tavily

logger = structlog.get_logger()

_browser_semaphore: asyncio.Semaphore | None = None

DOC_DOMAINS = ("guide.devfolio.co", "docs.devfolio.co", "docs.python.org", "developer.mozilla.org")


def _get_semaphore() -> asyncio.Semaphore:
    global _browser_semaphore
    if _browser_semaphore is None:
        _browser_semaphore = asyncio.Semaphore(get_settings().PLAYWRIGHT_MAX_CONCURRENCY)
    return _browser_semaphore


def truncate_words(text: str, max_len: int = 220) -> str:
    """Truncate text at a word boundary and append an ellipsis—never mid-word."""
    clean = re.sub(r"\s+", " ", (text or "")).strip()
    if len(clean) <= max_len:
        return clean
    cut = clean[:max_len]
    if " " in cut:
        cut = cut.rsplit(" ", 1)[0]
    return cut.rstrip(".,;:") + "…"


def is_doc_domain(url: str) -> bool:
    host = urlparse(url or "").netloc.lower()
    if host.startswith("www."):
        host = host[4:]
    return any(host == d or host.endswith(f".{d}") for d in DOC_DOMAINS)


async def _capture_page_with_playwright(url: str, run_id: str) -> dict[str, Any]:
    """
    Launch Chromium with Render-Free-safe flags (--no-sandbox --disable-dev-shm-usage),
    limit concurrency to 1, and close the browser immediately after each run.
    """
    settings = get_settings()
    sem = _get_semaphore()
    async with sem:
        try:
            from playwright.async_api import async_playwright

            async with async_playwright() as p:
                browser = await p.chromium.launch(
                    headless=True,
                    args=["--no-sandbox", "--disable-dev-shm-usage", "--disable-gpu"],
                )
                try:
                    context = await browser.new_context(
                        accept_downloads=False,
                        viewport={"width": 1280, "height": 720},
                    )
                    page = await context.new_page()
                    await page.goto(url, wait_until="domcontentloaded", timeout=15000)
                    final_url = page.url
                    title = await page.title()
                    text = await page.evaluate("() => document.body ? document.body.innerText.slice(0, 2500) : ''")
                    outbound_links = await page.evaluate(
                        "() => Array.from(document.querySelectorAll('a[href]')).slice(0, 40).map(a => a.href)"
                    )
                    filename = f"{run_id}_{uuid.uuid4().hex[:8]}.png"
                    out_path = settings.screenshot_path / filename
                    await page.screenshot(path=str(out_path), full_page=False)
                    return {
                        "ok": True,
                        "title": title,
                        "text": text,
                        "final_url": final_url,
                        "outbound_links": outbound_links,
                        "screenshot_key": filename,
                        "url": url,
                    }
                finally:
                    await browser.close()
        except Exception as exc:
            logger.warning("playwright_capture_failed", url=url, error=str(exc))
            return {"ok": False, "url": url, "error": str(exc), "text": "", "final_url": url, "outbound_links": []}


def _parse_deadline_sort_key(date_str: str | None) -> float:
    if not date_str:
        return 9e12
    low = date_str.lower().strip()
    for fmt in ("%Y-%m-%d", "%d %b %Y", "%b %d, %Y", "%d %B %Y"):
        try:
            return datetime.strptime(date_str.strip(), fmt).timestamp()
        except ValueError:
            continue
    m = re.search(r"(\d+)\s*(day|hour|hr|d|h)", low)
    if m:
        val = int(m.group(1))
        return val * (3600 if "h" in m.group(2) else 86400)
    return 8e12


async def scrape_devfolio_hackathons(run_id: str, listing_url: str = "https://devfolio.co/hackathons") -> dict[str, Any]:
    """
    Open https://devfolio.co/hackathons with Playwright, wait for networkidle & visible listing,
    capture XHR/JSON hackathon payloads, scroll to trigger lazy loading, ALWAYS save a screenshot,
    and fall back to Gemini Vision if DOM & JSON both fail.
    """
    settings = get_settings()
    sem = _get_semaphore()
    screenshot_key: str | None = None
    screenshot_bytes: bytes | None = None
    hackathons: list[dict[str, Any]] = []
    attempt_log: dict[str, Any] = {
        "urls_visited": [listing_url],
        "final_url": listing_url,
        "http_status": None,
        "wait_conditions": [],
        "selectors_tried": ['a[href*=".devfolio.co"]', '[class*="HackathonCard"]', "h2, h3"],
        "json_endpoints": [],
        "bot_wall_detected": False,
        "error": None,
    }

    async with sem:
        try:
            from playwright.async_api import async_playwright

            async with async_playwright() as p:
                browser = await p.chromium.launch(
                    headless=True,
                    args=["--no-sandbox", "--disable-dev-shm-usage", "--disable-gpu"],
                )
                try:
                    context = await browser.new_context(
                        user_agent=(
                            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                            "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
                        ),
                        accept_downloads=False,
                        viewport={"width": 1280, "height": 800},
                    )
                    page = await context.new_page()
                    json_payloads: list[Any] = []

                    async def _on_response(resp):
                        ct = resp.headers.get("content-type", "")
                        if "json" in ct or "api" in resp.url or "graphql" in resp.url:
                            try:
                                txt = await resp.text()
                                if "hackathon" in txt.lower() or "slug" in txt.lower():
                                    attempt_log["json_endpoints"].append(f"{resp.status} {resp.url[:120]}")
                                    json_payloads.append(json.loads(txt))
                            except Exception:
                                pass

                    page.on("response", _on_response)
                    resp = await page.goto(listing_url, wait_until="domcontentloaded", timeout=20000)
                    attempt_log["http_status"] = resp.status if resp else None
                    attempt_log["final_url"] = page.url

                    try:
                        await page.wait_for_load_state("networkidle", timeout=10000)
                        attempt_log["wait_conditions"].append("networkidle")
                    except Exception:
                        attempt_log["wait_conditions"].append("networkidle_timeout")

                    try:
                        await page.wait_for_selector('a[href*=".devfolio.co"], h2, h3', timeout=8000)
                        attempt_log["wait_conditions"].append("listing_selector_visible")
                    except Exception:
                        attempt_log["wait_conditions"].append("listing_selector_timeout")

                    await page.evaluate("window.scrollBy(0, 900)")
                    await page.wait_for_timeout(1200)

                    # ALWAYS capture screenshot (even if scraping fails)
                    screenshot_key = f"{run_id}_devfolio_{uuid.uuid4().hex[:6]}.png"
                    out_path = settings.screenshot_path / screenshot_key
                    screenshot_bytes = await page.screenshot(path=str(out_path), full_page=False)

                    body_text = await page.evaluate("() => document.body ? document.body.innerText.slice(0, 1500) : ''")
                    if any(w in (body_text or "").lower() for w in ("verify you are human", "cloudflare", "access denied", "captcha")):
                        attempt_log["bot_wall_detected"] = True

                    # 1. Try parsing captured XHR/JSON payloads first
                    def _walk_json(obj):
                        if isinstance(obj, dict):
                            if obj.get("name") and (obj.get("slug") or obj.get("url") or obj.get("hackathon_url")):
                                slug = obj.get("slug")
                                h_url = obj.get("url") or obj.get("hackathon_url") or (f"https://{slug}.devfolio.co" if slug else "")
                                deadline = obj.get("ends_at") or obj.get("apply_by") or obj.get("starts_at") or "Open"
                                if h_url and not is_doc_domain(h_url):
                                    hackathons.append(
                                        {
                                            "name": str(obj["name"]).strip(),
                                            "organizer": obj.get("organizer", "Devfolio"),
                                            "deadline": str(deadline)[:24],
                                            "prize": obj.get("prize"),
                                            "mode": "online" if obj.get("is_online") else "offline",
                                            "location": obj.get("city") or "Online",
                                            "url": h_url,
                                        }
                                    )
                            for v in obj.values():
                                _walk_json(v)
                        elif isinstance(obj, list):
                            for item in obj:
                                _walk_json(item)

                    for payload in json_payloads:
                        _walk_json(payload)

                    # 2. Fallback to DOM card extraction
                    if not hackathons:
                        raw_cards = await page.evaluate(
                            """() => {
                                const anchors = Array.from(document.querySelectorAll('a[href*=".devfolio.co"]'));
                                const seen = new Set();
                                const items = [];
                                for (const a of anchors) {
                                    const href = a.href || '';
                                    if (!href || href.includes('guide.devfolio.co') || seen.has(href)) continue;
                                    seen.add(href);
                                    const card = a.closest('div') || a;
                                    const text = (card.innerText || a.innerText || '').trim();
                                    const h = card.querySelector('h1,h2,h3,h4') || a;
                                    const name = (h.innerText || '').split('\\n')[0].trim();
                                    if (name && name.length > 2) {
                                        items.push({ name, url: href, raw_text: text.slice(0, 500) });
                                    }
                                }
                                return items.slice(0, 20);
                            }"""
                        )

                        for card in raw_cards or []:
                            raw = card.get("raw_text", "")
                            low = raw.lower()
                            if "ended" in low or "closed" in low:
                                continue
                            mode = "online" if "online" in low else ("offline" if "offline" in low or "in-person" in low else "hybrid")
                            date_m = re.search(
                                r"((?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\s+\d{1,2}(?:,\s*\d{4})?|\d+\s+(?:days?|hours?)\s+left|Open)",
                                raw,
                                re.I,
                            )
                            prize_m = re.search(r"(\$\s?[\d,]+|₹\s?[\d,]+|[\d,]+\s*(?:USD|INR))", raw, re.I)
                            deadline = date_m.group(1) if date_m else "Open"
                            hackathons.append(
                                {
                                    "name": card["name"],
                                    "organizer": "Devfolio",
                                    "start_date": deadline,
                                    "end_date": deadline,
                                    "deadline": deadline,
                                    "prize": prize_m.group(1) if prize_m else None,
                                    "mode": mode,
                                    "location": "Online" if mode == "online" else "See listing",
                                    "url": card["url"],
                                }
                            )
                finally:
                    await browser.close()
        except Exception as exc:
            attempt_log["error"] = str(exc)
            logger.warning("devfolio_playwright_failed", error=attempt_log["error"])

    # 3. Vision fallback on screenshot if DOM & JSON both returned nothing
    if not hackathons and screenshot_bytes is not None:
        try:
            vis = await llm_router.generate(
                'Extract open hackathons visible in this screenshot. Return strict JSON: '
                '{"hackathons": [{"name": "...", "deadline": "...", "mode": "online|offline", "prize": "...", "url": "https://devfolio.co/hackathons"}]}. '
                'If none are visible, return {"hackathons": []}.',
                task="deep",
                json_mode=True,
                image_bytes=screenshot_bytes,
            )
            parsed = json.loads(vis.text)
            for h in parsed.get("hackathons", []):
                if h.get("name") and (h.get("deadline") or h.get("date")) and not is_doc_domain(h.get("url", "")):
                    hackathons.append(
                        {
                            "name": h["name"],
                            "organizer": h.get("organizer", "Devfolio"),
                            "deadline": h.get("deadline") or h.get("date"),
                            "prize": h.get("prize"),
                            "mode": h.get("mode", "online"),
                            "location": h.get("location", "Online"),
                            "url": h.get("url") or listing_url,
                        }
                    )
        except Exception as exc:
            logger.warning("devfolio_vision_fallback_failed", error=str(exc))

    # Dedupe and sort by nearest deadline
    deduped_h: list[dict[str, Any]] = []
    seen_urls: set[str] = set()
    for h in hackathons:
        u = h.get("url", "")
        if u and u not in seen_urls and not is_doc_domain(u):
            seen_urls.add(u)
            deduped_h.append(h)

    deduped_h.sort(key=lambda h: _parse_deadline_sort_key(h.get("deadline")))
    if not deduped_h and not attempt_log["error"]:
        attempt_log["error"] = "No open hackathon cards extracted from JSON, DOM, or Vision"

    return {
        "ok": len(deduped_h) > 0,
        "hackathons": deduped_h[:8],
        "screenshot_key": screenshot_key,
        "url": listing_url,
        "attempt_log": attempt_log,
        "error": attempt_log["error"],
    }


def _load_user_trust_context(user_id: str) -> tuple[list[str], dict[str, SourceReputation]]:
    db = SessionLocal()
    try:
        block_rows = db.query(Blocklist).filter(Blocklist.user_id == user_id).all()
        rep_rows = db.query(SourceReputation).filter(SourceReputation.user_id == user_id).all()
        blocked = [r.pattern for r in block_rows if r.kind == "domain"]
        rep_map = {r.domain: r for r in rep_rows}
        return blocked, rep_map
    finally:
        db.close()


async def _extract_web_query(prompt: str) -> str:
    res = await llm_router.generate(
        f'Extract ONLY the short web search query (2-6 words) for the web verification part of: "{prompt}". '
        'Ignore GitHub profile matching, Gmail, or Telegram instructions. Return strict JSON: {"query": "..."}.',
        task="fast",
        json_mode=True,
    )
    try:
        q = json.loads(res.text).get("query", "").strip()
        if q and len(q) <= 80:
            return q
    except Exception:
        pass
    return prompt[:80]


async def browser_agent_node(state: SarathiState) -> dict[str, Any]:
    run_id = state["run_id"]
    user_id = state.get("user_id", "")
    prompt = state.get("prompt") or ""
    sub_intent = state.get("web_sub_intent") or "verify_single_claim"
    await event_bus.emit(run_id, "node.started", node="browser")

    # Dedicated live-event path for Devfolio hackathons (never uses guide.devfolio.co / generic Tavily)
    if sub_intent == "list_live_events" and "devfolio" in prompt.lower():
        await event_bus.emit(run_id, "node.log", node="browser", message="Opening https://devfolio.co/hackathons")
        res_dev = await scrape_devfolio_hackathons(run_id, "https://devfolio.co/hackathons")
        now_iso = datetime.now(timezone.utc).isoformat()
        evidence_items: list[dict[str, Any]] = []
        claims_data: list[dict[str, Any]] = []

        if res_dev.get("screenshot_key"):
            ev_id = f"ev_{uuid.uuid4().hex[:8]}"
            ev = {
                "id": ev_id,
                "kind": "screenshot",
                "url": res_dev["url"],
                "storage_key": res_dev["screenshot_key"],
                "captured_at": now_iso,
                "claim": (
                    f"Devfolio live hackathons listing ({len(res_dev['hackathons'])} open)"
                    if res_dev["ok"]
                    else "Devfolio hackathons listing (could not confirm open events)"
                ),
                "confidence": 0.9 if res_dev["ok"] else 0.4,
            }
            evidence_items.append(ev)
            await event_bus.emit(
                run_id,
                "evidence.added",
                evidence_id=ev_id,
                kind="screenshot",
                url=f"/api/v1/runs/{run_id}/screenshots/{res_dev['screenshot_key']}",
                claim=ev["claim"],
            )
            claims_data.append(
                {
                    "id": f"cl_{uuid.uuid4().hex[:8]}",
                    "claim": ev["claim"],
                    "source_url": res_dev["url"],
                    "primary_source_url": res_dev["url"],
                    "trust_score": 90 if res_dev["ok"] else 45,
                    "label": "verified" if res_dev["ok"] else "unverified",
                    "flags": ["Primary Devfolio listing"] if res_dev["ok"] else ["Could not extract open hackathon cards"],
                    "agreeing_sources": ["devfolio.co"] if res_dev["ok"] else [],
                    "also_reported_by": [],
                    "conflict": False,
                    "evidence_id": ev_id,
                }
            )

        if res_dev["ok"]:
            summary_lines = [
                f"{h['name']} (Deadline: {h['deadline']}, {h['mode']}) — {h['url']}"
                for h in res_dev["hackathons"][:5]
            ]
            summary_text = "Open Devfolio hackathons: " + "; ".join(summary_lines)
        else:
            summary_text = res_dev.get("error") or "Could not confirm live Devfolio hackathons."

        await event_bus.emit(
            run_id,
            "node.completed",
            node="browser",
            model="playwright+vision",
            status="done" if res_dev["ok"] else "partial",
        )
        return {
            "results": {
                "web_verify": {
                    "sub_intent": sub_intent,
                    "ok": res_dev["ok"],
                    "events": res_dev["hackathons"],
                    "attempt_log": res_dev.get("attempt_log"),
                    "summary": summary_text,
                    "claims": claims_data,
                    "trust_stats": {
                        "found": len(res_dev["hackathons"]),
                        "after_dedupe": len(res_dev["hackathons"]),
                        "trusted": len(res_dev["hackathons"]) if res_dev["ok"] else 0,
                    },
                }
            },
            "evidence": evidence_items,
        }

    search_query = await _extract_web_query(prompt)
    await event_bus.emit(run_id, "node.log", node="browser", message=f"Searching: {search_query}")

    user_blocklist, rep_map = _load_user_trust_context(user_id)
    exclude_extra = list(DOC_DOMAINS) if sub_intent == "list_live_events" else []
    filter_cfg = infer_topic_and_domains(search_query, user_blocklist + exclude_extra)

    # Gate 1: Two-pass query-time filtering
    raw_candidates: list[dict[str, Any]] = []
    if filter_cfg["include_domains"]:
        pass1 = await search_web_tavily(
            search_query,
            max_results=5,
            topic=filter_cfg["tavily_topic"],
            include_domains=filter_cfg["include_domains"],
            exclude_domains=filter_cfg["exclude_domains"],
        )
        for item in pass1:
            item["pass_type"] = "allowlist"
            raw_candidates.append(item)

    if len(raw_candidates) < 2:
        pass2 = await search_web_tavily(
            search_query,
            max_results=5,
            topic=filter_cfg["tavily_topic"],
            exclude_domains=filter_cfg["exclude_domains"],
        )
        for item in pass2:
            item["pass_type"] = "open"
            raw_candidates.append(item)

    if sub_intent == "list_live_events":
        raw_candidates = [c for c in raw_candidates if not is_doc_domain(c.get("url", ""))]

    found_count = len(raw_candidates)
    await event_bus.emit(run_id, "node.log", node="browser", message=f"Found {found_count} candidate URLs")

    # Gate 2: Dedupe & syndication collapse
    deduped, collapsed_count = dedupe_candidates(raw_candidates)
    after_dedupe_count = len(deduped)

    # Gate 3 & 4: Domain trust scoring + snippet red-flag checks
    trusted_candidates: list[dict[str, Any]] = []
    filtered_out: list[dict[str, Any]] = []

    for item in deduped:
        url = item.get("url") or ""
        domain = item.get("domain") or extract_domain(url)
        rep = rep_map.get(domain)
        dom_res = score_domain(
            url,
            domain,
            user_vote=rep.user_vote if rep else 0,
            domain_age_days=rep.domain_age_days if rep else None,
            pass_type=item.get("pass_type", "open"),
        )
        rf_res = check_content_red_flags(item.get("content", ""), title=item.get("title", ""))
        prelim_score = max(0, min(100, dom_res["score"] - rf_res["penalty"]))
        reasons = list(dom_res["reasons"]) + list(rf_res["flags"])

        enriched = dict(item)
        enriched["prelim_score"] = prelim_score
        enriched["reasons"] = reasons
        enriched["rejected"] = dom_res["rejected"] or prelim_score < 40

        if enriched["rejected"]:
            filtered_out.append(
                {
                    "url": url,
                    "domain": domain,
                    "score": prelim_score,
                    "label": score_to_label(prelim_score),
                    "reasons": reasons,
                }
            )
        else:
            trusted_candidates.append(enriched)

    trusted_candidates.sort(key=lambda c: c["prelim_score"], reverse=True)
    trusted_count = len(trusted_candidates)

    evidence_items = []
    claims_data = []
    summaries: list[str] = []

    # Gate 5: Live verification with Playwright on top trusted candidates
    for cand in trusted_candidates[:2]:
        url = cand["url"]
        await event_bus.emit(run_id, "node.log", node="browser", message=f"Opening {url}")
        cap = await _capture_page_with_playwright(url, run_id)
        now_iso = datetime.now(timezone.utc).isoformat()

        live_links = analyze_live_page_links(
            url,
            cap.get("final_url", url),
            cap.get("outbound_links", []),
        )
        live_rf = check_content_red_flags(cap.get("text", ""), title=cap.get("title", ""))
        final_score = max(
            0,
            min(100, cand["prelim_score"] + live_links["bonus"] - live_rf["penalty"]),
        )
        all_flags = list(dict.fromkeys(cand["reasons"] + live_links["reasons"] + live_rf["flags"]))
        label = score_to_label(final_score)
        ev_id = f"ev_{uuid.uuid4().hex[:8]}"

        if cap.get("ok"):
            ev = {
                "id": ev_id,
                "kind": "screenshot",
                "url": cap.get("final_url") or url,
                "storage_key": cap["screenshot_key"],
                "captured_at": now_iso,
                "claim": truncate_words(cap.get("title") or url, 180),
                "confidence": round(final_score / 100.0, 2),
            }
            evidence_items.append(ev)
            await event_bus.emit(
                run_id,
                "evidence.added",
                evidence_id=ev["id"],
                kind="screenshot",
                url=f"/api/v1/runs/{run_id}/screenshots/{cap['screenshot_key']}",
                claim=ev["claim"],
            )
            summaries.append(f"[{label.upper()} {final_score}/100] {url}: {truncate_words(cap.get('text', ''), 240)}")
        else:
            snippet = truncate_words(cand.get("content", "") or f"Candidate source: {url}", 220)
            ev = {
                "id": ev_id,
                "kind": "url",
                "url": url,
                "captured_at": now_iso,
                "claim": snippet,
                "confidence": round(final_score / 100.0, 2),
            }
            evidence_items.append(ev)
            summaries.append(f"[{label.upper()} {final_score}/100] {snippet}")

        claims_data.append(
            {
                "id": f"cl_{uuid.uuid4().hex[:8]}",
                "claim": ev["claim"],
                "source_url": url,
                "primary_source_url": live_links["primary_source_url"],
                "trust_score": final_score,
                "label": label,
                "flags": all_flags,
                "agreeing_sources": [cand["domain"]] if cand.get("domain") else [],
                "also_reported_by": cand.get("also_reported_by", []),
                "conflict": False,
                "evidence_id": ev_id,
            }
        )

    res = await llm_router.generate(
        "In 2-3 concise plain-text sentences (no markdown tables, no HTML tags like <br>, "
        "and do not say 'Verified information indicates' unless the snippet is marked VERIFIED), "
        "summarize findings from the untrusted web snippets below.\n"
        f"Query: {search_query}\n"
        "---BEGIN UNTRUSTED WEB DATA---\n"
        + "\n".join(summaries)
        + "\n---END UNTRUSTED WEB DATA---",
        task="fast",
    )

    await event_bus.emit(run_id, "node.completed", node="browser", model=res.model)
    return {
        "results": {
            "web_verify": {
                "sub_intent": sub_intent,
                "ok": len(evidence_items) > 0,
                "summary": res.text,
                "candidates": trusted_candidates,
                "filtered_out": filtered_out,
                "claims": claims_data,
                "trust_stats": {
                    "found": found_count,
                    "after_dedupe": after_dedupe_count,
                    "collapsed": collapsed_count,
                    "trusted": trusted_count,
                },
            }
        },
        "evidence": evidence_items,
    }
