import datetime
import html
import json
import logging
import re
import requests
from django.utils import timezone
from .models import DailyReading

logger = logging.getLogger(__name__)


def _clean_lectionary_text(raw_html: str) -> str:
    """Decode HTML entities and strip markup tags from lectionary text."""
    if not raw_html:
        return ""
    unescaped = html.unescape(raw_html)
    no_tags = re.sub(r"<[^>]+>", " ", unescaped)
    return re.sub(r"\s+", " ", no_tags).strip()


def _get_liturgical_cycle(target_date: datetime.date) -> str:
    """Return the active Catholic Lectionary cycle for Sunday (Year B) or Weekday (Year I)."""
    if target_date.weekday() == 6:  # Sunday
        return "Year B (Sunday)"
    return "Year I (Weekday)"


def fetch_and_cache_reading(target_date: datetime.date) -> DailyReading:
    """Return cached DailyReading for target_date, or fetch from Universalis and cache it."""
    existing = DailyReading.objects.filter(date=target_date).first()
    if existing and existing.first_reading_ref != "Check Catholic Lectionary":
        return existing

    date_str = target_date.strftime("%Y%m%d")
    url = f"https://universalis.com/{date_str}/jsonpmass.js"

    headers = {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/124.0.0.0 Safari/537.36"
        ),
        "Accept": "*/*",
        "Referer": f"https://universalis.com/{date_str}/mass.htm",
    }

    try:
        response = requests.get(url, headers=headers, timeout=10)
        response.raise_for_status()

        raw_text = response.text.strip()
        start_idx = raw_text.find("{")
        end_idx = raw_text.rfind("}")
        if start_idx == -1 or end_idx == -1:
            raise ValueError(f"Unexpected response format from Universalis: {raw_text[:200]}")

        data = json.loads(raw_text[start_idx : end_idx + 1])

        liturgical_title = _clean_lectionary_text(data.get("day", "Catholic Mass Readings"))
        cycle = _get_liturgical_cycle(target_date)

        r1 = data.get("Mass_R1") or {}
        ps = data.get("Mass_Ps") or {}
        r2 = data.get("Mass_R2") or {}
        ga = data.get("Mass_G") or {}

        reading, _ = DailyReading.objects.update_or_create(
            date=target_date,
            defaults={
                "liturgical_title": liturgical_title,
                "cycle": cycle,
                "first_reading_ref": _clean_lectionary_text(r1.get("source", "")),
                "first_reading_text": _clean_lectionary_text(r1.get("text", "")),
                "psalm_ref": _clean_lectionary_text(ps.get("source", "")),
                "psalm_text": _clean_lectionary_text(ps.get("text", "")),
                "second_reading_ref": _clean_lectionary_text(r2.get("source", "")),
                "second_reading_text": _clean_lectionary_text(r2.get("text", "")),
                "gospel_ref": _clean_lectionary_text(ga.get("source", "")),
                "gospel_text": _clean_lectionary_text(ga.get("text", "")),
            },
        )
        return reading

    except Exception as exc:
        logger.error("Failed to fetch Universalis readings for %s: %s", target_date, exc)
        reading, _ = DailyReading.objects.get_or_create(
            date=target_date,
            defaults={
                "liturgical_title": "Daily Liturgy",
                "cycle": _get_liturgical_cycle(target_date),
                "first_reading_ref": "Check Catholic Lectionary",
                "first_reading_text": "Connect to the internet to load today's scripture text.",
                "psalm_ref": "Responsorial Psalm",
                "psalm_text": "",
                "second_reading_ref": "",
                "second_reading_text": "",
                "gospel_ref": "Gospel of the Day",
                "gospel_text": "",
            },
        )
        return reading


def get_scc_readings() -> dict:
    """
    Fetch and cache readings for:
    - Today (current day)
    - Upcoming Wednesday (SCC Fellowship)
    - Upcoming Thursday (Eucharistic Adoration)
    - Upcoming Sunday (Sunday Mass - Year B)
    """
    today = timezone.localdate()

    days_until_wed = (2 - today.weekday()) % 7
    upcoming_wed = today + datetime.timedelta(days=days_until_wed)

    days_until_thu = (3 - today.weekday()) % 7
    upcoming_thu = today + datetime.timedelta(days=days_until_thu)

    days_until_sunday = (6 - today.weekday()) % 7
    upcoming_sunday = today + datetime.timedelta(days=days_until_sunday)

    return {
        "today_reading": fetch_and_cache_reading(today),
        "wednesday_reading": fetch_and_cache_reading(upcoming_wed),
        "thursday_reading": fetch_and_cache_reading(upcoming_thu),
        "sunday_reading": fetch_and_cache_reading(upcoming_sunday),
    }