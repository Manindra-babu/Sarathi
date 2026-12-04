import asyncio
import math
import re
import time
from datetime import datetime
from typing import Any
from zoneinfo import ZoneInfo

import httpx
import structlog

from core.config import get_settings

logger = structlog.get_logger()

_last_request_ts = 0.0
_lock = asyncio.Lock()

# In-memory TTL cache for geocode results (Redis-compatible fallback)
_GEO_CACHE: dict[str, tuple[float, list[dict[str, Any]]]] = {}

_ROAD_REF_RE = re.compile(r"^(?:NH|SH|MDR|AH|NH-)\s*\d+[A-Z]?$", re.I)
_NON_BANK_TYPES = {"highway", "road", "motorway", "trunk", "primary", "secondary", "tertiary", "residential", "track", "path"}


async def _polite_wait() -> None:
    global _last_request_ts
    async with _lock:
        elapsed = time.time() - _last_request_ts
        if elapsed < 1.05:
            await asyncio.sleep(1.05 - elapsed)
        _last_request_ts = time.time()


def _haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


def is_valid_bank_result(name: str, osm_type: str = "", osm_class: str = "") -> bool:
    """Reject highways, road refs like NH544D, or non-bank amenities when searching for banks."""
    clean = (name or "").strip()
    if not clean or _ROAD_REF_RE.match(clean):
        return False
    if osm_class == "highway" or osm_type in _NON_BANK_TYPES:
        return False
    return True


def compute_open_now(opening_hours: str | None, tz_name: str = "Asia/Kolkata") -> bool | None:
    """Compute open_now if simple HH:MM-HH:MM hours exist; otherwise return None (never guess)."""
    if not opening_hours:
        return None
    m = re.search(r"(\d{1,2}):(\d{2})\s*-\s*(\d{1,2}):(\d{2})", opening_hours)
    if not m:
        return None
    try:
        now = datetime.now(ZoneInfo(tz_name))
        start_mins = int(m.group(1)) * 60 + int(m.group(2))
        end_mins = int(m.group(3)) * 60 + int(m.group(4))
        cur_mins = now.hour * 60 + now.minute
        return start_mins <= cur_mins <= end_mins
    except Exception:
        return None


async def geocode_place(
    query: str,
    limit: int = 5,
    lat: float | None = None,
    lng: float | None = None,
    tz_name: str = "Asia/Kolkata",
    radius_km: float | None = None,
) -> list[dict[str, Any]]:
    cache_key = f"{query.lower()}:{limit}:{round(lat or 0, 3)}:{round(lng or 0, 3)}:{radius_km if radius_km is not None else 'auto'}"
    cached = _GEO_CACHE.get(cache_key)
    if cached and time.time() < cached[0]:
        return cached[1]

    settings = get_settings()
    ua = settings.NOMINATIM_USER_AGENT
    if "example.com" in ua:
        ua = "SarathiCharioteer/0.1 (+https://localhost)"

    is_bank_query = "bank" in (query or "").lower()
    fetch_limit = max(limit * 6, 30) if (lat is not None and lng is not None) else limit
    if radius_km is not None:
        radii_km = [float(radius_km)]
    else:
        radii_km = [1.0, 3.0, 5.0, 15.0] if (is_bank_query and lat is not None and lng is not None) else [35.0]
    collected: list[dict[str, Any]] = []
    seen_coords: set[tuple[float, float]] = set()
    used_radius_km = radii_km[0]

    for step_radius_km in radii_km:
        used_radius_km = step_radius_km
        delta = step_radius_km / 111.0
        params: dict[str, Any] = {
            "q": "bank" if is_bank_query else query,
            "format": "jsonv2",
            "limit": fetch_limit,
            "addressdetails": 1,
            "extratags": 1,
        }
        if lat is not None and lng is not None:
            params["viewbox"] = f"{lng - delta},{lat + delta},{lng + delta},{lat - delta}"
            params["bounded"] = 1

        await _polite_wait()
        try:
            async with httpx.AsyncClient(timeout=10.0, headers={"User-Agent": ua}) as client:
                resp = await client.get("https://nominatim.openstreetmap.org/search", params=params)
                resp.raise_for_status()
                items = resp.json()
                for item in items:
                    raw_name = item.get("name") or item.get("display_name", "").split(",")[0].strip()
                    osm_type = item.get("type", "")
                    osm_class = item.get("class", "")
                    if is_bank_query and not is_valid_bank_result(raw_name, osm_type, osm_class):
                        continue
                    ilat, ilng = float(item["lat"]), float(item["lon"])
                    key = (round(ilat, 4), round(ilng, 4))
                    if key in seen_coords:
                        continue
                    seen_coords.add(key)
                    addr = item.get("address", {})
                    branch = ", ".join(
                        p for p in [addr.get("road"), addr.get("suburb") or addr.get("town") or addr.get("city")] if p
                    )
                    extratags = item.get("extratags") or {}
                    hours = extratags.get("opening_hours") or "hours not found"
                    open_now = compute_open_now(None if hours == "hours not found" else hours, tz_name=tz_name)
                    collected.append(
                        {
                            "name": raw_name or item.get("display_name", query),
                            "branch": branch or item.get("display_name", ""),
                            "lat": ilat,
                            "lng": ilng,
                            "type": osm_type or "place",
                            "opening_hours": hours,
                            "open_now": open_now,
                            "radius_km": step_radius_km,
                            "map_url": f"https://www.openstreetmap.org/?mlat={ilat}&mlon={ilng}#map=17/{ilat}/{ilng}",
                        }
                    )
        except Exception as exc:
            logger.warning("nominatim_failed", error=str(exc), radius_km=step_radius_km)

        if len(collected) >= max(limit, 5):
            break

    if collected:
        if lat is not None and lng is not None:
            if radius_km is not None:
                collected = [r for r in collected if _haversine_km(lat, lng, r["lat"], r["lng"]) <= radius_km]
            collected.sort(key=lambda r: _haversine_km(lat, lng, r["lat"], r["lng"]))
        out = collected[:limit]
        for r in out:
            r["search_radius_km"] = used_radius_km
        _GEO_CACHE[cache_key] = (time.time() + 3600, out)
        return out

    return []
