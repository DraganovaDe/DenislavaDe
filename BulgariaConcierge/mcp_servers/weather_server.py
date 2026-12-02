"""Open-Meteo weather MCP server for the 5 supported Bulgarian cities.

Free, no API key, global coverage (unlike the US-only NWS weather MCP).
Transport: stdio (default) or streamable HTTP:

    python mcp_servers/weather_server.py                 # stdio (spawned by the concierge)
    python mcp_servers/weather_server.py --http 8765     # http://localhost:8765/mcp
"""
from __future__ import annotations

import argparse
import datetime as dt
import os
import sys
from pathlib import Path

import time

import httpx
from mcp.server.fastmcp import FastMCP

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from concierge.config import SUPPORTED_CITIES, canonical_city  # noqa: E402

FORECAST_URL = "https://api.open-meteo.com/v1/forecast"
FORECAST_HORIZON_DAYS = 16
TZ = "Europe/Sofia"

# WMO weather interpretation codes -> text
WMO = {
    0: "clear sky", 1: "mainly clear", 2: "partly cloudy", 3: "overcast", 45: "fog", 48: "depositing rime fog",
    51: "light drizzle", 53: "moderate drizzle", 55: "dense drizzle", 56: "light freezing drizzle",
    57: "dense freezing drizzle", 61: "slight rain", 63: "moderate rain", 65: "heavy rain",
    66: "light freezing rain", 67: "heavy freezing rain", 71: "slight snow", 73: "moderate snow",
    75: "heavy snow", 77: "snow grains", 80: "slight rain showers", 81: "moderate rain showers",
    82: "violent rain showers", 85: "slight snow showers", 86: "heavy snow showers", 95: "thunderstorm",
    96: "thunderstorm with slight hail", 99: "thunderstorm with heavy hail",
}

mcp = FastMCP("bulgaria-weather", log_level="WARNING")
_CACHE: dict[tuple, tuple[float, dict]] = {}
CACHE_TTL_S = 600


def _today() -> dt.date:
    override = os.getenv("CONCIERGE_TODAY")
    return dt.date.fromisoformat(override) if override else dt.date.today()


def _resolve(city: str) -> tuple[str, dict] | dict:
    name = canonical_city(city)
    if not name:
        return {"error": f"'{city}' is not supported. Supported cities: {', '.join(SUPPORTED_CITIES)}."}
    return name, SUPPORTED_CITIES[name]


class WeatherAPIError(RuntimeError):
    pass


def _get(params: dict) -> dict:
    """GET with a 10-minute cache and retry/backoff on 429/5xx (Open-Meteo rate-limits shared IPs)."""
    key = tuple(sorted(params.items()))
    hit = _CACHE.get(key)
    if hit and time.time() - hit[0] < CACHE_TTL_S:
        return hit[1]
    last = None
    with httpx.Client(timeout=20) as client:
        for attempt in range(4):
            try:
                r = client.get(FORECAST_URL, params=params)
                if r.status_code == 429 or r.status_code >= 500:
                    last = f"HTTP {r.status_code}"
                    time.sleep(1.5 * (2 ** attempt))
                    continue
                r.raise_for_status()
                data = r.json()
                _CACHE[key] = (time.time(), data)
                return data
            except httpx.HTTPError as exc:
                last = str(exc)
                time.sleep(1.5 * (2 ** attempt))
    raise WeatherAPIError(f"Open-Meteo unavailable after retries ({last})")


@mcp.tool()
def list_supported_cities() -> dict:
    """List the cities this weather server covers, with their coordinates."""
    return {c: {"lat": m["lat"], "lon": m["lon"]} for c, m in SUPPORTED_CITIES.items()}


@mcp.tool()
def get_current_weather(city: str) -> dict:
    """Current weather for one of: Sofia, Plovdiv, Stara Zagora, Burgas, Varna (live data from Open-Meteo)."""
    res = _resolve(city)
    if isinstance(res, dict):
        return res
    name, m = res
    try:
        data = _get({
        "latitude": m["lat"], "longitude": m["lon"], "timezone": TZ,
        "current": "temperature_2m,apparent_temperature,relative_humidity_2m,precipitation,weather_code,wind_speed_10m",
        })
    except WeatherAPIError as exc:
        return {"city": name, "error": str(exc)}
    cur = data["current"]
    return {
        "city": name, "source": "open-meteo", "observed_at": cur["time"],
        "temperature_c": cur["temperature_2m"], "feels_like_c": cur["apparent_temperature"],
        "humidity_pct": cur["relative_humidity_2m"], "precipitation_mm": cur["precipitation"],
        "wind_kmh": cur["wind_speed_10m"], "conditions": WMO.get(cur["weather_code"], f"code {cur['weather_code']}"),
    }


@mcp.tool()
def get_forecast(city: str, start_date: str | None = None, days: int = 3) -> dict:
    """Daily forecast (max/min C, rain probability, conditions) for a supported city.

    start_date: ISO date (YYYY-MM-DD), defaults to today. days: 1-16.
    Open-Meteo only forecasts 16 days ahead; for dates further out the result says so
    (do NOT invent weather for those dates).
    """
    res = _resolve(city)
    if isinstance(res, dict):
        return res
    name, m = res
    today = _today()
    try:
        start = dt.date.fromisoformat(start_date) if start_date else today
    except ValueError:
        return {"error": f"start_date must be YYYY-MM-DD, got '{start_date}'"}
    days = max(1, min(int(days), FORECAST_HORIZON_DAYS))
    horizon = today + dt.timedelta(days=FORECAST_HORIZON_DAYS - 1)
    if start < today:
        return {"city": name, "available": False, "reason": f"{start} is in the past; only forecasts are provided."}
    if start > horizon:
        return {"city": name, "available": False,
                "reason": f"{start} is beyond the {FORECAST_HORIZON_DAYS}-day forecast horizon (last forecast day {horizon}). "
                          "No forecast exists yet; check again closer to the date."}
    end = min(start + dt.timedelta(days=days - 1), horizon)
    try:
        data = _get({
        "latitude": m["lat"], "longitude": m["lon"], "timezone": TZ,
        "start_date": start.isoformat(), "end_date": end.isoformat(),
        "daily": "temperature_2m_max,temperature_2m_min,precipitation_probability_max,weather_code",
        })
    except WeatherAPIError as exc:
        return {"city": name, "available": False, "error": str(exc)}
    d = data["daily"]
    out = [
        {"date": d["time"][i], "max_c": d["temperature_2m_max"][i], "min_c": d["temperature_2m_min"][i],
         "rain_probability_pct": d["precipitation_probability_max"][i],
         "conditions": WMO.get(d["weather_code"][i], f"code {d['weather_code'][i]}")}
        for i in range(len(d["time"]))
    ]
    return {"city": name, "source": "open-meteo", "available": True, "daily": out}


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--http", type=int, metavar="PORT", help="serve streamable HTTP on this port instead of stdio")
    a = ap.parse_args()
    if a.http:
        mcp.settings.port = a.http
        mcp.run(transport="streamable-http")
    else:
        mcp.run(transport="stdio")
