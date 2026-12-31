"""Tests for the number of coaches."""

from __future__ import annotations

from datetime import datetime
from unittest.mock import patch

from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util
import pytest

from custom_components.my_rail_commute.api import NationalRailAPI
from custom_components.my_rail_commute.favourites import build_favourite_states

from .conftest import load_json_fixture

_TEST_TIME = datetime(2024, 1, 15, 8, 0, 0, tzinfo=dt_util.UTC)


@pytest.fixture(name="api")
def api_fixture(aiohttp_session) -> NationalRailAPI:
    return NationalRailAPI("test_api_key", aiohttp_session)


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ({"length": 8}, 8),
        ({"length": "12"}, 12),
        ({}, None),
        ({"length": 0}, None),
        ({"length": None}, None),
        ({"length": ""}, None),
        ({"length": "unknown"}, None),
    ],
)
async def test_parse_coach_count(api, raw, expected) -> None:
    service = api._parse_service({"std": "08:35", "etd": "On time", **raw})

    assert service is not None
    assert service["coach_count"] == expected


async def test_bus_has_no_coach_count(api) -> None:
    service = api._parse_service(
        {"std": "08:35", "etd": "On time", "length": 8}, service_type="bus"
    )

    assert service["coach_count"] is None


@pytest.mark.parametrize(("length", "expected"), [(8, 8), (0, None)])
async def test_coach_count_reaches_the_sensors(
    hass: HomeAssistant, mock_config_entry, mock_api_client, api, length, expected
) -> None:
    board = load_json_fixture("departure_board_on_time.json")
    raw_service = board["GetStationBoardResult"]["trainServices"]["service"][0]
    raw_service["length"] = length
    mock_api_client.get_departure_board.return_value = api._parse_departure_board(
        board, "RDG"
    )

    with patch(
        "custom_components.my_rail_commute.coordinator.dt_util.now",
        return_value=_TEST_TIME,
    ):
        mock_config_entry.add_to_hass(hass)
        await hass.config_entries.async_setup(mock_config_entry.entry_id)
        await hass.async_block_till_done()

    for entity_id in ("sensor.test_commute_train_1", "sensor.test_commute_next_train"):
        attributes = hass.states.get(entity_id).attributes
        assert "coach_count" in attributes
        assert attributes["coach_count"] == expected

    summary = hass.states.get("sensor.test_commute_summary")
    assert summary.attributes["all_trains"][0]["coach_count"] == expected


def test_favourite_carries_coach_count() -> None:
    service = {"scheduled_departure": "08:15", "coach_count": 10}

    favourites, persist, _ = build_favourite_states(
        ["08:15"], [service], None, 8 * 60, 60
    )

    assert favourites[0]["coach_count"] == 10
    assert persist["08:15"]["coach_count"] == 10
