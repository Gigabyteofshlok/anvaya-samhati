from datetime import datetime, time, timezone
from zoneinfo import ZoneInfo

from app.core.config import settings


def hospital_zone():
    return ZoneInfo(settings.HOSPITAL_TIMEZONE)


def utc_naive(value):
    return value.astimezone(timezone.utc).replace(tzinfo=None)


def utc_day_start(day):
    return utc_naive(datetime.combine(day, time.min, tzinfo=hospital_zone()))
