"""Leave-by times: the latest moment to leave and still catch a train."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
import re
from typing import Any, Final

from homeassistant.const import (
    ATTR_UNIT_OF_MEASUREMENT,
    STATE_UNAVAILABLE,
    STATE_UNKNOWN,
    UnitOfTime,
)
from homeassistant.core import State
from homeassistant.util.unit_conversion import DurationConverter

from .const import TRAVEL_SOURCE_FIXED, TRAVEL_SOURCE_LIVE

_TIME_RE: Final = re.compile(r"^(\d{1,2}):(\d{2})$")


@dataclass(frozen=True)
class LeaveBy:
    """The result of working out when to leave for one train."""

    leave_by: datetime
    departure: datetime
    # False when the board gave no usable estimate (for example "Delayed"),
    # so the scheduled time was used instead
    departure_confirmed: bool
    travel_minutes: float
    travel_source: str
    buffer_minutes: int


def anchor_time(now: datetime, hhmm: str | None) -> datetime | None:
    """Turn a bare "HH:MM" into the nearest matching moment around ``now``.

    Board times carry no date, so a time more than 12 hours away is taken to
    be on the other side of midnight (23:50 seen at 00:10 is yesterday, 00:05
    seen at 23:55 is tomorrow).
    """
    if not isinstance(hhmm, str):
        return None
    match = _TIME_RE.match(hhmm)
    if not match or int(match.group(1)) > 23 or int(match.group(2)) > 59:
        return None
    candidate = now.replace(
        hour=int(match.group(1)),
        minute=int(match.group(2)),
        second=0,
        microsecond=0,
    )
    diff = (candidate - now).total_seconds()
    if diff < -12 * 3600:
        candidate += timedelta(days=1)
    elif diff > 12 * 3600:
        candidate -= timedelta(days=1)
    return candidate


def travel_minutes_from_state(state: State | None) -> float | None:
    """Read a travel-time sensor (Waze, Google, HERE ...) as minutes.

    Returns None when the sensor is missing, unknown, unavailable, not a
    number or in a unit that is not a duration, so the caller can fall back
    to the fixed time.
    """
    if state is None or state.state in (STATE_UNKNOWN, STATE_UNAVAILABLE, ""):
        return None
    try:
        value = float(state.state)
    except (TypeError, ValueError):
        return None
    if value < 0 or value != value:  # negative, or NaN
        return None
    # Travel-time integrations report minutes; honour an explicit other unit
    unit = state.attributes.get(ATTR_UNIT_OF_MEASUREMENT) or UnitOfTime.MINUTES
    if unit == UnitOfTime.MINUTES:
        return value
    if unit not in DurationConverter.VALID_UNITS:
        return None
    return DurationConverter.convert(value, unit, UnitOfTime.MINUTES)


def compute_leave_by(
    now: datetime,
    scheduled: str | None,
    expected: str | None,
    *,
    fixed_minutes: int,
    buffer_minutes: int,
    live_minutes: float | None = None,
) -> LeaveBy | None:
    """Work out when to leave to catch a train.

    ``leave_by = departure - travel - buffer``. The departure is the expected
    time if the board gave one, else the scheduled time. A live travel time,
    when there is one, replaces the fixed walking time.

    Returns None when neither time can be read.
    """
    expected_dt = anchor_time(now, expected)
    scheduled_dt = anchor_time(now, scheduled)
    departure = expected_dt or scheduled_dt
    if departure is None:
        return None

    if live_minutes is not None:
        travel, source = live_minutes, TRAVEL_SOURCE_LIVE
    else:
        travel, source = float(fixed_minutes), TRAVEL_SOURCE_FIXED

    return LeaveBy(
        leave_by=departure - timedelta(minutes=travel + buffer_minutes),
        departure=departure,
        departure_confirmed=expected_dt is not None,
        travel_minutes=round(travel, 1),
        travel_source=source,
        buffer_minutes=buffer_minutes,
    )


def leave_by_attributes(
    result: LeaveBy, now: datetime, service: dict[str, Any]
) -> dict[str, Any]:
    """Describe a leave-by result for a sensor's attributes."""
    return {
        "departure_time": result.departure.strftime("%H:%M"),
        "scheduled_departure": service.get("scheduled_departure"),
        "delay_minutes": service.get("delay_minutes", 0),
        "departure_confirmed": result.departure_confirmed,
        "travel_minutes": result.travel_minutes,
        "travel_time_source": result.travel_source,
        "buffer_minutes": result.buffer_minutes,
        "minutes_until_leave": round((result.leave_by - now).total_seconds() / 60),
        "leave_by_passed": result.leave_by < now,
        "platform": service.get("platform"),
        "service_id": service.get("service_id"),
    }
