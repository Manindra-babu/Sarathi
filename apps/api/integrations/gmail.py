from datetime import datetime, timedelta, timezone
from typing import Any

import httpx

from core.config import get_settings
from core.security import decrypt_secret, encrypt_secret
from db.models import Credential
from db.session import SessionLocal

DEFAULT_BULK_SENDERS = ("naukri.com", "indeed.com", "linkedin.com", "noreply@medium.com", "digest@")
DEFAULT_CRITICAL_KEYWORDS = (
    "offer letter",
    "interview",
    "shortlisted",
    "hackathon",
    "last date",
    "deadline",
    "assessment",
    "onboarding",
    "selected",
    "rejected",
    "payment due",
)


def is_known_bulk_sender(sender: str, extra_blocklist: list[str] | None = None) -> bool:
    low = (sender or "").lower()
    patterns = list(DEFAULT_BULK_SENDERS) + (extra_blocklist or [])
    return any(p.lower() in low for p in patterns)


def heuristic_classify_email(subject: str, snippet: str, sender: str) -> str:
    if is_known_bulk_sender(sender):
        return "bulk"
    text = f"{subject} {snippet}".lower()
    if any(k in text for k in DEFAULT_CRITICAL_KEYWORDS):
        return "critical"
    if any(k in text for k in ("unsubscribe", "newsletter", "sale", "promo", "% off")):
        return "bulk"
    return "normal"


async def get_valid_google_token(user_id: str) -> str | None:
    """Return a valid Google access token, refreshing with refresh_token if expired."""
    db = SessionLocal()
    try:
        cred = (
            db.query(Credential)
            .filter(Credential.user_id == user_id, Credential.provider == "google")
            .first()
        )
        if not cred:
            return None
        access = decrypt_secret(cred.access_token_enc)
        refresh = decrypt_secret(cred.refresh_token_enc)
        now = datetime.now(timezone.utc)
        exp = cred.expires_at
        if exp and exp.tzinfo is None:
            exp = exp.replace(tzinfo=timezone.utc)

        if access and (not exp or exp > now + timedelta(minutes=2)):
            return access

        if not refresh:
            return access

        settings = get_settings()
        async with httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.post(
                "https://oauth2.googleapis.com/token",
                data={
                    "client_id": settings.GOOGLE_CLIENT_ID,
                    "client_secret": settings.GOOGLE_CLIENT_SECRET,
                    "refresh_token": refresh,
                    "grant_type": "refresh_token",
                },
            )
            if resp.status_code != 200:
                return access
            tokens = resp.json()
            new_access = tokens.get("access_token")
            if new_access:
                cred.access_token_enc = encrypt_secret(new_access)
                if tokens.get("expires_in"):
                    cred.expires_at = now + timedelta(seconds=int(tokens["expires_in"]))
                cred.status = "connected"
                db.commit()
                return new_access
        return access
    finally:
        db.close()


async def fetch_recent_gmail_messages(access_token: str, max_results: int = 15, q: str = "in:inbox") -> list[dict[str, Any]]:
    headers = {"Authorization": f"Bearer {access_token}"}
    async with httpx.AsyncClient(timeout=20.0, headers=headers) as client:
        list_resp = await client.get(
            "https://gmail.googleapis.com/gmail/v1/users/me/messages",
            params={"maxResults": max_results, "q": q},
        )
        list_resp.raise_for_status()
        msg_refs = list_resp.json().get("messages", [])

        messages = []
        for ref in msg_refs:
            msg_resp = await client.get(
                f"https://gmail.googleapis.com/gmail/v1/users/me/messages/{ref['id']}",
                params={"format": "metadata", "metadataHeaders": ["From", "Subject", "Date"]},
            )
            if msg_resp.status_code != 200:
                continue
            m = msg_resp.json()
            hdrs = {h["name"].lower(): h["value"] for h in m.get("payload", {}).get("headers", [])}
            messages.append(
                {
                    "id": m["id"],
                    "sender": hdrs.get("from", ""),
                    "subject": hdrs.get("subject", "(no subject)"),
                    "date": hdrs.get("date", ""),
                    "snippet": m.get("snippet", ""),
                }
            )
        return messages


async def apply_gmail_label(access_token: str, message_id: str, label_name: str = "Sarathi/Handled") -> bool:
    headers = {"Authorization": f"Bearer {access_token}"}
    async with httpx.AsyncClient(timeout=15.0, headers=headers) as client:
        labels_resp = await client.get("https://gmail.googleapis.com/gmail/v1/users/me/labels")
        if labels_resp.status_code != 200:
            return False
        labels = labels_resp.json().get("labels", [])
        label_id = next((l["id"] for l in labels if l["name"] == label_name), None)
        if not label_id:
            create_resp = await client.post(
                "https://gmail.googleapis.com/gmail/v1/users/me/labels",
                json={"name": label_name, "labelListVisibility": "labelShow", "messageListVisibility": "show"},
            )
            if create_resp.status_code not in (200, 201):
                return False
            label_id = create_resp.json()["id"]

        mod_resp = await client.post(
            f"https://gmail.googleapis.com/gmail/v1/users/me/messages/{message_id}/modify",
            json={"addLabelIds": [label_id]},
        )
        return mod_resp.status_code == 200


async def archive_and_block_gmail_messages(access_token: str, message_ids: list[str]) -> int:
    """Remove INBOX label and apply Sarathi/Blocked label to matched messages."""
    if not message_ids:
        return 0
    headers = {"Authorization": f"Bearer {access_token}"}
    moved = 0
    async with httpx.AsyncClient(timeout=15.0, headers=headers) as client:
        labels_resp = await client.get("https://gmail.googleapis.com/gmail/v1/users/me/labels")
        label_id = None
        if labels_resp.status_code == 200:
            labels = labels_resp.json().get("labels", [])
            label_id = next((l["id"] for l in labels if l["name"] == "Sarathi/Blocked"), None)
            if not label_id:
                cr = await client.post(
                    "https://gmail.googleapis.com/gmail/v1/users/me/labels",
                    json={"name": "Sarathi/Blocked", "labelListVisibility": "labelShow", "messageListVisibility": "show"},
                )
                if cr.status_code in (200, 201):
                    label_id = cr.json()["id"]
        for mid in message_ids[:20]:
            body: dict[str, Any] = {"removeLabelIds": ["INBOX"]}
            if label_id:
                body["addLabelIds"] = [label_id]
            r = await client.post(f"https://gmail.googleapis.com/gmail/v1/users/me/messages/{mid}/modify", json=body)
            if r.status_code == 200:
                moved += 1
    return moved
