import json
import re
from typing import Any

from core.events import event_bus
from core.llm_router import llm_router
from core.memory import memory_store
from db.models import Profile
from db.session import SessionLocal
from graph.state import SarathiState
from integrations.nominatim import geocode_place
from integrations.osrm import compute_route
from integrations.tavily import search_web_tavily


def _extract_radius_km(prompt: str) -> float | None:
    m = re.search(r"(\d+(?:\.\d+)?)\s*(?:km|kms|kilometer|kilometers)\b", prompt or "", re.IGNORECASE)
    if not m:
        return None
    try:
        val = float(m.group(1))
        return max(0.5, min(val, 100.0))
    except ValueError:
        return None


async def _extract_place_query(prompt: str) -> str:
    res = await llm_router.generate(
        f'Extract ONLY the short place/POI search term (1-3 words, e.g. "hospital", "pharmacy", "railway station") from: "{prompt}". '
        'Return strict JSON: {"query": "..."}.',
        task="fast",
        json_mode=True,
    )
    try:
        q = json.loads(res.text).get("query", "").strip()
        if q and len(q) <= 40:
            return q
    except Exception:
        pass
    low = prompt.lower()
    for kw in ("hospital", "pharmacy", "medical", "bank", "atm", "school", "restaurant", "railway station", "passport office"):
        if kw in low:
            return kw
    return prompt[:40]


def _extract_location_override(prompt: str) -> str | None:
    m = re.search(
        r"\b(?:my location is|i am in|i'm in|located in|in|near|around)\s+([A-Za-z][A-Za-z\s,]{2,40}?)(?:\s+(?:and|with|within|radius|list|find|show|top)\b|[.,?!]|$)",
        prompt or "",
        re.IGNORECASE,
    )
    if not m:
        return None
    candidate = m.group(1).strip(" ,.")
    low = candidate.lower()
    if any(
        bad in low
        for bad in ("current location", "my location", "area", "town", "city", "hospital", "pharmacy", "bank", "atm", "km", "radius")
    ):
        return None
    return candidate


async def route_agent_node(state: SarathiState) -> dict[str, Any]:
    run_id = state["run_id"]
    user_id = state["user_id"]
    prompt = state.get("prompt") or "hospital"
    await event_bus.emit(run_id, "node.started", node="route")

    origin_lat: float | None = None
    origin_lng: float | None = None
    origin_label: str = "Giddalur, India"
    loc_override = _extract_location_override(prompt)

    db = SessionLocal()
    try:
        prof = db.query(Profile).filter(Profile.user_id == user_id).first()
        if loc_override:
            geo = await geocode_place(loc_override, limit=1)
            if geo:
                origin_lat, origin_lng = geo[0]["lat"], geo[0]["lng"]
                origin_label = loc_override
        if origin_lat is None and prof and prof.location_lat and prof.location_lng:
            origin_lat, origin_lng = prof.location_lat, prof.location_lng
            origin_label = prof.location_label or origin_label
        elif origin_lat is None and prof and prof.location_label:
            geo = await geocode_place(prof.location_label, limit=1)
            if geo:
                origin_lat, origin_lng = geo[0]["lat"], geo[0]["lng"]
                prof.location_lat, prof.location_lng = origin_lat, origin_lng
                origin_label = prof.location_label
                db.commit()
    finally:
        db.close()

    if origin_lat is None or origin_lng is None:
        origin_lat, origin_lng = 15.3784042, 78.9265231

    search_query = await _extract_place_query(prompt)
    requested_radius_km = _extract_radius_km(prompt)
    prefs = await memory_store.get_preferences(user_id)

    # If the user sent a radius-only follow-up like "make it 30km" or "radius 30km", reuse last_place_query
    low_prompt = prompt.lower()
    is_radius_only = requested_radius_km is not None and not any(
        kw in low_prompt
        for kw in ("hospital", "pharmacy", "medical", "bank", "atm", "school", "restaurant", "station", "office", "cafe", "hotel", "clinic")
    )
    if is_radius_only and prefs.get("last_place_query"):
        search_query = prefs["last_place_query"]

    if requested_radius_km is None and prefs.get("default_search_radius_km"):
        try:
            requested_radius_km = float(prefs["default_search_radius_km"])
        except ValueError:
            pass
    elif requested_radius_km is not None and any(w in low_prompt for w in ("always", "remember", "default")):
        await memory_store.set_preference(user_id, "default_search_radius_km", str(requested_radius_km), source="user")

    if search_query and not any(tok in search_query.lower() for tok in ("km", "radius")):
        await memory_store.set_preference(user_id, "last_place_query", search_query, source="auto")

    wants_all = "all" in low_prompt or (requested_radius_km is not None and requested_radius_km >= 20)
    place_limit = 12 if wants_all else 5
    await event_bus.emit(
        run_id,
        "node.log",
        node="route",
        message=f"Searching '{search_query}' near ({origin_lat:.4f}, {origin_lng:.4f})"
        + (f" within {requested_radius_km} km" if requested_radius_km else ""),
    )

    places = []
    web_places = []
    try:
        places = await geocode_place(
            search_query,
            limit=place_limit,
            lat=origin_lat,
            lng=origin_lng,
            radius_km=requested_radius_km,
        )
        for p in places:
            drive = await compute_route(origin_lat, origin_lng, p["lat"], p["lng"], mode="driving")
            walk = await compute_route(origin_lat, origin_lng, p["lat"], p["lng"], mode="walking")
            p["distance_km"] = drive["distance_km"]
            p["driving_min"] = drive["duration_min"]
            # OSRM demo server often returns car speed for foot; use ~5 km/h (12 min/km) if walk == drive
            walk_min = walk["duration_min"]
            if drive["distance_km"] > 0.15 and walk_min <= drive["duration_min"] * 1.2:
                walk_min = round(drive["distance_km"] * 12.0, 1)
            p["walking_min"] = walk_min
            # Default to walking for short distances (< 2 km)
            if drive["distance_km"] < 2.0:
                p["default_mode"] = "walking"
                p["duration_min"] = walk["duration_min"]
            else:
                p["default_mode"] = "driving"
                p["duration_min"] = drive["duration_min"]
    except Exception as exc:
        await event_bus.emit(run_id, "node.log", node="route", message=f"Route lookup note: {exc}")

    # If OpenStreetMap has few/no mapped POIs (common for pharmacies in smaller towns), supplement via Tavily
    if len(places) < 2:
        city = prof.location_label if prof and prof.location_label else "Giddalur, India"
        try:
            web_places = await search_web_tavily(f"{search_query} near {city}", max_results=4)
        except Exception as exc:
            await event_bus.emit(run_id, "node.log", node="route", message=f"Web lookup note: {exc}")

    await event_bus.emit(run_id, "node.completed", node="route", model="nominatim+osrm")
    return {
        "results": {
            "route_plan": {
                "query": search_query,
                "places": places,
                "web_places": web_places,
                "origin": {"lat": origin_lat, "lng": origin_lng},
            }
        }
    }
