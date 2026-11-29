"""UTC helpers for persistence timestamps and interval comparisons."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Union

DateTimeInput = Union[datetime, str]


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def as_utc(value: DateTimeInput) -> datetime:
    """Parse a timestamp and normalize it to UTC; naive values are defined as UTC."""
    parsed = value
    if isinstance(value, str):
        parsed = datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
    if not isinstance(parsed, datetime):
        raise TypeError("O timestamp deve ser datetime ou string ISO-8601.")
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def serialize_utc(value: DateTimeInput) -> str:
    return as_utc(value).isoformat()


def deserialize_utc(value: DateTimeInput) -> datetime:
    return as_utc(value)


def elapsed_seconds(start: DateTimeInput, end: DateTimeInput) -> float:
    return (as_utc(end) - as_utc(start)).total_seconds()


def subtract_interval(value: DateTimeInput, interval: timedelta) -> datetime:
    return as_utc(value) - interval


def timestamps_equal(left: DateTimeInput, right: DateTimeInput) -> bool:
    return as_utc(left) == as_utc(right)
