"""T2/B4: Time-of-day (IST) and optional live weather meal suggestions."""

from __future__ import annotations

from datetime import datetime
from typing import Any

import httpx

from app.config import get_settings
from app.domain.rules import get_time_of_day_context, normalize_city


async def get_contextual_suggestions(city: str, *, now_ist: datetime | None = None) -> dict[str, Any]:
    norm_city = normalize_city(city)
    tod = get_time_of_day_context(now_ist)
    weather: dict[str, Any] = {
        "available": False,
        "condition": None,
        "temp_c": None,
        "source": "time_of_day_fallback",
    }

    api_key = get_settings().openweather_api_key.strip()
    if api_key:
        try:
            async with httpx.AsyncClient(timeout=4.0) as client:
                resp = await client.get(
                    "https://api.openweathermap.org/data/2.5/weather",
                    params={"q": f"{norm_city},IN", "appid": api_key, "units": "metric"},
                )
                if resp.status_code == 200:
                    data = resp.json()
                    cond = (data.get("weather") or [{}])[0].get("main", "Clear")
                    temp = data.get("main", {}).get("temp")
                    weather = {
                        "available": True,
                        "condition": cond,
                        "temp_c": round(float(temp), 1) if temp is not None else None,
                        "source": "openweathermap",
                    }
                    if cond.lower() in {"rain", "drizzle", "thunderstorm"}:
                        tod["suggested_cuisines"] = "Street Food, North Indian, Chinese"
                        tod["note"] = f"Rainy in {norm_city} — warm comfort food pairs great right now."
                    elif temp is not None and float(temp) >= 32:
                        tod["suggested_cuisines"] = "Healthy, Desserts, South Indian"
                        tod["note"] = f"Warm ({weather['temp_c']} C) in {norm_city} — lighter bowls and chilled desserts fit well."
        except Exception:
            pass

    return {
        "city": norm_city,
        "time_context": tod,
        "weather": weather,
    }
