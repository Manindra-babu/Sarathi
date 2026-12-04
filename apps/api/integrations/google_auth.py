from datetime import datetime, timedelta, timezone

import httpx
import structlog
from sqlalchemy.orm import Session

from core.config import get_settings
from core.security import decrypt_secret, encrypt_secret
from db.models import Credential

logger = structlog.get_logger()


async def get_valid_google_token(
    db: Session,
    user_id: str,
    *,
    force_refresh: bool = False,
) -> str | None:
    """
    Return a valid Google OAuth access token, refreshing it via refresh_token if expired
    or if force_refresh=True. Marks credential status='expired' if refresh fails.
    """
    cred = (
        db.query(Credential)
        .filter(Credential.user_id == user_id, Credential.provider == "google")
        .first()
    )
    if not cred or not cred.access_token_enc:
        return None

    now = datetime.now(timezone.utc)
    expires_at = cred.expires_at
    if expires_at is not None and expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=timezone.utc)

    is_expired = expires_at is None or expires_at <= now + timedelta(seconds=60)
    if not force_refresh and not is_expired:
        return decrypt_secret(cred.access_token_enc)

    if not cred.refresh_token_enc:
        if force_refresh:
            cred.status = "expired"
            db.commit()
            raise RuntimeError("Google connection expired. Reconnect Google in Connect -> Gmail to continue.")
        return decrypt_secret(cred.access_token_enc)

    refresh_token = decrypt_secret(cred.refresh_token_enc)
    settings = get_settings()
    if not settings.GOOGLE_CLIENT_ID or not settings.GOOGLE_CLIENT_SECRET:
        return decrypt_secret(cred.access_token_enc)

    async with httpx.AsyncClient(timeout=15.0) as client:
        resp = await client.post(
            "https://oauth2.googleapis.com/token",
            data={
                "client_id": settings.GOOGLE_CLIENT_ID,
                "client_secret": settings.GOOGLE_CLIENT_SECRET,
                "refresh_token": refresh_token,
                "grant_type": "refresh_token",
            },
        )
        if resp.status_code != 200:
            logger.warning("google_token_refresh_failed", status=resp.status_code, body=resp.text[:200])
            cred.status = "expired"
            db.commit()
            raise RuntimeError("Google connection expired. Reconnect Google in Connect -> Gmail to continue.")
        tokens = resp.json()

    new_access = tokens.get("access_token")
    if not new_access:
        cred.status = "expired"
        db.commit()
        raise RuntimeError("Google token refresh returned no access_token.")

    cred.access_token_enc = encrypt_secret(new_access)
    cred.expires_at = now + timedelta(seconds=int(tokens.get("expires_in", 3600)))
    cred.status = "connected"
    db.commit()
    return new_access
