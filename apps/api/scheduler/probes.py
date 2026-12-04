import hashlib
import html
import re
from datetime import datetime, timezone

import httpx
import structlog

from db.models import Credential, Watch, WatchEvent, new_uuid
from db.session import SessionLocal
from integrations.github import check_latest_release
from integrations.gmail import (
    fetch_recent_gmail_messages,
    get_valid_google_token,
    heuristic_classify_email,
)
from integrations.telegram import send_telegram_message

logger = structlog.get_logger()

# In-memory fallback dedupe cache when Redis is unavailable locally
_DEDUPE_CACHE: dict[str, float] = {}


def normalize_text(text: str) -> str:
    return re.sub(r"\s+", " ", text or "").strip()


def fingerprint_text(text: str) -> str:
    return hashlib.sha256(normalize_text(text).encode("utf-8")).hexdigest()


def is_duplicate_alert(dedupe_key: str, redis_client=None) -> bool:
    if redis_client is not None:
        try:
            if redis_client.get(dedupe_key):
                return True
            redis_client.setex(dedupe_key, 7 * 86400, "1")
            return False
        except Exception:
            pass

    now = datetime.now(timezone.utc).timestamp()
    exp = _DEDUPE_CACHE.get(dedupe_key, 0)
    if now < exp:
        return True
    _DEDUPE_CACHE[dedupe_key] = now + 7 * 86400
    return False


async def run_cheap_probe(watch_id: str) -> bool:
    """
    Two-tier check:
    1. Cheap HTTP/API fetch + normalized text hash.
    2. Only record a WatchEvent (and trigger heavy graph/alert) if fingerprint changed.
    """
    db = SessionLocal()
    try:
        watch = db.query(Watch).filter(Watch.id == watch_id, Watch.enabled == 1).first()
        if not watch:
            return False

        new_text = ""
        if watch.kind == "web_page":
            async with httpx.AsyncClient(timeout=15.0, follow_redirects=True) as client:
                resp = await client.get(watch.target)
                resp.raise_for_status()
                # Strip tags crudely for cheap text probe
                new_text = re.sub(r"<[^>]+>", " ", resp.text)[:8000]
        elif watch.kind == "github_lib":
            rel = await check_latest_release(watch.target)
            new_text = f"{rel.get('tag') or ''}:{rel.get('published_at') or ''}"
        elif watch.kind == "inbox_rule":
            token = await get_valid_google_token(watch.user_id)
            if not token:
                return False
            msgs = await fetch_recent_gmail_messages(token, max_results=10, q="in:inbox")
            critical_msgs = [
                m for m in msgs
                if heuristic_classify_email(m["subject"], m["snippet"], m["sender"]) == "critical"
                or (watch.target and watch.target.lower() in f"{m['sender']} {m['subject']}".lower())
            ]
            new_text = "|".join(m["id"] for m in critical_msgs) or "none"
        else:
            new_text = watch.target

        fp = fingerprint_text(new_text)
        now = datetime.now(timezone.utc)
        watch.last_checked_at = now

        should_alert = (
            (watch.last_fingerprint and watch.last_fingerprint != fp)
            or (not watch.last_fingerprint and watch.kind == "inbox_rule" and new_text != "none")
        )
        if should_alert:
            dedupe_key = f"dedupe:{watch.user_id}:{hashlib.sha256(f'{watch.id}:{fp}'.encode()).hexdigest()}"
            if not is_duplicate_alert(dedupe_key):
                watch.last_fingerprint = fp
                watch.last_changed_at = now
                summary = f"Content changed for {watch.target}"
                if watch.kind == "inbox_rule" and new_text != "none":
                    latest = critical_msgs[0]
                    summary = f"New job/critical email: {latest['subject']} (from {latest['sender']})"
                    tg = (
                        db.query(Credential)
                        .filter(Credential.user_id == watch.user_id, Credential.provider == "telegram")
                        .first()
                    )
                    if tg and tg.external_id:
                        await send_telegram_message(
                            tg.external_id,
                            f"🔴 <b>New critical email</b>\n<b>{html.escape(latest['subject'])}</b>\nFrom: {html.escape(latest['sender'])}",
                        )
                db.add(
                    WatchEvent(
                        id=new_uuid(),
                        watch_id=watch.id,
                        fingerprint=fp,
                        diff_summary=summary,
                    )
                )
                db.commit()
                return True

        if not watch.last_fingerprint:
            watch.last_fingerprint = fp
        db.commit()
        return False
    except Exception as exc:
        logger.warning("watch_probe_failed", watch_id=watch_id, error=str(exc))
        return False
    finally:
        db.close()
