from datetime import datetime, timedelta, timezone
from typing import Any

import httpx


async def create_calendar_event(access_token: str, payload: dict[str, Any]) -> dict[str, Any]:
    """
    Create a Google Calendar event with default reminders (1 day, 2 hours, 15 minutes).
    If no access_token is provided (e.g. demo/offline mode), returns a simulated event record.
    """
    title = payload.get("title", "Sarathi Reminder")
    start_iso = payload.get("start_iso")
    end_iso = payload.get("end_iso")
    tz = payload.get("timezone", "Asia/Kolkata")
    description = payload.get("description", "")

    if not start_iso:
        start_dt = datetime.now(timezone.utc) + timedelta(days=1)
        start_iso = start_dt.isoformat()
        end_iso = (start_dt + timedelta(hours=1)).isoformat()
    elif not end_iso:
        end_iso = start_iso

    event_body = {
        "summary": title,
        "description": description,
        "start": {"dateTime": start_iso, "timeZone": tz},
        "end": {"dateTime": end_iso, "timeZone": tz},
        "reminders": {
            "useDefault": False,
            "overrides": [
                {"method": "popup", "minutes": 1440},  # 1 day
                {"method": "popup", "minutes": 120},   # 2 hours
                {"method": "popup", "minutes": 15},    # 15 minutes
            ],
        },
    }

    if not access_token:
        return {"id": f"sim_evt_{abs(hash(title)) % 100000}", "status": "simulated", "summary": title}

    async with httpx.AsyncClient(timeout=15.0) as client:
        resp = await client.post(
            "https://www.googleapis.com/calendar/v3/calendars/primary/events",
            headers={"Authorization": f"Bearer {access_token}"},
            json=event_body,
        )
        resp.raise_for_status()
        return resp.json()
