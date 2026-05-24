"""Live web lookups for AIRU web chat."""

from __future__ import annotations

import json
import re
import urllib.parse
import urllib.request
from typing import Any, Dict, Iterable, List, Optional, Tuple

from airu.evidence import EvidenceItem, evidence_to_prompt_block
from airu.link_fetchers import USER_AGENT

GEOCODING_URL = "https://nominatim.openstreetmap.org/search"
FORECAST_URL = "https://api.open-meteo.com/v1/forecast"
DEFAULT_LIVE_LOOKUP_TIMEOUT = 8

WEATHER_KEYWORDS = (
    "날씨",
    "기온",
    "온도",
    "비 와",
    "비올",
    "비 오",
    "눈 와",
    "눈 올",
    "강수",
    "weather",
    "temperature",
    "forecast",
)
WEATHER_FOLLOWUP_KEYWORDS = (
    "지금 확인",
    "바로 확인",
    "검색해줘",
    "찾아줘",
    "실시간으로",
    "직접 확인",
)
LOCATION_STOPWORDS = {
    "오늘",
    "지금",
    "내일",
    "모레",
    "이번주",
    "주말",
    "하루",
    "현재",
    "날씨",
    "기온",
    "온도",
    "알려줘",
    "확인해줘",
    "확인",
    "어때",
    "어떄",
    "좀",
    "혹시",
    "실시간",
    "검색",
    "찾아",
    "줘",
}
WEATHER_CODE_LABELS = {
    0: "맑음",
    1: "대체로 맑음",
    2: "부분적으로 흐림",
    3: "흐림",
    45: "안개",
    48: "서리 안개",
    51: "약한 이슬비",
    53: "이슬비",
    55: "강한 이슬비",
    61: "약한 비",
    63: "비",
    65: "강한 비",
    71: "약한 눈",
    73: "눈",
    75: "강한 눈",
    80: "약한 소나기",
    81: "소나기",
    82: "강한 소나기",
    95: "뇌우",
}


def _compact(text: Any, max_len: int = 300) -> str:
    value = " ".join(str(text or "").split()).strip()
    if len(value) <= max_len:
        return value
    return value[: max(10, max_len - 3)].rstrip() + "..."


def _http_json(url: str, timeout: int) -> Dict[str, Any]:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT}, method="GET")
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _looks_like_weather_query(text: str) -> bool:
    lower = str(text or "").strip().lower()
    if any(keyword in lower for keyword in ("weather", "temperature", "forecast")):
        return True
    return any(keyword in str(text or "") for keyword in WEATHER_KEYWORDS)


def _looks_like_weather_followup(text: str) -> bool:
    sample = str(text or "")
    return any(keyword in sample for keyword in WEATHER_FOLLOWUP_KEYWORDS)


def _clean_location_candidate(raw: str) -> str:
    text = str(raw or "").strip()
    if not text:
        return ""
    text = re.sub(r"[?!.>,<~]+", " ", text)
    text = re.sub(r"\s+", " ", text).strip()
    for token in sorted(LOCATION_STOPWORDS, key=len, reverse=True):
        text = text.replace(token, " ")
    text = text.replace("의", " ").replace("은", " ").replace("는", " ").replace("가", " ").replace("이", " ")
    text = text.replace("를", " ").replace("을", " ")
    text = re.sub(r"\s+", " ", text).strip()
    parts = [part for part in text.split(" ") if part and part not in LOCATION_STOPWORDS]
    if not parts:
        return ""
    return " ".join(parts[:4]).strip()


def _extract_location_candidate(text: str) -> str:
    sample = str(text or "").strip()
    if not sample:
        return ""

    patterns = [
        r"([가-힣A-Za-z0-9\s]{1,30}?)(?:의)?\s*(?:오늘\s*)?(?:하루\s*)?(?:날씨|기온|온도)",
        r"([가-힣A-Za-z0-9\s]{1,30}?)\s*(?:날씨|기온|온도)",
    ]
    for pattern in patterns:
        match = re.search(pattern, sample)
        if match:
            candidate = _clean_location_candidate(match.group(1))
            if candidate:
                return candidate

    tokens = re.findall(r"[가-힣A-Za-z0-9]+", sample)
    for token in tokens:
        if token in LOCATION_STOPWORDS:
            continue
        if token.endswith(("시", "군", "구", "동", "읍", "면", "리")):
            return token
    return ""


def _extract_location_from_messages(message: str, history: Iterable[Dict[str, Any]] | None = None) -> str:
    direct = _extract_location_candidate(message)
    if direct:
        return direct
    for item in reversed(list(history or [])):
        if str(item.get("role", "")).strip().lower() != "user":
            continue
        candidate = _extract_location_candidate(str(item.get("content", "")))
        if candidate:
            return candidate
    return ""


def _weather_label(code: Any) -> str:
    try:
        numeric = int(code)
    except (TypeError, ValueError):
        return "알 수 없음"
    return WEATHER_CODE_LABELS.get(numeric, f"weathercode={numeric}")


def _find_hour_index(times: List[str], target_date: str) -> int:
    for idx, value in enumerate(times):
        if str(value).startswith(target_date):
            return idx
    return 0


def _geocode_location(location: str, timeout: int) -> Optional[Dict[str, Any]]:
    queries = [location]
    if re.fullmatch(r"[가-힣]{2,8}", location) and not location.endswith(("시", "군", "구", "동", "읍", "면", "리")):
        queries.append(location + "동")

    for name in queries:
        query = urllib.parse.urlencode(
            {
                "q": name,
                "format": "jsonv2",
                "limit": 5,
                "accept-language": "ko",
                "countrycodes": "kr",
            }
        )
        results = _http_json(f"{GEOCODING_URL}?{query}", timeout=timeout)
        if isinstance(results, list) and results:
            for item in results:
                if not isinstance(item, dict):
                    continue
                display_name = str(item.get("display_name") or "")
                if "대한민국" in display_name or "서울특별시" in display_name:
                    return item
            first = results[0]
            if isinstance(first, dict):
                return first
    return None


def _fetch_weather_for_location(location: str, timeout: int) -> Tuple[Optional[EvidenceItem], Optional[str]]:
    if len(location.strip()) < 2:
        return None, None

    place = _geocode_location(location, timeout)
    if not place:
        return None, f"실시간 날씨 조회를 위해 위치를 찾지 못했습니다: {location}"
    latitude = place.get("latitude")
    longitude = place.get("longitude")
    if latitude is None:
        latitude = place.get("lat")
    if longitude is None:
        longitude = place.get("lon")
    if latitude is None or longitude is None:
        return None, f"실시간 날씨 조회를 위해 좌표를 찾지 못했습니다: {location}"

    timezone = "Asia/Seoul"
    forecast_query = urllib.parse.urlencode(
        {
            "latitude": latitude,
            "longitude": longitude,
            "timezone": timezone,
            "forecast_days": 2,
            "current": "temperature_2m,precipitation,weathercode,wind_speed_10m",
            "hourly": "temperature_2m,precipitation_probability,weathercode",
            "daily": "weathercode,temperature_2m_max,temperature_2m_min,precipitation_probability_max",
        }
    )
    forecast = _http_json(f"{FORECAST_URL}?{forecast_query}", timeout=timeout)

    current = forecast.get("current") or {}
    daily = forecast.get("daily") or {}
    hourly = forecast.get("hourly") or {}
    current_time = str(current.get("time") or "")
    current_date = current_time.split("T", 1)[0] if "T" in current_time else current_time

    daily_times = list(daily.get("time") or [])
    daily_index = daily_times.index(current_date) if current_date in daily_times else 0

    daily_max = (daily.get("temperature_2m_max") or [None])[daily_index]
    daily_min = (daily.get("temperature_2m_min") or [None])[daily_index]
    daily_rain = (daily.get("precipitation_probability_max") or [None])[daily_index]
    daily_code = (daily.get("weathercode") or [None])[daily_index]

    hourly_times = list(hourly.get("time") or [])
    hour_index = _find_hour_index(hourly_times, current_date)
    hourly_rain = (hourly.get("precipitation_probability") or [None])[hour_index]

    place_name = _compact(place.get("name") or location, 80)
    display_name = _compact(place.get("display_name") or "", 180)
    admin_parts = [place.get("admin1"), place.get("admin2"), place.get("country")]
    location_label = ", ".join(_compact(item, 60) for item in admin_parts if item)
    if not location_label and display_name:
        location_label = display_name
    title = f"{place_name} 실시간 날씨"
    summary = (
        f"현재 {_compact(current.get('temperature_2m'), 20)}°C, {_weather_label(current.get('weathercode'))}. "
        f"오늘 최저 {_compact(daily_min, 20)}°C / 최고 {_compact(daily_max, 20)}°C."
    )
    snippets = [
        f"위치: {place_name}" + (f" ({location_label})" if location_label else ""),
        f"현재 날씨: {_weather_label(current.get('weathercode'))}, 기온 {_compact(current.get('temperature_2m'), 20)}°C, 풍속 {_compact(current.get('wind_speed_10m'), 20)} km/h",
        f"오늘 예보: 최저 {_compact(daily_min, 20)}°C / 최고 {_compact(daily_max, 20)}°C, 강수확률 최대 {_compact(daily_rain, 20)}%",
    ]
    if hourly_rain is not None:
        snippets.append(f"현재 시간대 강수확률: {_compact(hourly_rain, 20)}%")
    if daily_code is not None:
        snippets.append(f"오늘 상태 요약: {_weather_label(daily_code)}")

    item = EvidenceItem(
        type="weather",
        source_url=f"https://open-meteo.com/en/docs#latitude={latitude}&longitude={longitude}",
        title=title,
        summary=summary,
        snippets=snippets[:4],
        confidence=0.92,
        meta={
            "location_query": location,
            "location_name": place_name,
            "latitude": latitude,
            "longitude": longitude,
            "timezone": timezone,
            "provider": "open-meteo",
        },
    )
    return item, None


def build_live_lookup_context(
    message: str,
    history: Iterable[Dict[str, Any]] | None = None,
    timeout: int = DEFAULT_LIVE_LOOKUP_TIMEOUT,
) -> Tuple[List[Dict[str, Any]], List[str], str]:
    text = str(message or "").strip()
    history_list = list(history or [])
    recent_weather_context = any(
        _looks_like_weather_query(str(item.get("content", "")))
        for item in history_list[-6:]
        if str(item.get("role", "")).strip().lower() == "user"
    )

    if not (_looks_like_weather_query(text) or (_looks_like_weather_followup(text) and recent_weather_context)):
        return [], [], ""

    location = _extract_location_from_messages(text, history_list)
    if not location:
        return [], ["실시간 날씨 조회를 하려면 지역명이 필요합니다. 예: 잠실 날씨, 서울 날씨"], ""

    try:
        item, warning = _fetch_weather_for_location(location, timeout)
    except Exception:
        return [], [f"실시간 날씨 조회 중 오류가 발생했습니다: {location}"], ""

    warnings = [warning] if warning else []
    if not item:
        return [], warnings, ""

    block = evidence_to_prompt_block([item], max_chars=1200)
    return [item.to_dict()], warnings, block
