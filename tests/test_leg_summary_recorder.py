"""Tests for LegSummarySensor recorder exclusions (issue 222)."""

from __future__ import annotations

from unittest.mock import MagicMock

from custom_components.my_rail_commute.coordinator import (
    NationalRailDataUpdateCoordinator,
)
from custom_components.my_rail_commute.sensor import LegSummarySensor


def _make_sensor():
    """Return a LegSummarySensor backed by a single-leg mock coordinator."""
    coordinator = MagicMock(spec=NationalRailDataUpdateCoordinator)
    coordinator.legs = [{"origin": "LBG", "destination": "WYT"}]
    coordinator.data = {
        "last_updated": "2026-05-19T20:28:00+00:00",
        "legs": [
            {
                "origin": "LBG",
                "origin_name": "London Bridge",
                "destination": "WYT",
                "destination_name": "Whyteleafe",
                "services_tracked": 1,
                "total_services_found": 1,
                "on_time_count": 1,
                "delayed_count": 0,
                "cancelled_count": 0,
                "nrcc_messages": ["Minor delays expected."],
                "services": [
                    {
                        "scheduled_departure": "20:40",
                        "expected_departure": "20:40",
                        "platform": "1",
                        "operator": "Southern",
                        "service_id": "svc1",
                        "status": "on_time",
                        "delay_minutes": 0,
                        "is_cancelled": False,
                        "calling_points": [],
                        "estimated_arrival": None,
                        "scheduled_arrival": None,
                        "destination": "WYT",
                    },
                ],
            }
        ],
    }

    entry = MagicMock()
    entry.entry_id = "test_entry"
    entry.data = {"commute_name": "Test Commute"}

    return LegSummarySensor(coordinator, entry, leg_index=1)


def test_leg_summary_excludes_large_attributes_from_recorder():
    """LegSummarySensor marks all_trains/all_trains_json/nrcc_messages unrecorded.

    Same rationale as CommuteSummarySensor: the full per-train payload can
    exceed the recorder's 16KB state-attribute limit for commutes with
    several tracked trains.
    """
    assert LegSummarySensor._unrecorded_attributes == frozenset(
        {"all_trains", "all_trains_json", "nrcc_messages"}
    )


def test_leg_summary_still_exposes_excluded_attributes_on_live_state():
    """Excluding attributes from the recorder must not remove them from the live state."""
    sensor = _make_sensor()

    attrs = sensor.extra_state_attributes

    assert "all_trains" in attrs
    assert "all_trains_json" in attrs
    assert attrs["nrcc_messages"] == ["Minor delays expected."]
