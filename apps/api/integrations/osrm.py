from typing import Any, Literal

import httpx

from core.config import get_settings

_PROFILE_MAP = {
    "driving": "driving",
    "drive": "driving",
    "walking": "foot",
    "walk": "foot",
    "cycling": "bike",
    "cycle": "bike",
}


async def compute_route(
    from_lat: float,
    from_lng: float,
    to_lat: float,
    to_lng: float,
    mode: Literal["driving", "walking", "cycling", "drive", "walk", "cycle"] = "driving",
) -> dict[str, Any]:
    settings = get_settings()
    profile = _PROFILE_MAP.get(mode, "driving")
    url = f"{settings.OSRM_BASE_URL}/route/v1/{profile}/{from_lng},{from_lat};{to_lng},{to_lat}"
    async with httpx.AsyncClient(timeout=15.0) as client:
        resp = await client.get(
            url,
            params={"overview": "full", "geometries": "geojson"},
        )
        resp.raise_for_status()
        data = resp.json()

    routes = data.get("routes", [])
    if not routes:
        return {"distance_km": 0.0, "duration_min": 0.0, "geometry": None}

    route = routes[0]
    return {
        "distance_km": round(route["distance"] / 1000.0, 2),
        "duration_min": round(route["duration"] / 60.0, 1),
        "geometry": route.get("geometry"),
    }
