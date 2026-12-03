"""Config-driven Live Information Provider Registry (Weather, Air Quality, Currency, World Time, News/Search)."""

from __future__ import annotations

import asyncio
import os
import re
import time
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any
from zoneinfo import ZoneInfo

import httpx

from app.config import get_settings


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


@dataclass
class ProviderConfig:
    name: str
    enabled: bool = True
    timeout_seconds: float = 6.0
    max_retries: int = 1
    cache_ttl_seconds: float = 120.0
    rate_limit_cooldown_seconds: float = 30.0
    required_env_key: str | None = None


@dataclass
class LiveInfoResult:
    """Standardized TOOL RESULT CONTRACT for all live-information providers."""

    success: bool
    data: dict[str, Any] = field(default_factory=dict)
    summary: str = ""
    error: str | None = None
    source: str = ""
    timestamp: str = field(default_factory=_utc_now_iso)
    verified: bool = False


class LiveInfoRegistry:
    """Config-driven registry with per-provider timeouts, retries, caching, and rate-limit cooldowns."""

    def __init__(self) -> None:
        self.configs: dict[str, ProviderConfig] = {
            "open_meteo": ProviderConfig("open_meteo", timeout_seconds=7.0, max_retries=1, cache_ttl_seconds=300.0),
            "frankfurter": ProviderConfig("frankfurter", timeout_seconds=6.0, max_retries=1, cache_ttl_seconds=600.0),
            "worldtime": ProviderConfig("worldtime", timeout_seconds=4.0, max_retries=0, cache_ttl_seconds=30.0),
            "news_search": ProviderConfig("news_search", timeout_seconds=7.0, max_retries=1, cache_ttl_seconds=180.0),
            "google_maps": ProviderConfig(
                "google_maps",
                enabled=bool(os.getenv("GOOGLE_MAPS_API_KEY")),
                required_env_key="GOOGLE_MAPS_API_KEY",
            ),
            "api_sports": ProviderConfig(
                "api_sports",
                enabled=bool(os.getenv("API_SPORTS_KEY")),
                required_env_key="API_SPORTS_KEY",
            ),
            "market_data": ProviderConfig(
                "market_data",
                enabled=bool(os.getenv("FINNHUB_API_KEY") or os.getenv("ALPHA_VANTAGE_API_KEY")),
                required_env_key="FINNHUB_API_KEY / ALPHA_VANTAGE_API_KEY",
            ),
        }
        self._cache: dict[str, tuple[float, LiveInfoResult]] = {}
        self._cooldowns: dict[str, float] = {}

    def _get_cached(self, key: str, ttl: float) -> LiveInfoResult | None:
        hit = self._cache.get(key)
        if hit and (time.monotonic() - hit[0]) < ttl:
            return hit[1]
        return None

    def _set_cached(self, key: str, result: LiveInfoResult) -> None:
        if len(self._cache) > 200:
            self._cache.clear()
        self._cache[key] = (time.monotonic(), result)

    async def _fetch_json(self, provider_name: str, url: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
        cfg = self.configs[provider_name]
        if time.monotonic() < self._cooldowns.get(provider_name, 0.0):
            raise RuntimeError(f"Provider '{provider_name}' is in rate-limit cooldown.")
        last_exc: Exception | None = None
        for attempt in range(cfg.max_retries + 1):
            try:
                async with httpx.AsyncClient(timeout=cfg.timeout_seconds, follow_redirects=True) as client:
                    resp = await client.get(url, params=params, headers={"User-Agent": "BABLOO-AI/1.0"})
                    if resp.status_code == 429:
                        self._cooldowns[provider_name] = time.monotonic() + cfg.rate_limit_cooldown_seconds
                        raise RuntimeError(f"{provider_name} returned HTTP 429 (rate limited).")
                    resp.raise_for_status()
                    return resp.json()
            except Exception as exc:
                last_exc = exc
                if attempt < cfg.max_retries:
                    await asyncio.sleep(0.25)
        assert last_exc is not None
        raise last_exc

    async def get_weather(self, location: str, *, include_tomorrow: bool = False) -> LiveInfoResult:
        loc = location.strip()
        if not loc:
            return LiveInfoResult(
                success=False,
                error="Missing location. Please specify a city name (e.g., 'weather in Chennai').",
                source="open-meteo.com",
                verified=False,
            )
        cache_key = f"weather:{loc.lower()}:{include_tomorrow}"
        cfg = self.configs["open_meteo"]
        if cached := self._get_cached(cache_key, cfg.cache_ttl_seconds):
            return cached

        try:
            geo = await self._fetch_json(
                "open_meteo",
                "https://geocoding-api.open-meteo.com/v1/search",
                {"name": loc, "count": 1, "language": "en", "format": "json"},
            )
            results = geo.get("results") or []
            if not results:
                return LiveInfoResult(
                    success=False,
                    error=f"Location '{loc}' could not be geocoded via Open-Meteo.",
                    source="geocoding-api.open-meteo.com",
                    verified=False,
                )
            place = results[0]
            lat, lon = place["latitude"], place["longitude"]
            place_label = ", ".join(p for p in [place.get("name"), place.get("admin1"), place.get("country")] if p)

            forecast, aqi = await asyncio.gather(
                self._fetch_json(
                    "open_meteo",
                    "https://api.open-meteo.com/v1/forecast",
                    {
                        "latitude": lat,
                        "longitude": lon,
                        "current": "temperature_2m,apparent_temperature,relative_humidity_2m,wind_speed_10m,precipitation,weather_code",
                        "hourly": "temperature_2m,precipitation_probability",
                        "daily": "temperature_2m_max,temperature_2m_min,precipitation_probability_max",
                        "forecast_days": 7,
                        "timezone": "auto",
                    },
                ),
                self._fetch_json(
                    "open_meteo",
                    "https://air-quality-api.open-meteo.com/v1/air-quality",
                    {"latitude": lat, "longitude": lon, "current": "us_aqi,pm2_5,pm10"},
                ),
                return_exceptions=True,
            )
            if isinstance(forecast, Exception):
                raise forecast

            cur = forecast.get("current") or {}
            daily = forecast.get("daily") or {}
            hourly = forecast.get("hourly") or {}
            aqi_cur = aqi.get("current", {}) if isinstance(aqi, dict) else {}

            temp = cur.get("temperature_2m")
            feels = cur.get("apparent_temperature")
            hum = cur.get("relative_humidity_2m")
            wind = cur.get("wind_speed_10m")
            precip = cur.get("precipitation")
            rain_prob_today = (daily.get("precipitation_probability_max") or [None])[0]
            tomorrow_max = (daily.get("temperature_2m_max") or [None, None])[1] if len(daily.get("temperature_2m_max") or []) > 1 else None
            tomorrow_min = (daily.get("temperature_2m_min") or [None, None])[1] if len(daily.get("temperature_2m_min") or []) > 1 else None
            tomorrow_rain = (daily.get("precipitation_probability_max") or [None, None])[1] if len(daily.get("precipitation_probability_max") or []) > 1 else None

            parts = [
                f"Weather in {place_label}: {temp}°C (feels like {feels}°C), humidity {hum}%, "
                f"wind {wind} km/h, precipitation {precip} mm, rain probability {rain_prob_today}%."
            ]
            if aqi_cur:
                parts.append(
                    f"Air Quality: US AQI {aqi_cur.get('us_aqi')}, PM2.5 {aqi_cur.get('pm2_5')} µg/m³, PM10 {aqi_cur.get('pm10')} µg/m³."
                )
            if include_tomorrow and tomorrow_max is not None:
                parts.append(
                    f"Tomorrow: {tomorrow_min}°C to {tomorrow_max}°C, max rain probability {tomorrow_rain}%."
                )

            res = LiveInfoResult(
                success=True,
                data={
                    "location": place_label,
                    "latitude": lat,
                    "longitude": lon,
                    "current": cur,
                    "daily": daily,
                    "hourly_count": len(hourly.get("time") or []),
                    "air_quality": aqi_cur,
                },
                summary=" ".join(parts),
                source="open-meteo.com",
                timestamp=_utc_now_iso(),
                verified=True,
            )
            self._set_cached(cache_key, res)
            return res
        except Exception as exc:
            return LiveInfoResult(
                success=False,
                error=f"Open-Meteo weather lookup failed: {exc}",
                source="open-meteo.com",
                verified=False,
            )

    async def convert_currency(self, amount: float, from_ccy: str, to_ccy: str) -> LiveInfoResult:
        src_c = from_ccy.strip().upper()
        dst_c = to_ccy.strip().upper()
        if src_c == dst_c:
            return LiveInfoResult(
                success=True,
                data={"amount": amount, "from": src_c, "to": dst_c, "converted": amount, "date": datetime.now(timezone.utc).date().isoformat()},
                summary=f"{amount} {src_c} = {amount} {dst_c}",
                source="frankfurter.app",
                verified=True,
            )
        cache_key = f"fx:{amount}:{src_c}:{dst_c}"
        if cached := self._get_cached(cache_key, self.configs["frankfurter"].cache_ttl_seconds):
            return cached
        try:
            data = await self._fetch_json(
                "frankfurter",
                "https://api.frankfurter.dev/v1/latest",
                {"amount": amount, "from": src_c, "to": dst_c},
            )
            rates = data.get("rates") or {}
            converted = rates.get(dst_c)
            rate_date = data.get("date")
            if converted is None:
                return LiveInfoResult(
                    success=False,
                    error=f"Frankfurter did not return a rate for {src_c} -> {dst_c}.",
                    source="api.frankfurter.app",
                    verified=False,
                )
            res = LiveInfoResult(
                success=True,
                data={"amount": amount, "from": src_c, "to": dst_c, "converted": converted, "date": rate_date},
                summary=f"{amount} {src_c} = {converted} {dst_c} (ECB rate date: {rate_date}).",
                source="api.frankfurter.app",
                timestamp=_utc_now_iso(),
                verified=True,
            )
            self._set_cached(cache_key, res)
            return res
        except Exception as exc:
            return LiveInfoResult(
                success=False,
                error=f"Frankfurter currency lookup failed: {exc}",
                source="api.frankfurter.app",
                verified=False,
            )

    async def get_world_time(self, timezone_or_city: str) -> LiveInfoResult:
        tz_map = {
            "india": "Asia/Kolkata",
            "chennai": "Asia/Kolkata",
            "mumbai": "Asia/Kolkata",
            "delhi": "Asia/Kolkata",
            "bengaluru": "Asia/Kolkata",
            "bangalore": "Asia/Kolkata",
            "ist": "Asia/Kolkata",
            "london": "Europe/London",
            "uk": "Europe/London",
            "utc": "UTC",
            "new york": "America/New_York",
            "est": "America/New_York",
            "los angeles": "America/Los_Angeles",
            "pst": "America/Los_Angeles",
            "tokyo": "Asia/Tokyo",
            "japan": "Asia/Tokyo",
            "singapore": "Asia/Singapore",
            "dubai": "Asia/Dubai",
            "sydney": "Australia/Sydney",
        }
        raw = timezone_or_city.strip()
        tz_name = tz_map.get(raw.lower(), raw)
        if "/" not in tz_name and tz_name != "UTC":
            return LiveInfoResult(
                success=False,
                error=f"Unknown city or timezone '{raw}'. Try a major city or IANA timezone (e.g., 'Europe/Paris').",
                source="worldtime",
                verified=False,
            )

        try:
            data = await self._fetch_json("worldtime", f"https://worldtimeapi.org/api/timezone/{tz_name}")
            dt_str = data.get("datetime", "")
            abbr = data.get("abbreviation", "")
            return LiveInfoResult(
                success=True,
                data={"timezone": tz_name, "datetime": dt_str, "abbreviation": abbr},
                summary=f"Current time in {tz_name}: {dt_str} ({abbr}).",
                source="worldtimeapi.org",
                timestamp=_utc_now_iso(),
                verified=True,
            )
        except Exception:
            # Reliable local IANA / UTC-offset fallback
            try:
                now_dt = datetime.now(ZoneInfo(tz_name))
                formatted = now_dt.strftime("%Y-%m-%d %H:%M:%S %Z")
                return LiveInfoResult(
                    success=True,
                    data={"timezone": tz_name, "datetime": now_dt.isoformat(), "abbreviation": now_dt.tzname()},
                    summary=f"Current time in {tz_name}: {formatted}.",
                    source="local_zoneinfo_fallback",
                    timestamp=_utc_now_iso(),
                    verified=True,
                )
            except Exception as exc:
                offset_hours_map = {
                    "UTC": 0.0,
                    "Asia/Kolkata": 5.5,
                    "Europe/London": 0.0,
                    "America/New_York": -5.0,
                    "America/Los_Angeles": -8.0,
                    "Asia/Tokyo": 9.0,
                    "Asia/Singapore": 8.0,
                    "Asia/Dubai": 4.0,
                    "Australia/Sydney": 11.0,
                }
                if tz_name in offset_hours_map:
                    from datetime import timedelta

                    hrs = offset_hours_map[tz_name]
                    tz_obj = timezone(timedelta(hours=hrs))
                    now_dt = datetime.now(tz_obj)
                    formatted = now_dt.strftime("%Y-%m-%d %H:%M:%S %Z")
                    return LiveInfoResult(
                        success=True,
                        data={"timezone": tz_name, "datetime": now_dt.isoformat(), "abbreviation": now_dt.tzname()},
                        summary=f"Current time in {tz_name}: {formatted}.",
                        source="local_offset_fallback",
                        timestamp=_utc_now_iso(),
                        verified=True,
                    )
                return LiveInfoResult(
                    success=False,
                    error=f"Invalid timezone '{timezone_or_city}': {exc}",
                    source="local_zoneinfo_fallback",
                    verified=False,
                )

    async def search_web_or_news(self, query: str, *, news_mode: bool = False) -> LiveInfoResult:
        q = query.strip()
        if not q:
            return LiveInfoResult(success=False, error="Empty search query.", source="news_search", verified=False)
        cache_key = f"search:{news_mode}:{q.lower()}"
        if cached := self._get_cached(cache_key, self.configs["news_search"].cache_ttl_seconds):
            return cached

        # 1. Google News RSS for news queries (real headlines, links, and pubDates without requiring extra API key)
        if news_mode:
            try:
                async with httpx.AsyncClient(timeout=self.configs["news_search"].timeout_seconds) as client:
                    resp = await client.get(
                        "https://news.google.com/rss/search",
                        params={"q": q, "hl": "en-IN", "gl": "IN", "ceid": "IN:en"},
                        headers={"User-Agent": "BABLOO-AI/1.0"},
                    )
                    resp.raise_for_status()
                root = ET.fromstring(resp.text)
                items = []
                for item in root.findall("./channel/item")[:5]:
                    title = (item.findtext("title") or "").strip()
                    link = (item.findtext("link") or "").strip()
                    pub = (item.findtext("pubDate") or "").strip()
                    if title:
                        items.append({"title": title, "url": link, "published_at": pub})
                if items:
                    lines = [f"- {it['title']} ({it['published_at']}) [{it['url']}]" for it in items]
                    res = LiveInfoResult(
                        success=True,
                        data={"items": items, "query": q},
                        summary=f"Latest news for '{q}':\n" + "\n".join(lines),
                        source="news.google.com/rss",
                        timestamp=_utc_now_iso(),
                        verified=True,
                    )
                    self._set_cached(cache_key, res)
                    return res
            except Exception as exc:
                # Fall through to Gemini grounding / DuckDuckGo
                _ = exc

        # 2. Gemini Google Search Grounding (if enabled & not in cooldown)
        from app.core.providers import get_llm_router

        settings = get_settings()
        router = get_llm_router()
        if settings.gemini_enabled and settings.gemini_api_key and time.monotonic() >= router.gemini_cooldown_until:
            try:
                from google import genai
                from google.genai import types

                def _run_grounded() -> tuple[str, list[dict[str, str]]]:
                    client = genai.Client(api_key=settings.gemini_api_key)
                    resp = client.models.generate_content(
                        model=settings.gemini_text_model,
                        contents=q,
                        config=types.GenerateContentConfig(
                            tools=[types.Tool(google_search=types.GoogleSearch())],
                            temperature=0.2,
                        ),
                    )
                    cites: list[dict[str, str]] = []
                    cand = resp.candidates[0] if resp.candidates else None
                    gm = getattr(cand, "grounding_metadata", None) if cand else None
                    for ch in getattr(gm, "grounding_chunks", []) or []:
                        web = getattr(ch, "web", None)
                        if web and getattr(web, "uri", None):
                            cites.append({"title": str(getattr(web, "title", "") or web.uri), "url": str(web.uri)})
                    return (resp.text or "").strip(), cites[:5]

                text, cites = await asyncio.wait_for(asyncio.to_thread(_run_grounded), timeout=15.0)
                if text:
                    res = LiveInfoResult(
                        success=True,
                        data={"query": q, "citations": cites},
                        summary=text,
                        source="gemini_google_search",
                        timestamp=_utc_now_iso(),
                        verified=True,
                    )
                    self._set_cached(cache_key, res)
                    return res
            except Exception as exc:
                from app.core.gemini_brain import classify_gemini_exception

                router._record_gemini_failure(classify_gemini_exception(exc))

        # 3. Brave Search API if key configured
        brave_key = os.getenv("BRAVE_SEARCH_API_KEY", "").strip()
        if brave_key:
            try:
                async with httpx.AsyncClient(timeout=self.configs["news_search"].timeout_seconds) as client:
                    resp = await client.get(
                        "https://api.search.brave.com/res/v1/web/search",
                        params={"q": q, "count": 5},
                        headers={"X-Subscription-Token": brave_key, "Accept": "application/json"},
                    )
                    resp.raise_for_status()
                    web_results = (resp.json().get("web") or {}).get("results") or []
                    items = [
                        {"title": r.get("title", ""), "url": r.get("url", ""), "snippet": r.get("description", "")}
                        for r in web_results[:5]
                    ]
                    if items:
                        summary = "\n".join(f"- {i['title']}: {i['snippet']} ({i['url']})" for i in items)
                        res = LiveInfoResult(
                            success=True,
                            data={"items": items, "query": q},
                            summary=summary,
                            source="api.search.brave.com",
                            timestamp=_utc_now_iso(),
                            verified=True,
                        )
                        self._set_cached(cache_key, res)
                        return res
            except Exception:
                pass

        # 4. DuckDuckGo Instant Answer fallback (free, no key)
        try:
            data = await self._fetch_json(
                "news_search",
                "https://api.duckduckgo.com/",
                {"q": q, "format": "json", "no_html": "1", "skip_disambig": "1"},
            )
            abstract = (data.get("AbstractText") or "").strip()
            url = (data.get("AbstractURL") or "").strip()
            topics = [
                t.get("Text", "").strip()
                for t in (data.get("RelatedTopics") or [])[:4]
                if isinstance(t, dict) and t.get("Text")
            ]
            combined = "\n".join([p for p in [abstract, *topics] if p]).strip()
            if combined:
                res = LiveInfoResult(
                    success=True,
                    data={"query": q, "url": url, "topics": topics},
                    summary=combined + (f"\nSource: {url}" if url else ""),
                    source="api.duckduckgo.com",
                    timestamp=_utc_now_iso(),
                    verified=True,
                )
                self._set_cached(cache_key, res)
                return res
        except Exception as exc:
            return LiveInfoResult(
                success=False,
                error=f"Web search failed: {exc}",
                source="web_search",
                verified=False,
            )

        return LiveInfoResult(
            success=False,
            error=f"No live search results found for '{q}'.",
            source="web_search",
            verified=False,
        )


_LIVE_REGISTRY: LiveInfoRegistry | None = None


def get_live_info_registry() -> LiveInfoRegistry:
    global _LIVE_REGISTRY
    if _LIVE_REGISTRY is None:
        _LIVE_REGISTRY = LiveInfoRegistry()
    return _LIVE_REGISTRY
