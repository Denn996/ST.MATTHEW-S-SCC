import datetime
import html
import logging
import re
import xml.etree.ElementTree as ET
import requests
from django.utils import timezone
from .models import DailyReading

logger = logging.getLogger(__name__)


def _clean_text(raw_html: str) -> str:
    """Decode HTML entities and strip markup tags."""
    if not raw_html:
        return ""
    unescaped = html.unescape(raw_html)
    no_tags = re.sub(r"<[^>]+>", " ", unescaped)
    return re.sub(r"\s+", " ", no_tags).strip()


def _get_liturgical_cycle(target_date: datetime.date) -> str:
    if target_date.weekday() == 6:
        return "Year B (Sunday)"
    return "Year I (Weekday)"


def _parse_usccb_description(desc_html: str) -> dict:
    """Extract Reading 1, Psalm, Reading 2, and Gospel from USCCB RSS HTML description."""
    sections = re.split(r"<h4[^>]*>", desc_html, flags=re.IGNORECASE)
    parsed = {
        "r1_ref": "", "r1_text": "",
        "ps_ref": "", "ps_text": "",
        "r2_ref": "", "r2_text": "",
        "gospel_ref": "", "gospel_text": "",
    }

    for section in sections:
        if "</h4>" not in section.lower():
            continue
        header_raw, body_raw = re.split(r"</h4>", section, maxsplit=1, flags=re.IGNORECASE)
        header = _clean_text(header_raw)
        body = _clean_text(body_raw)

        # USCCB headers look like: "Reading 1, Isaiah 2:1-5" or "Gospel, Matthew 24:37-44"
        parts = [p.strip() for p in header.split(",", 1)]
        label = parts[0].lower()
        ref = parts[1] if len(parts) > 1 else header

        if "reading 1" in label or "reading i" in label:
            parsed["r1_ref"] = ref
            parsed["r1_text"] = body
        elif "psalm" in label:
            parsed["ps_ref"] = ref
            parsed["ps_text"] = body
        elif "reading 2" in label or "reading ii" in label:
            parsed["r2_ref"] = ref
            parsed["r2_text"] = body
        elif "gospel" in label:
            parsed["gospel_ref"] = ref
            parsed["gospel_text"] = body

    return parsed


def fetch_and_cache_reading(target_date: datetime.date) -> DailyReading:
    """Return cached DailyReading for target_date, or fetch from USCCB RSS and cache it."""
    existing = DailyReading.objects.filter(date=target_date).first()
    if existing and existing.first_reading_ref not in ("", "Check Catholic Lectionary"):
        return existing

    # USCCB RSS URL format: https://bible.usccb.org/readings/120226.rss (MMDDYY)
    date_slug = target_date.strftime("%m%d%y")
    url = f"https://bible.usccb.org/readings/{date_slug}.rss"
    headers = {"User-Agent": "Mozilla/5.0"}

    try:
        response = requests.get(url, headers=headers, timeout=10)
        response.raise_for_status()

        root = ET.fromstring(response.content)
        item = root.find("./channel/item")
        if item is None:
            raise ValueError("No <item> found in USCCB RSS feed")

        title = _clean_text(item.findtext("title", default="Daily Liturgy"))
        description = item.findtext("description", default="")
        parsed = _parse_usccb_description(description)

        if not parsed["r1_ref"] and not parsed["gospel_ref"]:
            raise ValueError("USCCB RSS item contained no recognizable scripture sections")

        reading, _ = DailyReading.objects.update_or_create(
            date=target_date,
            defaults={
                "liturgical_title": title,
                "cycle": _get_liturgical_cycle(target_date),
                "first_reading_ref": parsed["r1_ref"],
                "first_reading_text": parsed["r1_text"],
                "psalm_ref": parsed["ps_ref"],
                "psalm_text": parsed["ps_text"],
                "second_reading_ref": parsed["r2_ref"],
                "second_reading_text": parsed["r2_text"],
                "gospel_ref": parsed["gospel_ref"],
                "gospel_text": parsed["gospel_text"],
            },
        )
        return reading

    except Exception as exc:
        logger.error("Failed to fetch USCCB readings for %s: %s", target_date, exc)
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