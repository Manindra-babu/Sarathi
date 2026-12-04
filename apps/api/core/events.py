import asyncio
import json
from collections import defaultdict
from datetime import datetime, timezone
from typing import AsyncGenerator

import structlog

logger = structlog.get_logger()


class EventBus:
    """In-memory + optional Redis pub/sub event bus for SSE run streaming."""

    def __init__(self) -> None:
        self._subscribers: dict[str, list[asyncio.Queue[dict]]] = defaultdict(list)
        self._history: dict[str, list[dict]] = defaultdict(list)
        self._redis = None

    def set_redis(self, redis_client) -> None:
        self._redis = redis_client

    async def emit(self, run_id: str, event_type: str, **data) -> dict:
        event = {
            "type": event_type,
            "ts": datetime.now(timezone.utc).isoformat(),
            **data,
        }
        self._history[run_id].append(event)
        if len(self._history[run_id]) > 200:
            self._history[run_id] = self._history[run_id][-200:]

        for queue in list(self._subscribers.get(run_id, [])):
            await queue.put(event)

        if self._redis is not None:
            try:
                await self._redis.publish(f"stream:run:{run_id}", json.dumps(event))
            except Exception as exc:
                logger.warning("redis_publish_failed", error=str(exc))

        return event

    async def subscribe(self, run_id: str) -> AsyncGenerator[dict, None]:
        queue: asyncio.Queue[dict] = asyncio.Queue()
        self._subscribers[run_id].append(queue)
        try:
            # Replay recent events so late-joining clients see current state
            for past in list(self._history.get(run_id, [])):
                yield past
            while True:
                event = await queue.get()
                yield event
                if event.get("type") in ("run.completed", "run.cancelled"):
                    break
        finally:
            if queue in self._subscribers.get(run_id, []):
                self._subscribers[run_id].remove(queue)


event_bus = EventBus()
