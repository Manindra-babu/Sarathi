import json
from typing import Any

import structlog

from core.config import get_settings
from core.events import event_bus
from db.models import ConversationMemory, UserMemory, new_uuid, utcnow
from db.session import SessionLocal

logger = structlog.get_logger()

SHORT_TERM_TTL_SECONDS = 86400  # 24 hours
PREF_TTL_SECONDS = 604800  # 7 days
MAX_CACHED_TURNS = 20


class MemoryStore:
    """
    Two-tier agent memory backed by Redis (fast, TTL-managed) with automatic
    SQLite/Postgres fallback so local dev and PaaS deployments both work reliably.
    """

    def __init__(self) -> None:
        self._redis: Any = None
        self._redis_enabled: bool = False

    async def init_redis(self) -> bool:
        settings = get_settings()
        redis_url = (settings.REDIS_URL or "").strip()
        if not redis_url:
            self._redis = None
            self._redis_enabled = False
            return False
        try:
            import redis.asyncio as aioredis

            client = aioredis.from_url(
                redis_url,
                decode_responses=True,
                socket_connect_timeout=1.5,
                socket_timeout=1.5,
            )
            await client.ping()
            self._redis = client
            self._redis_enabled = True
            event_bus.set_redis(client)
            logger.info("redis_connected", url=redis_url.split("@")[-1])
            return True
        except Exception as exc:
            self._redis = None
            self._redis_enabled = False
            logger.warning("redis_unavailable_using_db_fallback", error=str(exc))
            return False

    async def close_redis(self) -> None:
        if self._redis is not None:
            try:
                await self._redis.aclose()
            except Exception:
                pass
            self._redis = None
            self._redis_enabled = False

    def set_redis_client(self, client: Any) -> None:
        """Allow injecting a Redis client (used in tests)."""
        self._redis = client
        self._redis_enabled = client is not None

    @staticmethod
    def _turns_key(user_id: str, channel: str) -> str:
        return f"sarathi:mem:{user_id}:{channel}"

    @staticmethod
    def _prefs_key(user_id: str) -> str:
        return f"sarathi:prefs:{user_id}"

    async def append_turn(
        self,
        user_id: str,
        channel: str,
        role: str,
        content: str,
        metadata: dict[str, Any] | None = None,
    ) -> None:
        if not user_id or not content:
            return
        meta_json = json.dumps(metadata) if metadata else None
        payload = json.dumps({"role": role, "content": content, "metadata": metadata or {}})

        # 1. Always persist to DB (durable fallback & source of truth)
        db = SessionLocal()
        try:
            db.add(
                ConversationMemory(
                    id=new_uuid(),
                    user_id=user_id,
                    channel=channel,
                    role=role,
                    content=content,
                    metadata_json=meta_json,
                )
            )
            db.commit()
        except Exception as exc:
            logger.warning("db_memory_write_failed", error=str(exc))
        finally:
            db.close()

        # 2. Push to Redis list if available
        if self._redis is not None:
            key = self._turns_key(user_id, channel)
            try:
                await self._redis.rpush(key, payload)
                await self._redis.ltrim(key, -MAX_CACHED_TURNS, -1)
                await self._redis.expire(key, SHORT_TERM_TTL_SECONDS)
            except Exception as exc:
                logger.warning("redis_memory_write_failed", error=str(exc))

    async def get_recent_turns(
        self,
        user_id: str,
        channel: str = "web",
        limit: int = 8,
    ) -> list[dict[str, Any]]:
        if not user_id:
            return []

        # 1. Try Redis first
        if self._redis is not None:
            key = self._turns_key(user_id, channel)
            try:
                raw_items = await self._redis.lrange(key, -limit, -1)
                if raw_items:
                    turns: list[dict[str, Any]] = []
                    for item in raw_items:
                        try:
                            turns.append(json.loads(item))
                        except Exception:
                            continue
                    if turns:
                        return turns
            except Exception as exc:
                logger.warning("redis_memory_read_failed", error=str(exc))

        # 2. Fallback to DB
        db = SessionLocal()
        try:
            rows = (
                db.query(ConversationMemory)
                .filter(ConversationMemory.user_id == user_id, ConversationMemory.channel == channel)
                .order_by(ConversationMemory.created_at.desc())
                .limit(limit)
                .all()
            )
            turns = []
            for row in reversed(rows):
                meta = {}
                if row.metadata_json:
                    try:
                        meta = json.loads(row.metadata_json)
                    except Exception:
                        meta = {}
                turns.append({"role": row.role, "content": row.content, "metadata": meta})
        finally:
            db.close()

        # Warm Redis cache if available
        if turns and self._redis is not None:
            key = self._turns_key(user_id, channel)
            try:
                await self._redis.delete(key)
                await self._redis.rpush(key, *[json.dumps(t) for t in turns])
                await self._redis.expire(key, SHORT_TERM_TTL_SECONDS)
            except Exception:
                pass

        return turns

    async def set_preference(self, user_id: str, key: str, value: str, source: str = "auto") -> None:
        if not user_id or not key:
            return
        db = SessionLocal()
        try:
            row = db.query(UserMemory).filter(UserMemory.user_id == user_id, UserMemory.key == key).first()
            if row:
                row.value = value
                row.source = source
                row.updated_at = utcnow()
            else:
                db.add(
                    UserMemory(
                        id=new_uuid(),
                        user_id=user_id,
                        key=key,
                        value=value,
                        source=source,
                    )
                )
            db.commit()
        except Exception as exc:
            logger.warning("db_pref_write_failed", error=str(exc))
        finally:
            db.close()

        if self._redis is not None:
            rkey = self._prefs_key(user_id)
            try:
                await self._redis.hset(rkey, key, value)
                await self._redis.expire(rkey, PREF_TTL_SECONDS)
            except Exception as exc:
                logger.warning("redis_pref_write_failed", error=str(exc))

    async def get_preferences(self, user_id: str) -> dict[str, str]:
        if not user_id:
            return {}

        if self._redis is not None:
            rkey = self._prefs_key(user_id)
            try:
                cached = await self._redis.hgetall(rkey)
                if cached:
                    return dict(cached)
            except Exception as exc:
                logger.warning("redis_pref_read_failed", error=str(exc))

        db = SessionLocal()
        try:
            rows = db.query(UserMemory).filter(UserMemory.user_id == user_id).all()
            prefs = {r.key: r.value for r in rows}
        finally:
            db.close()

        if prefs and self._redis is not None:
            rkey = self._prefs_key(user_id)
            try:
                await self._redis.hset(rkey, mapping=prefs)
                await self._redis.expire(rkey, PREF_TTL_SECONDS)
            except Exception:
                pass

        return prefs


memory_store = MemoryStore()


def channel_for_trigger(trigger: str | None) -> str:
    return "telegram" if trigger == "webhook" else "web"


def format_memory_context(turns: list[dict[str, Any]], prefs: dict[str, str]) -> str:
    parts: list[str] = []
    if prefs:
        pref_str = ", ".join(f"{k}={v}" for k, v in list(prefs.items())[:8])
        parts.append(f"Saved user preferences: {pref_str}")
    if turns:
        lines = []
        for t in turns[-6:]:
            role = "User" if t.get("role") == "user" else "Sarathi"
            lines.append(f"{role}: {(t.get('content') or '')[:180]}")
        parts.append("Recent conversation:\n" + "\n".join(lines))
    return "\n".join(parts)
