"""Tests for the config flow."""
from __future__ import annotations

from unittest.mock import AsyncMock, patch

from homeassistant import config_entries, data_entry_flow
from homeassistant.const import CONF_API_KEY
from homeassistant.core import HomeAssistant
import pytest
import voluptuous as vol

from custom_components.my_rail_commute.api import (
    AuthenticationError,
    InvalidStationError,
    NationalRailAPIError,
)
from custom_components.my_rail_commute.config_flow import (
    NationalRailCommuteConfigFlow,
    _haversine_miles,
    validate_api_key,
    validate_stations,
)
from custom_components.my_rail_commute.const import (
    CONF_ADD_LEG,
    CONF_ADD_RETURN_JOURNEY,
    CONF_ARRIVAL_API_KEY,
    CONF_COMMUTE_NAME,
    CONF_DELAY_REPAY_CLAIM_WINDOW_DAYS,
    CONF_DELAY_REPAY_ENABLED,
    CONF_DELAY_REPAY_OPERATORS,
    CONF_DELAY_REPAY_THRESHOLDS,
    CONF_DESTINATION,
    CONF_FAVOURITE_TRAINS,
    CONF_MAJOR_DELAY_THRESHOLD,
    CONF_MINOR_DELAY_THRESHOLD,
    CONF_NIGHT_UPDATES,
    CONF_NUM_SERVICES,
    CONF_OPERATOR_FILTER,
    CONF_ORIGIN,
    CONF_SERVICE_DETAILS_API_KEY,
    CONF_SEVERE_DELAY_THRESHOLD,
    CONF_TIME_WINDOW,
    DEFAULT_MAJOR_DELAY_THRESHOLD,
    DEFAULT_MINOR_DELAY_THRESHOLD,
    DEFAULT_SEVERE_DELAY_THRESHOLD,
    DOMAIN,
)

from .config_flow_helpers import (
    open_options_page,
    submit_options,
    submit_setup_settings,
)


class TestValidateAPIKey:
    """Tests for API key validation function."""

    async def test_validate_api_key_success(self, hass: HomeAssistant):
        """Test successful API key validation."""
        with patch(
            "custom_components.my_rail_commute.config_flow.NationalRailAPI"
        ) as mock_api:
            mock_instance = mock_api.return_value
            mock_instance.validate_api_key = AsyncMock(return_value=True)

            result = await validate_api_key(hass, "test_api_key")

            assert result["title"] == "My Rail Commute"
            mock_instance.validate_api_key.assert_called_once()

    async def test_validate_api_key_failure(self, hass: HomeAssistant):
        """Test API key validation failure."""
        with patch(
            "custom_components.my_rail_commute.config_flow.NationalRailAPI"
        ) as mock_api:
            mock_instance = mock_api.return_value
            mock_instance.validate_api_key = AsyncMock(
                side_effect=AuthenticationError("Invalid API key")
            )

            with pytest.raises(AuthenticationError):
                await validate_api_key(hass, "invalid_key")


class TestValidateStations:
    """Tests for station validation function."""

    async def test_validate_stations_success(self, hass: HomeAssistant):
        """Test successful station validation."""
        with patch(
            "custom_components.my_rail_commute.config_flow.NationalRailAPI"
        ) as mock_api:
            mock_instance = mock_api.return_value
            mock_instance.validate_station = AsyncMock(
                side_effect=["London Paddington", "Reading"]
            )

            result = await validate_stations(hass, "test_key", "PAD", "RDG")

            assert result["origin_name"] == "London Paddington"
            assert result["destination_name"] == "Reading"
            assert mock_instance.validate_station.call_count == 2

    async def test_validate_stations_same_station(self, hass: HomeAssistant):
        """Test validation with same origin and destination."""
        with patch(
            "custom_components.my_rail_commute.config_flow.NationalRailAPI"
        ):
            with pytest.raises(ValueError, match="Origin and destination must be different"):
                await validate_stations(hass, "test_key", "PAD", "PAD")

    async def test_validate_stations_invalid_station(self, hass: HomeAssistant):
        """Test validation with invalid station."""
        with patch(
            "custom_components.my_rail_commute.config_flow.NationalRailAPI"
        ) as mock_api:
            mock_instance = mock_api.return_value
            mock_instance.validate_station = AsyncMock(
                side_effect=InvalidStationError("Invalid station")
            )

            with pytest.raises(InvalidStationError) as exc:
                await validate_stations(hass, "test_key", "XYZ", "RDG")
            assert exc.value.field == CONF_ORIGIN

    async def test_validate_stations_invalid_destination(self, hass: HomeAssistant):
        """Test the destination is flagged when only it is invalid."""
        with patch(
            "custom_components.my_rail_commute.config_flow.NationalRailAPI"
        ) as mock_api:
            mock_instance = mock_api.return_value
            mock_instance.validate_station = AsyncMock(
                side_effect=["London Paddington", InvalidStationError("Invalid")]
            )

            with pytest.raises(InvalidStationError) as exc:
                await validate_stations(hass, "test_key", "PAD", "XYZ")
            assert exc.value.field == CONF_DESTINATION


class TestConfigFlow:
    """Tests for the config flow."""

    async def test_form_user_step(self, hass: HomeAssistant):
        """Test the user step shows the form."""
        result = await hass.config_entries.flow.async_init(
            DOMAIN, context={"source": config_entries.SOURCE_USER}
        )

        assert result["type"] == data_entry_flow.FlowResultType.FORM
        assert result["step_id"] == "user"
        assert result["errors"] == {}

    async def test_form_user_invalid_auth(self, hass: HomeAssistant):
        """Test invalid authentication in user step."""
        with patch(
            "custom_components.my_rail_commute.config_flow.validate_api_key",
            side_effect=AuthenticationError("Invalid API key"),
        ):
            result = await hass.config_entries.flow.async_init(
                DOMAIN,
                context={"source": config_entries.SOURCE_USER},
                data={CONF_API_KEY: "invalid_key"},
            )

            assert result["type"] == data_entry_flow.FlowResultType.FORM
            assert result["step_id"] == "user"
            assert result["errors"] == {"base": "invalid_auth"}

    async def test_form_user_cannot_connect(self, hass: HomeAssistant):
        """Test cannot connect error in user step."""
        with patch(
            "custom_components.my_rail_commute.config_flow.validate_api_key",
            side_effect=NationalRailAPIError("Cannot connect"),
        ):
            result = await hass.config_entries.flow.async_init(
                DOMAIN,
                context={"source": config_entries.SOURCE_USER},
                data={CONF_API_KEY: "test_key"},
            )

            assert result["type"] == data_entry_flow.FlowResultType.FORM
            assert result["step_id"] == "user"
            assert result["errors"] == {"base": "cannot_connect"}

    async def test_form_user_unknown_error(self, hass: HomeAssistant):
        """Test unknown error in user step."""
        with patch(
            "custom_components.my_rail_commute.config_flow.validate_api_key",
            side_effect=Exception("Unexpected error"),
        ):
            result = await hass.config_entries.flow.async_init(
                DOMAIN,
                context={"source": config_entries.SOURCE_USER},
                data={CONF_API_KEY: "test_key"},
            )

            assert result["type"] == data_entry_flow.FlowResultType.FORM
            assert result["step_id"] == "user"
            assert result["errors"] == {"base": "unknown"}

    async def test_form_user_success_proceeds_to_stations(self, hass: HomeAssistant):
        """Test successful API key validation proceeds to stations step."""
        with patch(
            "custom_components.my_rail_commute.config_flow.validate_api_key",
            return_value={"title": "My Rail Commute"},
        ):
            result = await hass.config_entries.flow.async_init(
                DOMAIN,
                context={"source": config_entries.SOURCE_USER},
                data={CONF_API_KEY: "valid_key"},
            )

            assert result["type"] == data_entry_flow.FlowResultType.FORM
            assert result["step_id"] == "stations"

    async def test_form_user_reuses_existing_api_key(
        self, hass: HomeAssistant, mock_config_entry
    ):
        """Test that existing API key is reused for additional routes."""
        mock_config_entry.add_to_hass(hass)

        result = await hass.config_entries.flow.async_init(
            DOMAIN, context={"source": config_entries.SOURCE_USER}
        )

        assert result["type"] == data_entry_flow.FlowResultType.FORM
        assert result["step_id"] == "stations"

    async def test_form_stations_invalid_station(self, hass: HomeAssistant):
        """Test invalid station in stations step."""
        # Start flow
        with patch(
            "custom_components.my_rail_commute.config_flow.validate_api_key",
            return_value={"title": "My Rail Commute"},
        ):
            result = await hass.config_entries.flow.async_init(
                DOMAIN,
                context={"source": config_entries.SOURCE_USER},
                data={CONF_API_KEY: "valid_key"},
            )

        # Submit invalid station
        with patch(
            "custom_components.my_rail_commute.config_flow.validate_stations",
            side_effect=InvalidStationError("Invalid station", field=CONF_ORIGIN),
        ):
            result = await hass.config_entries.flow.async_configure(
                result["flow_id"],
                user_input={CONF_ORIGIN: "XYZ", CONF_DESTINATION: "RDG"},
            )

            assert result["type"] == data_entry_flow.FlowResultType.FORM
            assert result["step_id"] == "stations"
            assert result["errors"] == {CONF_ORIGIN: "invalid_origin"}

        # Invalid destination is flagged on the destination field
        with patch(
            "custom_components.my_rail_commute.config_flow.validate_stations",
            side_effect=InvalidStationError("Invalid", field=CONF_DESTINATION),
        ):
            result = await hass.config_entries.flow.async_configure(
                result["flow_id"],
                user_input={CONF_ORIGIN: "PAD", CONF_DESTINATION: "XYZ"},
            )

            assert result["errors"] == {CONF_DESTINATION: "invalid_destination"}

    async def test_form_stations_same_station(self, hass: HomeAssistant):
        """Test same origin and destination in stations step."""
        # Start flow
        with patch(
            "custom_components.my_rail_commute.config_flow.validate_api_key",
            return_value={"title": "My Rail Commute"},
        ):
            result = await hass.config_entries.flow.async_init(
                DOMAIN,
                context={"source": config_entries.SOURCE_USER},
                data={CONF_API_KEY: "valid_key"},
            )

        # Submit same station
        with patch(
            "custom_components.my_rail_commute.config_flow.validate_stations",
            side_effect=ValueError("Origin and destination must be different"),
        ):
            result = await hass.config_entries.flow.async_configure(
                result["flow_id"],
                user_input={CONF_ORIGIN: "PAD", CONF_DESTINATION: "PAD"},
            )

            assert result["type"] == data_entry_flow.FlowResultType.FORM
            assert result["step_id"] == "stations"
            assert result["errors"] == {"base": "same_station"}

    async def test_form_stations_success_proceeds_to_settings(
        self, hass: HomeAssistant
    ):
        """Test successful station validation proceeds to settings step."""
        # Start flow
        with patch(
            "custom_components.my_rail_commute.config_flow.validate_api_key",
            return_value={"title": "My Rail Commute"},
        ):
            result = await hass.config_entries.flow.async_init(
                DOMAIN,
                context={"source": config_entries.SOURCE_USER},
                data={CONF_API_KEY: "valid_key"},
            )

        # Submit valid stations
        with patch(
            "custom_components.my_rail_commute.config_flow.validate_stations",
            return_value={
                "origin_name": "London Paddington",
                "destination_name": "Reading",
            },
        ):
            result = await hass.config_entries.flow.async_configure(
                result["flow_id"],
                user_input={CONF_ORIGIN: "PAD", CONF_DESTINATION: "RDG"},
            )

            assert result["type"] == data_entry_flow.FlowResultType.FORM
            assert result["step_id"] == "add_leg"

            # Decline adding a connecting leg to proceed to settings
            result = await hass.config_entries.flow.async_configure(
                result["flow_id"],
                user_input={CONF_ADD_LEG: False},
            )

            assert result["type"] == data_entry_flow.FlowResultType.FORM
            assert result["step_id"] == "settings"

    async def test_complete_flow_creates_entry(self, hass: HomeAssistant):
        """Test complete flow creates config entry."""
        # Step 1: User (API key)
        with patch(
            "custom_components.my_rail_commute.config_flow.validate_api_key",
            return_value={"title": "My Rail Commute"},
        ):
            result = await hass.config_entries.flow.async_init(
                DOMAIN,
                context={"source": config_entries.SOURCE_USER},
                data={CONF_API_KEY: "valid_key"},
            )

        # Step 2: Stations
        with patch(
            "custom_components.my_rail_commute.config_flow.validate_stations",
            return_value={
                "origin_name": "London Paddington",
                "destination_name": "Reading",
            },
        ):
            result = await hass.config_entries.flow.async_configure(
                result["flow_id"],
                user_input={CONF_ORIGIN: "PAD", CONF_DESTINATION: "RDG"},
            )

        # Step 3: Decline adding a connecting leg
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"],
            user_input={CONF_ADD_LEG: False},
        )

        # Step 4: Settings
        result = await submit_setup_settings(
            hass,
            result["flow_id"],
            {
                CONF_COMMUTE_NAME: "Morning Commute",
                CONF_TIME_WINDOW: 60,
                CONF_NUM_SERVICES: 3,
                CONF_NIGHT_UPDATES: True,
                CONF_SEVERE_DELAY_THRESHOLD: DEFAULT_SEVERE_DELAY_THRESHOLD,
                CONF_MAJOR_DELAY_THRESHOLD: DEFAULT_MAJOR_DELAY_THRESHOLD,
                CONF_MINOR_DELAY_THRESHOLD: DEFAULT_MINOR_DELAY_THRESHOLD,
            },
        )

        # No existing reverse route, so the return_journey step is shown
        assert result["type"] == data_entry_flow.FlowResultType.FORM
        assert result["step_id"] == "return_journey"

        # Step 4: Return journey - decline
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"],
            user_input={CONF_ADD_RETURN_JOURNEY: False},
        )

        assert result["type"] == data_entry_flow.FlowResultType.CREATE_ENTRY
        assert result["title"] == "Morning Commute"
        assert result["data"][CONF_API_KEY] == "valid_key"
        assert result["data"][CONF_ORIGIN] == "PAD"
        assert result["data"][CONF_DESTINATION] == "RDG"
        assert result["data"][CONF_TIME_WINDOW] == 60
        assert result["data"][CONF_NUM_SERVICES] == 3
        assert result["data"][CONF_NIGHT_UPDATES] is True
        assert result["data"][CONF_SEVERE_DELAY_THRESHOLD] == DEFAULT_SEVERE_DELAY_THRESHOLD
        assert result["data"][CONF_MAJOR_DELAY_THRESHOLD] == DEFAULT_MAJOR_DELAY_THRESHOLD
        assert result["data"][CONF_MINOR_DELAY_THRESHOLD] == DEFAULT_MINOR_DELAY_THRESHOLD

    async def _complete_flow_to_settings(self, hass, flow_id):
        """Helper: run user + stations steps and return at the settings form."""
        with patch(
            "custom_components.my_rail_commute.config_flow.validate_api_key",
            return_value={"title": "My Rail Commute"},
        ):
            result = await hass.config_entries.flow.async_init(
                DOMAIN,
                context={"source": config_entries.SOURCE_USER},
                data={"api_key": "valid_key"},
            )

        with patch(
            "custom_components.my_rail_commute.config_flow.validate_stations",
            return_value={
                "origin_name": "London Paddington",
                "destination_name": "Reading",
            },
        ):
            result = await hass.config_entries.flow.async_configure(
                result["flow_id"],
                user_input={CONF_ORIGIN: "PAD", CONF_DESTINATION: "RDG"},
            )

        # Decline adding a connecting leg
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"],
            user_input={CONF_ADD_LEG: False},
        )
        return result

    async def _submit_settings(self, hass, flow_id, **extra):
        """Helper: submit default settings and return the result."""
        return await submit_setup_settings(
            hass,
            flow_id,
            {
                CONF_COMMUTE_NAME: "Morning Commute",
                CONF_TIME_WINDOW: 60,
                CONF_NUM_SERVICES: 3,
                CONF_NIGHT_UPDATES: False,
                CONF_SEVERE_DELAY_THRESHOLD: DEFAULT_SEVERE_DELAY_THRESHOLD,
                CONF_MAJOR_DELAY_THRESHOLD: DEFAULT_MAJOR_DELAY_THRESHOLD,
                CONF_MINOR_DELAY_THRESHOLD: DEFAULT_MINOR_DELAY_THRESHOLD,
                **extra,
            },
        )

    async def test_setup_offers_delay_repay_after_disruption(
        self, hass: HomeAssistant
    ):
        """Setup runs trains, then disruption, then the Delay Repay toggle."""
        result = await self._complete_flow_to_settings(hass, None)
        assert result["step_id"] == "settings"
        assert CONF_DELAY_REPAY_ENABLED not in {
            str(k) for k in result["data_schema"].schema
        }

        result = await submit_setup_settings(
            hass, result["flow_id"], {CONF_COMMUTE_NAME: "Morning Commute"}
        )
        # The helper submits the toggle too; the details form means it was reached
        assert result["step_id"] == "return_journey"

    async def test_settings_step_offers_favourite_trains(self, hass: HomeAssistant):
        """The setup settings form includes the favourite trains field."""
        result = await self._complete_flow_to_settings(hass, None)
        keys = {str(k) for k in result["data_schema"].schema}
        assert CONF_FAVOURITE_TRAINS in keys

    async def test_favourite_trains_at_setup_are_stored(self, hass: HomeAssistant):
        """Favourite trains entered during setup are saved on the entry."""
        result = await self._complete_flow_to_settings(hass, None)
        result = await self._submit_settings(
            hass, result["flow_id"], **{CONF_FAVOURITE_TRAINS: " 07:42, 08:15 "}
        )
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], user_input={CONF_ADD_RETURN_JOURNEY: False}
        )
        assert result["type"] == data_entry_flow.FlowResultType.CREATE_ENTRY
        assert result["data"][CONF_FAVOURITE_TRAINS] == "07:42, 08:15"

    async def test_settings_step_offers_operator_dropdown(self, hass: HomeAssistant):
        """The setup form has a multi-select operator dropdown."""
        result = await self._complete_flow_to_settings(hass, None)
        schema = result["data_schema"].schema
        key = next(k for k in schema if str(k) == CONF_OPERATOR_FILTER)
        config = schema[key].config
        assert config["multiple"] is True
        assert config["mode"] == "dropdown"
        assert {"value": "GW", "label": "Great Western Railway (GW)"} in config["options"]

    async def test_operator_filter_at_setup_is_stored(self, hass: HomeAssistant):
        """Operators chosen during setup are saved on the entry."""
        result = await self._complete_flow_to_settings(hass, None)
        result = await self._submit_settings(
            hass, result["flow_id"], **{CONF_OPERATOR_FILTER: ["SW", "GW"]}
        )
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], user_input={CONF_ADD_RETURN_JOURNEY: False}
        )
        assert result["type"] == data_entry_flow.FlowResultType.CREATE_ENTRY
        assert result["data"][CONF_OPERATOR_FILTER] == ["GW", "SW"]

    async def test_no_operator_filter_leaves_key_unset(self, hass: HomeAssistant):
        """Choosing nothing keeps the entry free of the key."""
        result = await self._complete_flow_to_settings(hass, None)
        result = await self._submit_settings(hass, result["flow_id"])
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], user_input={CONF_ADD_RETURN_JOURNEY: False}
        )
        assert CONF_OPERATOR_FILTER not in result["data"]

    async def test_favourite_trains_rejected_when_invalid(self, hass: HomeAssistant):
        """Invalid favourite trains keep the user on the settings step."""
        result = await self._complete_flow_to_settings(hass, None)
        result = await self._submit_settings(
            hass, result["flow_id"], **{CONF_FAVOURITE_TRAINS: "not a time"}
        )
        assert result["step_id"] == "settings"
        assert result["errors"] == {"base": "invalid_favourite_trains"}

    async def test_delay_repay_enabled_at_setup_is_stored(self, hass: HomeAssistant):
        """Enabling Delay Repay during setup is saved on the entry."""
        result = await self._complete_flow_to_settings(hass, None)
        result = await self._submit_settings(
            hass, result["flow_id"], **{CONF_DELAY_REPAY_ENABLED: True}
        )
        assert result["step_id"] == "delay_repay_details"
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"],
            user_input={
                CONF_DELAY_REPAY_THRESHOLDS: "30,60",
                CONF_DELAY_REPAY_OPERATORS: "Southern = 15,30",
                CONF_DELAY_REPAY_CLAIM_WINDOW_DAYS: 14,
            },
        )
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], user_input={CONF_ADD_RETURN_JOURNEY: False}
        )
        assert result["type"] == data_entry_flow.FlowResultType.CREATE_ENTRY
        assert result["data"][CONF_DELAY_REPAY_ENABLED] is True
        assert result["data"][CONF_DELAY_REPAY_THRESHOLDS] == "30,60"
        assert result["data"][CONF_DELAY_REPAY_OPERATORS] == "Southern = 15,30"
        assert result["data"][CONF_DELAY_REPAY_CLAIM_WINDOW_DAYS] == 14

    async def test_delay_repay_step_rejects_invalid_schemes(
        self, hass: HomeAssistant
    ):
        """Bad scheme text re-shows the Delay Repay step with an error."""
        result = await self._complete_flow_to_settings(hass, None)
        result = await self._submit_settings(
            hass, result["flow_id"], **{CONF_DELAY_REPAY_ENABLED: True}
        )
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"],
            user_input={
                CONF_DELAY_REPAY_THRESHOLDS: "abc",
                CONF_DELAY_REPAY_OPERATORS: "",
                CONF_DELAY_REPAY_CLAIM_WINDOW_DAYS: 28,
            },
        )
        assert result["step_id"] == "delay_repay_details"
        assert result["errors"] == {"base": "invalid_delay_repay_schemes"}

    async def test_delay_repay_step_skipped_when_disabled(
        self, hass: HomeAssistant
    ):
        """Without the toggle the flow goes straight to the return journey."""
        result = await self._complete_flow_to_settings(hass, None)
        result = await self._submit_settings(hass, result["flow_id"])
        assert result["step_id"] == "return_journey"

    async def test_delay_repay_off_by_default_at_setup(self, hass: HomeAssistant):
        """Delay Repay stays off when not ticked during setup."""
        result = await self._complete_flow_to_settings(hass, None)
        result = await self._submit_settings(hass, result["flow_id"])
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], user_input={CONF_ADD_RETURN_JOURNEY: False}
        )
        assert CONF_DELAY_REPAY_ENABLED not in result["data"]

    _DR_INPUT = {
        CONF_DELAY_REPAY_THRESHOLDS: "30,60",
        CONF_DELAY_REPAY_OPERATORS: "",
        CONF_DELAY_REPAY_CLAIM_WINDOW_DAYS: 14,
    }

    async def _to_delay_repay_step(self, hass):
        result = await self._complete_flow_to_settings(hass, None)
        return await self._submit_settings(
            hass, result["flow_id"], **{CONF_DELAY_REPAY_ENABLED: True}
        )

    async def test_delay_repay_step_asks_for_the_extra_keys_the_first_time(
        self, hass: HomeAssistant
    ):
        """Neither product key is stored yet, so both are offered."""
        result = await self._to_delay_repay_step(hass)
        keys = {str(k) for k in result["data_schema"].schema}
        assert CONF_ARRIVAL_API_KEY in keys
        assert CONF_SERVICE_DETAILS_API_KEY in keys

    async def test_delay_repay_keys_are_validated_and_stored(
        self, hass: HomeAssistant
    ):
        """Valid arrival board and service details keys are saved on the entry."""
        result = await self._to_delay_repay_step(hass)
        with (
            patch(
                "custom_components.my_rail_commute.config_flow.validate_arrival_api_key",
                new=AsyncMock(return_value=True),
            ) as arrival,
            patch(
                "custom_components.my_rail_commute.config_flow.validate_service_details_api_key",
                new=AsyncMock(return_value=True),
            ) as details,
        ):
            result = await hass.config_entries.flow.async_configure(
                result["flow_id"],
                user_input={
                    **self._DR_INPUT,
                    CONF_ARRIVAL_API_KEY: " arrival-key ",
                    CONF_SERVICE_DETAILS_API_KEY: "details-key",
                },
            )
        arrival.assert_awaited_once_with(hass, "arrival-key")
        details.assert_awaited_once_with(hass, "details-key")
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], user_input={CONF_ADD_RETURN_JOURNEY: False}
        )
        assert result["data"][CONF_ARRIVAL_API_KEY] == "arrival-key"
        assert result["data"][CONF_SERVICE_DETAILS_API_KEY] == "details-key"

    async def test_delay_repay_keys_are_optional(self, hass: HomeAssistant):
        """Leaving the keys blank is allowed and stores nothing."""
        result = await self._to_delay_repay_step(hass)
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], user_input=dict(self._DR_INPUT)
        )
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], user_input={CONF_ADD_RETURN_JOURNEY: False}
        )
        assert CONF_ARRIVAL_API_KEY not in result["data"]
        assert CONF_SERVICE_DETAILS_API_KEY not in result["data"]

    @pytest.mark.parametrize(
        ("error", "expected"),
        [
            (AuthenticationError("no"), "invalid_arrival_auth"),
            (NationalRailAPIError("down"), "cannot_connect"),
        ],
    )
    async def test_delay_repay_rejects_a_bad_arrival_key(
        self, hass: HomeAssistant, error, expected
    ):
        """A rejected or unreachable key flags the field and re-shows the form."""
        result = await self._to_delay_repay_step(hass)
        with patch(
            "custom_components.my_rail_commute.config_flow.validate_arrival_api_key",
            new=AsyncMock(side_effect=error),
        ):
            result = await hass.config_entries.flow.async_configure(
                result["flow_id"],
                user_input={**self._DR_INPUT, CONF_ARRIVAL_API_KEY: "bad"},
            )
        assert result["step_id"] == "delay_repay_details"
        assert result["errors"] == {CONF_ARRIVAL_API_KEY: expected}

    async def test_delay_repay_rejects_a_bad_service_details_key(
        self, hass: HomeAssistant
    ):
        """A rejected service details key flags that field."""
        result = await self._to_delay_repay_step(hass)
        with patch(
            "custom_components.my_rail_commute.config_flow.validate_service_details_api_key",
            new=AsyncMock(side_effect=AuthenticationError("no")),
        ):
            result = await hass.config_entries.flow.async_configure(
                result["flow_id"],
                user_input={**self._DR_INPUT, CONF_SERVICE_DETAILS_API_KEY: "bad"},
            )
        assert result["errors"] == {
            CONF_SERVICE_DETAILS_API_KEY: "invalid_service_details_auth"
        }

    async def test_delay_repay_keys_are_not_asked_for_again(
        self, hass: HomeAssistant
    ):
        """Keys already held by another commute are reused, not requested."""
        from pytest_homeassistant_custom_component.common import MockConfigEntry

        MockConfigEntry(
            domain=DOMAIN,
            data={CONF_API_KEY: "valid_key"},
            options={
                CONF_ARRIVAL_API_KEY: "kept-arrival",
                CONF_SERVICE_DETAILS_API_KEY: "kept-details",
            },
            unique_id="SOMEWHERE_ELSE",
        ).add_to_hass(hass)

        result = await self._to_delay_repay_step(hass)
        keys = {str(k) for k in result["data_schema"].schema}
        assert CONF_ARRIVAL_API_KEY not in keys
        assert CONF_SERVICE_DETAILS_API_KEY not in keys

        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], user_input=dict(self._DR_INPUT)
        )
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], user_input={CONF_ADD_RETURN_JOURNEY: False}
        )
        assert result["data"][CONF_ARRIVAL_API_KEY] == "kept-arrival"
        assert result["data"][CONF_SERVICE_DETAILS_API_KEY] == "kept-details"

    async def test_only_the_missing_key_is_asked_for(self, hass: HomeAssistant):
        """With just the arrival key stored, only the details key is requested."""
        from pytest_homeassistant_custom_component.common import MockConfigEntry

        MockConfigEntry(
            domain=DOMAIN,
            data={CONF_API_KEY: "valid_key", CONF_ARRIVAL_API_KEY: "kept-arrival"},
            unique_id="SOMEWHERE_ELSE",
        ).add_to_hass(hass)
        result = await self._to_delay_repay_step(hass)
        keys = {str(k) for k in result["data_schema"].schema}
        assert CONF_ARRIVAL_API_KEY not in keys
        assert CONF_SERVICE_DETAILS_API_KEY in keys

    async def test_return_journey_inherits_the_keys(self, hass: HomeAssistant):
        """The reverse commute is created with the same keys."""
        result = await self._to_delay_repay_step(hass)
        with patch(
            "custom_components.my_rail_commute.config_flow.validate_arrival_api_key",
            new=AsyncMock(return_value=True),
        ):
            result = await hass.config_entries.flow.async_configure(
                result["flow_id"],
                user_input={**self._DR_INPUT, CONF_ARRIVAL_API_KEY: "arrival-key"},
            )
        with patch.object(
            hass.config_entries.flow,
            "async_init",
            wraps=hass.config_entries.flow.async_init,
        ) as mock_init:
            await hass.config_entries.flow.async_configure(
                result["flow_id"], user_input={CONF_ADD_RETURN_JOURNEY: True}
            )
        assert mock_init.call_args.kwargs["data"][CONF_ARRIVAL_API_KEY] == "arrival-key"

    async def test_return_journey_inherits_delay_repay(self, hass: HomeAssistant):
        """The reverse commute copies the Delay Repay choice."""
        result = await self._complete_flow_to_settings(hass, None)
        result = await self._submit_settings(
            hass, result["flow_id"], **{CONF_DELAY_REPAY_ENABLED: True}
        )
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"],
            user_input={
                CONF_DELAY_REPAY_THRESHOLDS: "30,60",
                CONF_DELAY_REPAY_OPERATORS: "",
                CONF_DELAY_REPAY_CLAIM_WINDOW_DAYS: 14,
            },
        )
        with patch.object(
            hass.config_entries.flow,
            "async_init",
            wraps=hass.config_entries.flow.async_init,
        ) as mock_init:
            await hass.config_entries.flow.async_configure(
                result["flow_id"], user_input={CONF_ADD_RETURN_JOURNEY: True}
            )
        reverse = mock_init.call_args.kwargs["data"]
        assert reverse[CONF_DELAY_REPAY_ENABLED] is True
        assert reverse[CONF_DELAY_REPAY_THRESHOLDS] == "30,60"
        assert reverse[CONF_DELAY_REPAY_CLAIM_WINDOW_DAYS] == 14

    async def test_return_journey_inherits_operator_filter(self, hass: HomeAssistant):
        """The reverse commute copies the operator filter."""
        result = await self._complete_flow_to_settings(hass, None)
        result = await self._submit_settings(
            hass, result["flow_id"], **{CONF_OPERATOR_FILTER: ["GW"]}
        )
        with patch.object(
            hass.config_entries.flow,
            "async_init",
            wraps=hass.config_entries.flow.async_init,
        ) as mock_init:
            await hass.config_entries.flow.async_configure(
                result["flow_id"], user_input={CONF_ADD_RETURN_JOURNEY: True}
            )
        assert mock_init.call_args.kwargs["data"][CONF_OPERATOR_FILTER] == ["GW"]

    async def test_return_journey_step_offered_when_reverse_missing(
        self, hass: HomeAssistant
    ):
        """Return journey form is shown when the reverse route doesn't exist."""
        result = await self._complete_flow_to_settings(hass, None)
        result = await self._submit_settings(hass, result["flow_id"])

        assert result["type"] == data_entry_flow.FlowResultType.FORM
        assert result["step_id"] == "return_journey"

    async def test_return_journey_step_skipped_when_reverse_exists(
        self, hass: HomeAssistant
    ):
        """Return journey form is skipped when the reverse route already exists."""
        from pytest_homeassistant_custom_component.common import MockConfigEntry

        reverse_entry = MockConfigEntry(
            domain=DOMAIN,
            data={},
            unique_id="RDG_PAD",
        )
        reverse_entry.add_to_hass(hass)

        result = await self._complete_flow_to_settings(hass, None)
        result = await self._submit_settings(hass, result["flow_id"])

        # Should skip return_journey and create entry directly
        assert result["type"] == data_entry_flow.FlowResultType.CREATE_ENTRY

    async def test_return_journey_accepted_schedules_reverse_flow(
        self, hass: HomeAssistant
    ):
        """Accepting the offer schedules creation of the reverse commute."""
        result = await self._complete_flow_to_settings(hass, None)
        result = await self._submit_settings(hass, result["flow_id"])
        assert result["step_id"] == "return_journey"

        with patch.object(
            hass.config_entries.flow,
            "async_init",
            wraps=hass.config_entries.flow.async_init,
        ) as mock_init:
            result = await hass.config_entries.flow.async_configure(
                result["flow_id"],
                user_input={CONF_ADD_RETURN_JOURNEY: True},
            )

        assert result["type"] == data_entry_flow.FlowResultType.CREATE_ENTRY
        assert mock_init.call_count == 1
        call_args = mock_init.call_args
        assert call_args.args[0] == DOMAIN
        assert call_args.kwargs["context"]["source"] == config_entries.SOURCE_IMPORT
        reverse_data = call_args.kwargs["data"]
        assert reverse_data[CONF_ORIGIN] == "RDG"
        assert reverse_data[CONF_DESTINATION] == "PAD"
        assert reverse_data[CONF_COMMUTE_NAME] == "Reading to London Paddington"
        assert reverse_data[CONF_NIGHT_UPDATES] is False

    async def test_return_journey_declined_creates_only_primary(
        self, hass: HomeAssistant
    ):
        """Declining the offer creates only the primary entry."""
        result = await self._complete_flow_to_settings(hass, None)
        result = await self._submit_settings(hass, result["flow_id"])
        assert result["step_id"] == "return_journey"

        with patch.object(
            hass.config_entries.flow,
            "async_init",
            wraps=hass.config_entries.flow.async_init,
        ) as mock_init:
            result = await hass.config_entries.flow.async_configure(
                result["flow_id"],
                user_input={CONF_ADD_RETURN_JOURNEY: False},
            )

        assert result["type"] == data_entry_flow.FlowResultType.CREATE_ENTRY
        mock_init.assert_not_called()

    async def test_duplicate_route_aborts(self, hass: HomeAssistant, mock_config_entry):
        """Test that duplicate routes are detected and abort."""
        mock_config_entry.add_to_hass(hass)

        # Step 1: User (API key) - reuses existing
        result = await hass.config_entries.flow.async_init(
            DOMAIN, context={"source": config_entries.SOURCE_USER}
        )

        # Step 2: Stations - same as existing
        with patch(
            "custom_components.my_rail_commute.config_flow.validate_stations",
            return_value={
                "origin_name": "London Paddington",
                "destination_name": "Reading",
            },
        ):
            result = await hass.config_entries.flow.async_configure(
                result["flow_id"],
                user_input={CONF_ORIGIN: "PAD", CONF_DESTINATION: "RDG"},
            )

        # Step 3: Decline adding a connecting leg
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"],
            user_input={CONF_ADD_LEG: False},
        )

        # Step 4: Settings - should abort due to duplicate unique_id
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"],
            user_input={
                CONF_COMMUTE_NAME: "Test",
                CONF_TIME_WINDOW: 60,
                CONF_NUM_SERVICES: 3,
            },
        )

        assert result["type"] == data_entry_flow.FlowResultType.ABORT
        assert result["reason"] == "already_configured"

class TestOptionsFlow:
    """Tests for the options flow."""

    async def test_options_flow_init(self, hass: HomeAssistant, mock_config_entry):
        """Test options flow initialization."""
        # Add the config entry to hass
        mock_config_entry.add_to_hass(hass)

        # Use Home Assistant's proper options flow initialization
        result = await hass.config_entries.options.async_init(mock_config_entry.entry_id)

        assert result["type"] == data_entry_flow.FlowResultType.MENU
        assert result["step_id"] == "init"
        assert result["menu_options"] == [
            "trains",
            "disruption",
            "leave_by",
            "delay_repay",
            "save",
        ]

    async def test_options_flow_update(self, hass: HomeAssistant, mock_config_entry):
        """Test updating options."""
        # Add the config entry to hass
        mock_config_entry.add_to_hass(hass)

        # Initialize the options flow properly through Home Assistant
        result = await hass.config_entries.options.async_init(mock_config_entry.entry_id)

        # Configure the options
        result = await submit_options(
            hass,
            result["flow_id"],
            user_input={
                CONF_TIME_WINDOW: 90,
                CONF_NUM_SERVICES: 5,
                CONF_NIGHT_UPDATES: False,
                CONF_SEVERE_DELAY_THRESHOLD: 20,
                CONF_MAJOR_DELAY_THRESHOLD: 12,
                CONF_MINOR_DELAY_THRESHOLD: 5,
            },
        )

        assert result["type"] == data_entry_flow.FlowResultType.CREATE_ENTRY
        assert result["data"][CONF_TIME_WINDOW] == 90
        assert result["data"][CONF_NUM_SERVICES] == 5
        assert result["data"][CONF_NIGHT_UPDATES] is False
        assert result["data"][CONF_SEVERE_DELAY_THRESHOLD] == 20
        assert result["data"][CONF_MAJOR_DELAY_THRESHOLD] == 12
        assert result["data"][CONF_MINOR_DELAY_THRESHOLD] == 5

    async def test_options_flow_offers_and_saves_the_product_keys(
        self, hass: HomeAssistant, mock_config_entry
    ):
        """The arrival board and service details keys can be added later."""
        mock_config_entry.add_to_hass(hass)
        result = await hass.config_entries.options.async_init(
            mock_config_entry.entry_id
        )
        result = await open_options_page(hass, result["flow_id"], "delay_repay")
        result = await hass.config_entries.options.async_configure(
            result["flow_id"], user_input={CONF_DELAY_REPAY_ENABLED: True}
        )
        assert result["step_id"] == "delay_repay_details"
        keys = {str(k) for k in result["data_schema"].schema}
        assert CONF_ARRIVAL_API_KEY in keys
        assert CONF_SERVICE_DETAILS_API_KEY in keys

        with (
            patch(
                "custom_components.my_rail_commute.config_flow.validate_arrival_api_key",
                new=AsyncMock(return_value=True),
            ) as arrival,
            patch(
                "custom_components.my_rail_commute.config_flow.validate_service_details_api_key",
                new=AsyncMock(return_value=True),
            ),
        ):
            result = await hass.config_entries.options.async_configure(
                result["flow_id"],
                user_input={
                    CONF_ARRIVAL_API_KEY: "arrival-key",
                    CONF_SERVICE_DETAILS_API_KEY: "details-key",
                },
            )
        result = await open_options_page(hass, result["flow_id"], "save")
        arrival.assert_awaited_once_with(hass, "arrival-key")
        assert result["type"] == data_entry_flow.FlowResultType.CREATE_ENTRY
        assert result["data"][CONF_ARRIVAL_API_KEY] == "arrival-key"
        assert result["data"][CONF_SERVICE_DETAILS_API_KEY] == "details-key"

    async def test_options_flow_rejects_a_bad_key(
        self, hass: HomeAssistant, mock_config_entry
    ):
        """A rejected key keeps the form open with the error on that field."""
        mock_config_entry.add_to_hass(hass)
        result = await hass.config_entries.options.async_init(
            mock_config_entry.entry_id
        )
        with patch(
            "custom_components.my_rail_commute.config_flow.validate_arrival_api_key",
            new=AsyncMock(side_effect=AuthenticationError("no")),
        ):
            result = await submit_options(
                hass,
                result["flow_id"],
                user_input={
                    **self._BASE_OPTIONS,
                    CONF_DELAY_REPAY_ENABLED: True,
                    CONF_ARRIVAL_API_KEY: "bad",
                },
            )
        assert result["type"] == data_entry_flow.FlowResultType.FORM
        assert result["errors"] == {CONF_ARRIVAL_API_KEY: "invalid_arrival_auth"}

    async def test_options_flow_does_not_revalidate_an_unchanged_key(
        self, hass: HomeAssistant, mock_config_entry
    ):
        """Saving other options does not call the API for a stored key."""
        mock_config_entry.add_to_hass(hass)
        hass.config_entries.async_update_entry(
            mock_config_entry, options={CONF_ARRIVAL_API_KEY: "stored"}
        )
        result = await hass.config_entries.options.async_init(
            mock_config_entry.entry_id
        )
        with patch(
            "custom_components.my_rail_commute.config_flow.validate_arrival_api_key",
            new=AsyncMock(),
        ) as arrival:
            result = await submit_options(
                hass,
                result["flow_id"],
                user_input={
                    **self._BASE_OPTIONS,
                    CONF_DELAY_REPAY_ENABLED: True,
                    CONF_ARRIVAL_API_KEY: "stored",
                },
            )
        arrival.assert_not_awaited()
        assert result["data"][CONF_ARRIVAL_API_KEY] == "stored"

    async def test_options_flow_shows_a_key_held_by_another_commute(
        self, hass: HomeAssistant, mock_config_entry
    ):
        """The shared key is the default, so it only needs entering once."""
        from pytest_homeassistant_custom_component.common import MockConfigEntry

        MockConfigEntry(
            domain=DOMAIN,
            data={CONF_API_KEY: "k", CONF_ARRIVAL_API_KEY: "shared"},
            unique_id="OTHER",
        ).add_to_hass(hass)
        mock_config_entry.add_to_hass(hass)
        result = await hass.config_entries.options.async_init(
            mock_config_entry.entry_id
        )
        result = await open_options_page(hass, result["flow_id"], "delay_repay")
        result = await hass.config_entries.options.async_configure(
            result["flow_id"], user_input={CONF_DELAY_REPAY_ENABLED: True}
        )
        defaults = {
            str(k): k.default() for k in result["data_schema"].schema if hasattr(k, "default") and k.default is not vol.UNDEFINED
        }
        assert defaults[CONF_ARRIVAL_API_KEY] == "shared"

    _BASE_OPTIONS = {
        CONF_TIME_WINDOW: 60,
        CONF_NUM_SERVICES: 3,
        CONF_NIGHT_UPDATES: False,
        CONF_SEVERE_DELAY_THRESHOLD: 20,
        CONF_MAJOR_DELAY_THRESHOLD: 12,
        CONF_MINOR_DELAY_THRESHOLD: 5,
    }

class TestHaversineDistance:
    """Tests for the haversine distance calculation helper."""

    def test_zero_distance_same_point(self):
        """Distance between a point and itself is zero."""
        dist = _haversine_miles(51.5154, -0.17546, 51.5154, -0.17546)
        assert dist == pytest.approx(0.0, abs=0.001)

    def test_known_distance_paddington_to_reading(self):
        """London Paddington to Reading is roughly 36 miles."""
        # PAD: 51.5154, -0.17546 / RDG: 51.4585, -0.9723
        dist = _haversine_miles(51.5154, -0.17546, 51.4585, -0.9723)
        assert 34.0 < dist < 38.0

    def test_symmetry(self):
        """Distance A→B equals distance B→A."""
        d_ab = _haversine_miles(51.5154, -0.17546, 51.4585, -0.9723)
        d_ba = _haversine_miles(51.4585, -0.9723, 51.5154, -0.17546)
        assert d_ab == pytest.approx(d_ba, rel=1e-6)


class TestFindNearbyStations:
    """Tests for the _find_nearby_stations method."""

    # London Paddington: reference home location
    HOME_LAT = 51.5154
    HOME_LON = -0.17546

    # Station at exactly the home location (~0 miles)
    STATION_AT_HOME = {"crs": "PAD", "name": "London Paddington", "lat": 51.5154, "lon": -0.17546}
    # Station ~2 miles south (within 5 miles)
    # lat 51.5154 - 0.029° ≈ 2 miles south
    STATION_2_MILES = {"crs": "TS2", "name": "Test Station 2 Miles", "lat": 51.4864, "lon": -0.17546}
    # Station ~6 miles south (within 10 miles but outside 5 miles)
    # lat 51.5154 - 0.087° ≈ 6 miles south
    STATION_6_MILES = {"crs": "TST", "name": "Test Station", "lat": 51.4284, "lon": -0.17546}
    # Reading: ~35 miles away (well beyond 10 miles)
    STATION_FAR = {"crs": "RDG", "name": "Reading", "lat": 51.4585, "lon": -0.9723}

    async def test_returns_empty_when_location_is_zero(self, hass: HomeAssistant):
        """Returns empty list when HA home location is (0, 0) — i.e. not configured."""
        hass.config.latitude = 0.0
        hass.config.longitude = 0.0

        flow = NationalRailCommuteConfigFlow()
        flow.hass = hass
        result = await flow._find_nearby_stations()

        assert result == []

    async def test_returns_stations_within_5_miles(self, hass: HomeAssistant):
        """Only stations within the 5-mile minimum radius are returned."""
        hass.config.latitude = self.HOME_LAT
        hass.config.longitude = self.HOME_LON

        with patch(
            "custom_components.my_rail_commute.config_flow._load_station_data",
            return_value=[self.STATION_AT_HOME, self.STATION_6_MILES, self.STATION_FAR],
        ):
            flow = NationalRailCommuteConfigFlow()
            flow.hass = hass
            result = await flow._find_nearby_stations()

        assert len(result) == 1
        _, station = result[0]
        assert station["crs"] == "PAD"

    async def test_expands_to_10_miles_when_none_within_5(self, hass: HomeAssistant):
        """Expands to 10-mile max radius when no stations are within 5 miles."""
        hass.config.latitude = self.HOME_LAT
        hass.config.longitude = self.HOME_LON

        with patch(
            "custom_components.my_rail_commute.config_flow._load_station_data",
            return_value=[self.STATION_6_MILES, self.STATION_FAR],
        ):
            flow = NationalRailCommuteConfigFlow()
            flow.hass = hass
            result = await flow._find_nearby_stations()

        assert len(result) == 1
        _, station = result[0]
        assert station["crs"] == "TST"

    async def test_returns_empty_when_nothing_within_10_miles(self, hass: HomeAssistant):
        """Returns empty list when no stations are within the 10-mile maximum."""
        hass.config.latitude = self.HOME_LAT
        hass.config.longitude = self.HOME_LON

        with patch(
            "custom_components.my_rail_commute.config_flow._load_station_data",
            return_value=[self.STATION_FAR],
        ):
            flow = NationalRailCommuteConfigFlow()
            flow.hass = hass
            result = await flow._find_nearby_stations()

        assert result == []

    async def test_results_sorted_nearest_first(self, hass: HomeAssistant):
        """Returned stations are sorted by distance, nearest first."""
        hass.config.latitude = self.HOME_LAT
        hass.config.longitude = self.HOME_LON

        with patch(
            "custom_components.my_rail_commute.config_flow._load_station_data",
            # Provide farther station first to confirm sorting reorders them
            return_value=[self.STATION_2_MILES, self.STATION_AT_HOME],
        ):
            flow = NationalRailCommuteConfigFlow()
            flow.hass = hass
            result = await flow._find_nearby_stations()

        assert len(result) == 2
        assert result[0][1]["crs"] == "PAD"   # nearest (~0 miles) first
        assert result[1][1]["crs"] == "TS2"   # further (~2 miles) second

    async def test_handles_station_data_load_failure(self, hass: HomeAssistant):
        """Returns empty list gracefully if station data file cannot be read."""
        hass.config.latitude = self.HOME_LAT
        hass.config.longitude = self.HOME_LON

        with patch(
            "custom_components.my_rail_commute.config_flow._load_station_data",
            side_effect=OSError("File not found"),
        ):
            flow = NationalRailCommuteConfigFlow()
            flow.hass = hass
            result = await flow._find_nearby_stations()

        assert result == []


class TestStationsStepLocationBased:
    """Integration tests for the stations step with location-based lookup."""

    # Station ~6 miles from Paddington (between 5 and 10 miles)
    NEARBY_STATION = {"crs": "TST", "name": "Test Station", "lat": 51.4284, "lon": -0.17546}
    # Station at home location
    STATION_AT_HOME = {"crs": "PAD", "name": "London Paddington", "lat": 51.5154, "lon": -0.17546}

    async def _init_flow_to_stations(self, hass: HomeAssistant):
        """Helper: start flow and advance past the API key step."""
        with patch(
            "custom_components.my_rail_commute.config_flow.validate_api_key",
            return_value={"title": "My Rail Commute"},
        ):
            return await hass.config_entries.flow.async_init(
                DOMAIN,
                context={"source": config_entries.SOURCE_USER},
                data={CONF_API_KEY: "valid_key"},
            )

    async def test_nearby_stations_used_as_origin_dropdown(self, hass: HomeAssistant):
        """SelectSelector is used for origin when nearby stations are found."""
        from homeassistant.helpers.selector import SelectSelector

        hass.config.latitude = 51.5154
        hass.config.longitude = -0.17546

        with patch(
            "custom_components.my_rail_commute.config_flow._load_station_data",
            return_value=[self.STATION_AT_HOME],
        ):
            result = await self._init_flow_to_stations(hass)

        assert result["step_id"] == "stations"
        # Inspect the schema: origin field should be a SelectSelector
        schema_mapping = result["data_schema"].schema
        origin_validator = next(
            v for k, v in schema_mapping.items() if str(k) == CONF_ORIGIN
        )
        assert isinstance(origin_validator, SelectSelector)

    async def test_manual_text_input_when_no_location_set(self, hass: HomeAssistant):
        """Plain text str is used for origin when HA home location is (0, 0)."""
        hass.config.latitude = 0.0
        hass.config.longitude = 0.0

        result = await self._init_flow_to_stations(hass)

        assert result["step_id"] == "stations"
        schema_mapping = result["data_schema"].schema
        origin_validator = next(
            v for k, v in schema_mapping.items() if str(k) == CONF_ORIGIN
        )
        assert origin_validator is str

    async def test_manual_text_input_when_no_nearby_stations(self, hass: HomeAssistant):
        """Plain text str is used for origin when no stations are within 10 miles."""
        hass.config.latitude = 51.5154
        hass.config.longitude = -0.17546

        far_stations = [{"crs": "MAN", "name": "Manchester Piccadilly", "lat": 53.4777, "lon": -2.2309}]

        with patch(
            "custom_components.my_rail_commute.config_flow._load_station_data",
            return_value=far_stations,
        ):
            result = await self._init_flow_to_stations(hass)

        assert result["step_id"] == "stations"
        schema_mapping = result["data_schema"].schema
        origin_validator = next(
            v for k, v in schema_mapping.items() if str(k) == CONF_ORIGIN
        )
        assert origin_validator is str

    async def test_station_selection_from_dropdown_proceeds(self, hass: HomeAssistant):
        """Selecting a CRS from the dropdown validates and proceeds to settings."""
        hass.config.latitude = 51.5154
        hass.config.longitude = -0.17546

        with patch(
            "custom_components.my_rail_commute.config_flow._load_station_data",
            return_value=[self.STATION_AT_HOME],
        ):
            result = await self._init_flow_to_stations(hass)

        with patch(
            "custom_components.my_rail_commute.config_flow.validate_stations",
            return_value={"origin_name": "London Paddington", "destination_name": "Reading"},
        ):
            result = await hass.config_entries.flow.async_configure(
                result["flow_id"],
                user_input={CONF_ORIGIN: "PAD", CONF_DESTINATION: "RDG"},
            )

        result = await hass.config_entries.flow.async_configure(
            result["flow_id"],
            user_input={CONF_ADD_LEG: False},
        )

        assert result["type"] == data_entry_flow.FlowResultType.FORM
        assert result["step_id"] == "settings"

    async def test_custom_crs_entry_in_dropdown_proceeds(self, hass: HomeAssistant):
        """Typing a custom CRS code in the SelectSelector (custom_value=True) works."""
        hass.config.latitude = 51.5154
        hass.config.longitude = -0.17546

        with patch(
            "custom_components.my_rail_commute.config_flow._load_station_data",
            return_value=[self.STATION_AT_HOME],
        ):
            result = await self._init_flow_to_stations(hass)

        with patch(
            "custom_components.my_rail_commute.config_flow.validate_stations",
            return_value={"origin_name": "Manchester Piccadilly", "destination_name": "Leeds"},
        ):
            # User types a custom CRS not in the nearby list
            result = await hass.config_entries.flow.async_configure(
                result["flow_id"],
                user_input={CONF_ORIGIN: "MAN", CONF_DESTINATION: "LDS"},
            )

        result = await hass.config_entries.flow.async_configure(
            result["flow_id"],
            user_input={CONF_ADD_LEG: False},
        )

        assert result["type"] == data_entry_flow.FlowResultType.FORM
        assert result["step_id"] == "settings"

    async def test_origin_crs_normalised_to_uppercase(self, hass: HomeAssistant):
        """Origin CRS code entered in lowercase is normalised to uppercase."""
        hass.config.latitude = 0.0
        hass.config.longitude = 0.0

        result = await self._init_flow_to_stations(hass)

        with patch(
            "custom_components.my_rail_commute.config_flow.validate_stations",
            return_value={"origin_name": "London Paddington", "destination_name": "Reading"},
        ) as mock_validate:
            await hass.config_entries.flow.async_configure(
                result["flow_id"],
                user_input={CONF_ORIGIN: "pad", CONF_DESTINATION: "rdg"},
            )

        call_args = mock_validate.call_args
        assert call_args.args[2] == "PAD"   # origin normalised
        assert call_args.args[3] == "rdg"   # destination passed as-is to validate_stations
