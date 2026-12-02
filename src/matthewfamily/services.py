import datetime
import logging
import requests
from django.utils import timezone
from .models import DailyReading

logger = logging.getLogger(__name__)


def _get_liturgical_cycle(target_date: datetime.date) -> str:
    if target_date.weekday() == 6:
        return "Year B (Sunday)"
    return "Year I (Weekday)"


def fetch_and_cache_reading(target_date: datetime.date) -> DailyReading:
    """Return cached DailyReading for target_date, or fetch from open JSON API and cache it."""
    existing = DailyReading.objects.filter(date=target_date).first()
    if existing and existing.first_reading_ref not in ("", "Check Catholic Lectionary"):
        return existing

    url = (
        f"https://cpbjr.github.io/catholic-readings-api/readings/"
        f"{target_date.strftime('%Y')}/{target_date.strftime('%m-%d')}.json"
    )

    try:
        response = requests.get(url, timeout=10)
        response.raise_for_status()
        data = response.json()

        readings = data.get("readings", {})
        liturgical_title = data.get("title") or data.get("season") or "Daily Liturgy"

        reading, _ = DailyReading.objects.update_or_create(
            date=target_date,
            defaults={
                "liturgical_title": liturgical_title,
                "cycle": _get_liturgical_cycle(target_date),
                "first_reading_ref": readings.get("first_reading", ""),
                "first_reading_text": readings.get("first_reading_text", ""),
                "psalm_ref": readings.get("psalm", ""),
                "psalm_text": readings.get("psalm_text", ""),
                "second_reading_ref": readings.get("second_reading", ""),
                "second_reading_text": readings.get("second_reading_text", ""),
                "gospel_ref": readings.get("gospel", ""),
                "gospel_text": readings.get("gospel_text", ""),
            },
        )
        return reading

    except Exception as exc:
        logger.error("Failed to fetch readings for %s: %s", target_date, exc)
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