from typing import Any

import httpx
import structlog

from core.config import get_settings

logger = structlog.get_logger()


async def search_web_tavily(
    query: str,
    max_results: int = 5,
    *,
    topic: str = "general",
    include_domains: list[str] | None = None,
    exclude_domains: list[str] | None = None,
) -> list[dict[str, Any]]:
    settings = get_settings()
    if not settings.TAVILY_API_KEY:
        logger.info("tavily_key_missing_using_fallback", query=query)
        return [
            {
                "title": f"Search result for: {query}",
                "url": f"https://duckduckgo.com/?q={query.replace(' ', '+')}",
                "content": f"Live web verification candidate for query '{query}'. Configure TAVILY_API_KEY for rich search.",
                "score": 0.5,
            }
        ]

    payload: dict[str, Any] = {
        "api_key": settings.TAVILY_API_KEY,
        "query": query,
        "max_results": max_results,
        "include_answer": False,
        "topic": topic if topic in ("general", "news") else "general",
    }
    if include_domains:
        payload["include_domains"] = include_domains
    if exclude_domains:
        payload["exclude_domains"] = exclude_domains[:150]

    async with httpx.AsyncClient(timeout=20.0) as client:
        resp = await client.post("https://api.tavily.com/search", json=payload)
        resp.raise_for_status()
        data = resp.json()
        return data.get("results", [])
