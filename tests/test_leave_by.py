"""Tests for the "leave by" timestamp sensors."""

from __future__ import annotations

from datetime import datetime, timedelta
from unittest.mock import AsyncMock, patch
from zoneinfo import ZoneInfo

from homeassistant import data_entry_flow
from homeassistant.const import CONF_API_KEY
from homeassistant.core import HomeAssistant, State
from homeassistant.helpers import entity_registry as er
from homeassistant.util import dt as dt_util
import pytest
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    async_fire_time_changed,
)

from custom_components.my_rail_commute import async_cleanup_stale_entities
from custom_components.my_rail_commute.const import (
    CONF_COMMUTE_NAME,
    CONF_DESTINATION,
    CONF_FAVOURITE_TRAINS,
    CONF_LEAVE_BUFFER,
    CONF_LEAVE_BY_ENABLED,
    CONF_LEGS,
    CONF_NUM_SERVICES,
    CONF_ORIGIN,
    CONF_TIME_WINDOW,
    CONF_TRAVEL_TIME_ENTITY,
    CONF_WALK_TIME,
    DOMAIN,
)
from custom_components.my_rail_commute.leave_by import (
    anchor_time,
    compute_leave_by,
    travel_minutes_from_state,
)

from .config_flow_helpers import open_options_page

LONDON = ZoneInfo("Europe/London")


def _at(hour: int, minute: int, day: int = 14) -> datetime:
    return datetime(2026, 10, day, hour, minute, tzinfo=LONDON)


# ---- pure helpers --------------------------------------------------------


def test_anchor_time_same_day() -> None:
    assert anchor_time(_at(7, 0), "08:15") == _at(8, 15)


@pytest.mark.parametrize(
    ("now", "hhmm", "expected"),
    [
        (_at(23, 55), "00:05", _at(0, 5, day=15)),  # just after midnight
        (_at(0, 10), "23:50", _at(23, 50, day=13)),  # just before midnight
        (_at(22, 0), "07:42", _at(7, 42, day=15)),  # tomorrow's early train
    ],
)
def test_anchor_time_wraps_midnight(now, hhmm, expected) -> None:
    assert anchor_time(now, hhmm) == expected


@pytest.mark.parametrize("bad", [None, "", "Delayed", "25:00", "08:60", "8"])
def test_anchor_time_rejects_non_times(bad) -> None:
    assert anchor_time(_at(7, 0), bad) is None


def test_compute_leave_by_fixed() -> None:
    result = compute_leave_by(
        _at(7, 0), "08:15", "08:15", fixed_minutes=10, buffer_minutes=5
    )
    assert result.leave_by == _at(8, 0)
    assert result.travel_source == "fixed"
    assert result.travel_minutes == 10
    assert result.departure_confirmed is True


def test_compute_leave_by_follows_delay() -> None:
    result = compute_leave_by(
        _at(7, 0), "08:15", "08:25", fixed_minutes=10, buffer_minutes=5
    )
    assert result.leave_by == _at(8, 10)
    assert result.departure == _at(8, 25)


def test_compute_leave_by_live_replaces_fixed() -> None:
    result = compute_leave_by(
        _at(7, 0),
        "08:15",
        "08:15",
        fixed_minutes=10,
        buffer_minutes=5,
        live_minutes=22.5,
    )
    assert result.leave_by == _at(8, 15) - timedelta(minutes=27.5)
    assert result.travel_source == "live"
    assert result.travel_minutes == 22.5


def test_compute_leave_by_zero_live_minutes_is_live() -> None:
    """A live time of zero is a real value, not a missing one."""
    result = compute_leave_by(
        _at(7, 0), "08:15", "08:15", fixed_minutes=10, buffer_minutes=0, live_minutes=0
    )
    assert result.travel_source == "live"
    assert result.leave_by == _at(8, 15)


def test_compute_leave_by_late_without_estimate_uses_schedule() -> None:
    result = compute_leave_by(
        _at(7, 0), "08:15", "Delayed", fixed_minutes=10, buffer_minutes=5
    )
    assert result.leave_by == _at(8, 0)
    assert result.departure_confirmed is False


def test_compute_leave_by_without_any_time() -> None:
    assert (
        compute_leave_by(_at(7, 0), None, None, fixed_minutes=10, buffer_minutes=5)
        is None
    )


@pytest.mark.parametrize(
    ("state", "unit", "expected"),
    [
        ("12", "min", 12),
        ("12.5", None, 12.5),
        ("600", "s", 10),
        ("1.5", "h", 90),
        ("0", "min", 0),
        ("unavailable", "min", None),
        ("unknown", None, None),
        ("", None, None),
        ("soon", "min", None),
        ("-3", "min", None),
        ("nan", "min", None),
        ("12", "km", None),
    ],
)
def test_travel_minutes_from_state(state, unit, expected) -> None:
    attrs = {"unit_of_measurement": unit} if unit else {}
    assert travel_minutes_from_state(State("sensor.drive", state, attrs)) == expected


def test_travel_minutes_from_missing_state() -> None:
    assert travel_minutes_from_state(None) is None


# ---- entities ------------------------------------------------------------


def _service(std: str, etd: str | None = None, cancelled: bool = False) -> dict:
    return {
        "scheduled_departure": std,
        "expected_departure": etd or std,
        "platform": "3",
        "operator": "GWR",
        "service_id": f"svc{std}",
        "delay_minutes": 0,
        "is_cancelled": cancelled,
        "destination": "Reading",
        "status": "cancelled" if cancelled else "on_time",
    }


def _board(services: list[dict]) -> dict:
    return {
        "location_name": "London Paddington",
        "destination_name": "Reading",
        "services": services,
        "generated_at": "2026-10-14T07:00:00",
        "nrcc_messages": [],
    }


async def _setup(hass: HomeAssistant, entry, api, services, options, now=None):
    now = now or _at(7, 0)
    entry.add_to_hass(hass)
    hass.config_entries.async_update_entry(entry, options=options)
    api.get_departure_board.return_value = _board(services)
    with patch.object(dt_util, "now", return_value=now):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()


def _state_time(hass: HomeAssistant, entity_id: str) -> datetime | None:
    state = hass.states.get(entity_id)
    assert state is not None, entity_id
    return dt_util.parse_datetime(state.state)


LEAVE_BY_ON = {
    CONF_LEAVE_BY_ENABLED: True,
    CONF_WALK_TIME: 10,
    CONF_LEAVE_BUFFER: 5,
}


async def test_not_created_unless_enabled(
    hass: HomeAssistant, mock_config_entry, mock_api_client
) -> None:
    await _setup(hass, mock_config_entry, mock_api_client, [_service("08:15")], {})
    assert hass.states.get("sensor.test_commute_next_leave_by") is None
    assert hass.states.get("sensor.test_commute_train_1_leave_by") is None


async def test_train_sensors_give_timestamps(
    hass: HomeAssistant, mock_config_entry, mock_api_client
) -> None:
    await _setup(
        hass,
        mock_config_entry,
        mock_api_client,
        [_service("08:15"), _service("08:45", etd="08:50")],
        LEAVE_BY_ON,
    )
    train_1 = hass.states.get("sensor.test_commute_train_1_leave_by")
    assert train_1.attributes["device_class"] == "timestamp"
    assert _state_time(hass, "sensor.test_commute_train_1_leave_by") == _at(8, 0)
    # The delayed train's time follows its expected departure
    assert _state_time(hass, "sensor.test_commute_train_2_leave_by") == _at(8, 35)
    assert (
        hass.states.get("sensor.test_commute_train_2_leave_by").attributes[
            "departure_time"
        ]
        == "08:50"
    )
    # Third slot: no train on the board
    assert hass.states.get("sensor.test_commute_train_3_leave_by").state == "unknown"

    attrs = train_1.attributes
    assert attrs["travel_time_source"] == "fixed"
    assert attrs["travel_minutes"] == 10
    assert attrs["buffer_minutes"] == 5
    assert attrs["leave_by_passed"] is False
    assert attrs["minutes_until_leave"] == 60
    assert attrs["train_number"] == 1


async def test_live_travel_sensor_replaces_fixed_and_falls_back(
    hass: HomeAssistant, mock_config_entry, mock_api_client
) -> None:
    hass.states.async_set("sensor.drive", "20", {"unit_of_measurement": "min"})
    await _setup(
        hass,
        mock_config_entry,
        mock_api_client,
        [_service("08:15")],
        {**LEAVE_BY_ON, CONF_TRAVEL_TIME_ENTITY: "sensor.drive"},
    )
    entity = "sensor.test_commute_train_1_leave_by"
    assert _state_time(hass, entity) == _at(7, 50)  # 20 live + 5 buffer
    assert hass.states.get(entity).attributes["travel_time_source"] == "live"
    assert hass.states.get(entity).attributes["travel_minutes"] == 20

    # Traffic gets worse: re-times without waiting for the next rail update
    with patch.object(dt_util, "now", return_value=_at(7, 0)):
        hass.states.async_set("sensor.drive", "35", {"unit_of_measurement": "min"})
        await hass.async_block_till_done()
    assert _state_time(hass, entity) == _at(7, 35)

    # The travel sensor drops out: back to the fixed walking time
    with patch.object(dt_util, "now", return_value=_at(7, 0)):
        hass.states.async_set("sensor.drive", "unavailable")
        await hass.async_block_till_done()
    assert _state_time(hass, entity) == _at(8, 0)
    attrs = hass.states.get(entity).attributes
    assert attrs["travel_time_source"] == "fixed"
    assert attrs["travel_minutes"] == 10


async def test_cancelled_train_has_no_leave_by(
    hass: HomeAssistant, mock_config_entry, mock_api_client
) -> None:
    await _setup(
        hass,
        mock_config_entry,
        mock_api_client,
        [_service("08:15", cancelled=True), _service("08:45")],
        LEAVE_BY_ON,
    )
    assert hass.states.get("sensor.test_commute_train_1_leave_by").state == "unknown"
    assert _state_time(hass, "sensor.test_commute_train_2_leave_by") == _at(8, 30)
    # Next skips the cancelled train
    assert _state_time(hass, "sensor.test_commute_next_leave_by") == _at(8, 30)
    assert (
        hass.states.get("sensor.test_commute_next_leave_by").attributes["train_number"]
        == 2
    )


async def test_next_skips_trains_already_missed_and_rolls_over(
    hass: HomeAssistant, mock_config_entry, mock_api_client, freezer
) -> None:
    """Once a train's leave-by time passes, Next moves to the following train."""
    freezer.move_to(_at(7, 50))
    await _setup(
        hass,
        mock_config_entry,
        mock_api_client,
        [_service("08:10"), _service("08:40")],
        LEAVE_BY_ON,
        now=_at(7, 50),
    )
    entity = "sensor.test_commute_next_leave_by"
    # 08:10 leave-by is 07:55, still ahead
    assert _state_time(hass, entity) == _at(7, 55)

    # Time passes with no rail update: the timer moves Next on by itself
    later = _at(7, 56)
    freezer.move_to(later)
    with patch.object(dt_util, "now", return_value=later):
        async_fire_time_changed(hass, later)
        await hass.async_block_till_done()
    assert _state_time(hass, entity) == _at(8, 25)
    # The slot sensor keeps the train it is for, flagged as passed
    train_1 = hass.states.get("sensor.test_commute_train_1_leave_by")
    assert train_1.attributes["leave_by_passed"] is True


async def test_favourite_leave_by(
    hass: HomeAssistant, mock_config_entry, mock_api_client, hass_storage
) -> None:
    await _setup(
        hass,
        mock_config_entry,
        mock_api_client,
        [_service("08:15", etd="08:20")],
        {**LEAVE_BY_ON, CONF_FAVOURITE_TRAINS: "08:15, 17:30"},
    )
    on_board = "sensor.test_commute_favourite_08_15_leave_by"
    # Delay is followed
    assert _state_time(hass, on_board) == _at(8, 5)
    # Not on the board yet: the timetable time is used
    assert _state_time(hass, "sensor.test_commute_favourite_17_30_leave_by") == _at(
        17, 15
    )

    # Once it has left there is no time to leave for
    mock_api_client.get_departure_board.return_value = _board([])
    coordinator = hass.data[DOMAIN][mock_config_entry.entry_id]
    with patch.object(dt_util, "now", return_value=_at(8, 30)):
        await coordinator.async_refresh()
        await hass.async_block_till_done()
    assert hass.states.get(on_board).state == "unknown"


async def test_multi_leg_uses_first_leg(hass: HomeAssistant, mock_api_client) -> None:
    entry = MockConfigEntry(
        domain=DOMAIN,
        data={
            CONF_API_KEY: "key",
            CONF_ORIGIN: "PAD",
            CONF_DESTINATION: "OXF",
            CONF_LEGS: [
                {"origin": "PAD", "destination": "RDG"},
                {"origin": "RDG", "destination": "OXF"},
            ],
            CONF_COMMUTE_NAME: "Test Journey",
            CONF_TIME_WINDOW: 60,
            CONF_NUM_SERVICES: 2,
        },
        unique_id="PAD_RDG_OXF",
    )
    entry.add_to_hass(hass)
    hass.config_entries.async_update_entry(entry, options=LEAVE_BY_ON)
    mock_api_client.get_departure_board = AsyncMock(
        side_effect=[_board([_service("08:15")]), _board([_service("09:05")])]
    )
    with patch.object(dt_util, "now", return_value=_at(7, 0)):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()
    assert _state_time(hass, "sensor.test_journey_train_1_leave_by") == _at(8, 0)
    assert _state_time(hass, "sensor.test_journey_next_leave_by") == _at(8, 0)


async def test_reload_keeps_leave_by_entities_and_cleanup_removes_stale(
    hass: HomeAssistant, mock_config_entry, mock_api_client, hass_storage
) -> None:
    """Cleanup keeps what is wanted and drops what is not."""
    options = {
        **LEAVE_BY_ON,
        CONF_FAVOURITE_TRAINS: "08:15",
        CONF_NUM_SERVICES: 3,
    }
    await _setup(hass, mock_config_entry, mock_api_client, [_service("08:15")], options)
    registry = er.async_get(hass)
    entry_id = mock_config_entry.entry_id
    wanted = {
        f"{entry_id}_next_leave_by",
        f"{entry_id}_train_1_leave_by",
        f"{entry_id}_train_3_leave_by",
        f"{entry_id}_favourite_0815_leave_by",
    }

    def unique_ids() -> set[str]:
        return {
            e.unique_id
            for e in er.async_entries_for_config_entry(registry, entry_id)
            if e.unique_id.endswith("leave_by")
        }

    assert unique_ids() >= wanted
    await async_cleanup_stale_entities(hass, mock_config_entry)
    assert unique_ids() >= wanted  # regression: favourites' leave-by survive

    # Fewer trains tracked drops the extra slot sensors
    hass.config_entries.async_update_entry(
        mock_config_entry, options={**options, CONF_NUM_SERVICES: 2}
    )
    await async_cleanup_stale_entities(hass, mock_config_entry)
    assert f"{entry_id}_train_3_leave_by" not in unique_ids()
    assert f"{entry_id}_train_2_leave_by" in unique_ids()

    # Removing the favourite drops its leave-by sensor
    hass.config_entries.async_update_entry(
        mock_config_entry,
        options={**options, CONF_NUM_SERVICES: 2, CONF_FAVOURITE_TRAINS: ""},
    )
    await async_cleanup_stale_entities(hass, mock_config_entry)
    assert f"{entry_id}_favourite_0815_leave_by" not in unique_ids()

    # Turning the feature off drops them all
    hass.config_entries.async_update_entry(
        mock_config_entry, options={**options, CONF_LEAVE_BY_ENABLED: False}
    )
    await async_cleanup_stale_entities(hass, mock_config_entry)
    assert unique_ids() == set()


# ---- options flow --------------------------------------------------------


async def _configure(hass, flow_id, user_input):
    return await hass.config_entries.options.async_configure(
        flow_id, user_input=user_input
    )


async def test_options_flow_leave_by(hass: HomeAssistant, mock_config_entry) -> None:
    mock_config_entry.add_to_hass(hass)
    result = await hass.config_entries.options.async_init(mock_config_entry.entry_id)
    flow_id = result["flow_id"]

    await open_options_page(hass, flow_id, "leave_by")
    result = await _configure(hass, flow_id, {CONF_LEAVE_BY_ENABLED: True})
    assert result["step_id"] == "leave_by_details"

    result = await _configure(
        hass,
        flow_id,
        {
            CONF_WALK_TIME: 12,
            CONF_LEAVE_BUFFER: 3,
            CONF_TRAVEL_TIME_ENTITY: "sensor.drive",
        },
    )
    assert result["type"] == data_entry_flow.FlowResultType.MENU
    result = await open_options_page(hass, flow_id, "save")
    assert result["data"][CONF_LEAVE_BY_ENABLED] is True
    assert result["data"][CONF_WALK_TIME] == 12
    assert result["data"][CONF_LEAVE_BUFFER] == 3
    assert result["data"][CONF_TRAVEL_TIME_ENTITY] == "sensor.drive"


async def test_options_flow_can_clear_travel_sensor_and_keeps_details_when_off(
    hass: HomeAssistant, mock_config_entry
) -> None:
    mock_config_entry.add_to_hass(hass)
    hass.config_entries.async_update_entry(
        mock_config_entry,
        options={**LEAVE_BY_ON, CONF_TRAVEL_TIME_ENTITY: "sensor.drive"},
    )
    result = await hass.config_entries.options.async_init(mock_config_entry.entry_id)
    flow_id = result["flow_id"]

    # Clearing the optional sensor sticks
    await open_options_page(hass, flow_id, "leave_by")
    await _configure(hass, flow_id, {CONF_LEAVE_BY_ENABLED: True})
    await _configure(hass, flow_id, {CONF_WALK_TIME: 10, CONF_LEAVE_BUFFER: 5})
    result = await open_options_page(hass, flow_id, "save")
    assert result["data"][CONF_TRAVEL_TIME_ENTITY] == ""

    # Switching off keeps the stored numbers for later
    result = await hass.config_entries.options.async_init(mock_config_entry.entry_id)
    flow_id = result["flow_id"]
    await open_options_page(hass, flow_id, "leave_by")
    result = await _configure(hass, flow_id, {CONF_LEAVE_BY_ENABLED: False})
    assert result["type"] == data_entry_flow.FlowResultType.MENU
    result = await open_options_page(hass, flow_id, "save")
    assert result["data"][CONF_LEAVE_BY_ENABLED] is False
    assert result["data"][CONF_WALK_TIME] == 10
