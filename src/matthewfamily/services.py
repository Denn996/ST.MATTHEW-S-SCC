import datetime
from django.utils import timezone
from .models import DailyReading


def _get_liturgical_cycle(target_date: datetime.date) -> str:
    """Return the active Catholic Lectionary cycle for Sunday (Year B) or Weekday (Year I)."""
    if target_date.weekday() == 6:  # Sunday
        return "Year B (Sunday)"
    return "Year I (Weekday)"


def fetch_and_cache_reading(target_date: datetime.date) -> DailyReading:
    """
    Return cached DailyReading or a fast placeholder record that the
    frontend hydrates directly via Universalis JSONP in the browser.
    """
    reading, _ = DailyReading.objects.get_or_create(
        date=target_date,
        defaults={
            "liturgical_title": "Daily Liturgy",
            "cycle": _get_liturgical_cycle(target_date),
            "first_reading_ref": "Check Catholic Lectionary",
            "first_reading_text": "",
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
    Return DailyReading records for:
    - Today
    - Upcoming Wednesday (SCC Fellowship)
    - Upcoming Thursday (Eucharistic Adoration)
    - Upcoming Sunday (Sunday Mass - Year B)
    """
    today = timezone.localdate()

    upcoming_wed = today + datetime.timedelta(days=(2 - today.weekday()) % 7)
    upcoming_thu = today + datetime.timedelta(days=(3 - today.weekday()) % 7)
    upcoming_sunday = today + datetime.timedelta(days=(6 - today.weekday()) % 7)

    return {
        "today_reading": fetch_and_cache_reading(today),
        "wednesday_reading": fetch_and_cache_reading(upcoming_wed),
        "thursday_reading": fetch_and_cache_reading(upcoming_thu),
        "sunday_reading": fetch_and_cache_reading(upcoming_sunday),
    }