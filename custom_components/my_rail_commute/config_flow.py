"""Config flow for My Rail Commute integration."""
from __future__ import annotations

from collections.abc import Callable
import json
import logging
import math
from pathlib import Path
from typing import Any

from homeassistant import config_entries
from homeassistant.const import CONF_API_KEY
from homeassistant.core import HomeAssistant, callback
from homeassistant.data_entry_flow import FlowResult
from homeassistant.helpers import selector
from homeassistant.helpers.aiohttp_client import async_get_clientsession
import voluptuous as vol

from .api import (
    AuthenticationError,
    InvalidStationError,
    NationalRailAPI,
    NationalRailAPIError,
)
from .const import (
    CONF_ADD_LEG,
    CONF_ADD_RETURN_JOURNEY,
    CONF_ALL_DEPARTURES,
    CONF_ARRIVAL_API_KEY,
    CONF_COMMUTE_NAME,
    CONF_DELAY_REPAY_CLAIM_WINDOW_DAYS,
    CONF_DELAY_REPAY_ENABLED,
    CONF_DELAY_REPAY_OPERATORS,
    CONF_DELAY_REPAY_THRESHOLDS,
    CONF_DEPARTED_TRAIN_GRACE_PERIOD,
    CONF_DESTINATION,
    CONF_DISRUPTION_MULTIPLE_DELAY,
    CONF_DISRUPTION_SINGLE_DELAY,
    CONF_FAVOURITE_TRAINS,
    CONF_LEAVE_BUFFER,
    CONF_LEAVE_BY_ENABLED,
    CONF_LEG_DESTINATION,
    CONF_LEGS,
    CONF_MAJOR_DELAY_THRESHOLD,
    CONF_MIN_CONNECTION_TIME,
    CONF_MINOR_DELAY_THRESHOLD,
    CONF_NIGHT_UPDATES,
    CONF_NUM_SERVICES,
    CONF_ONLY_CATCHABLE_SERVICES,
    CONF_OPERATOR_FILTER,
    CONF_ORIGIN,
    CONF_SERVICE_DETAILS_API_KEY,
    CONF_SEVERE_DELAY_THRESHOLD,
    CONF_TIME_WINDOW,
    CONF_TRAVEL_TIME_ENTITY,
    CONF_WALK_TIME,
    DEFAULT_DELAY_REPAY_CLAIM_WINDOW_DAYS,
    DEFAULT_DELAY_REPAY_THRESHOLDS,
    DEFAULT_DEPARTED_TRAIN_GRACE_PERIOD,
    DEFAULT_LEAVE_BUFFER,
    DEFAULT_MAJOR_DELAY_THRESHOLD,
    DEFAULT_MIN_CONNECTION_TIME,
    DEFAULT_MINOR_DELAY_THRESHOLD,
    DEFAULT_NAME,
    DEFAULT_NIGHT_UPDATES,
    DEFAULT_NUM_SERVICES,
    DEFAULT_SEVERE_DELAY_THRESHOLD,
    DEFAULT_TIME_WINDOW,
    DEFAULT_WALK_TIME,
    DOMAIN,
    LOCATION_SEARCH_MAX_RADIUS_MILES,
    LOCATION_SEARCH_MIN_RADIUS_MILES,
    MAX_CONNECTION_TIME,
    MAX_DELAY_REPAY_CLAIM_WINDOW_DAYS,
    MAX_DELAY_THRESHOLD,
    MAX_GRACE_PERIOD,
    MAX_LEAVE_BUFFER,
    MAX_NUM_SERVICES,
    MAX_TIME_WINDOW,
    MAX_WALK_TIME,
    MIN_CONNECTION_TIME,
    MIN_DELAY_REPAY_CLAIM_WINDOW_DAYS,
    MIN_DELAY_THRESHOLD,
    MIN_GRACE_PERIOD,
    MIN_LEAVE_BUFFER,
    MIN_NUM_SERVICES,
    MIN_TIME_WINDOW,
    MIN_WALK_TIME,
)
from .coordinator import build_route_id
from .delay_repay.schemes import build_scheme_set
from .favourites import parse_favourite_trains
from .keys import find_shared_key
from .operators import clean_operator_filter, operator_options

_LOGGER = logging.getLogger(__name__)


def _haversine_miles(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Calculate great-circle distance in miles using the haversine formula."""
    R = 3958.8  # Earth radius in miles
    dlat = math.radians(lat2 - lat1)
    dlon = math.radians(lon2 - lon1)
    a = (
        math.sin(dlat / 2) ** 2
        + math.cos(math.radians(lat1))
        * math.cos(math.radians(lat2))
        * math.sin(dlon / 2) ** 2
    )
    return R * 2 * math.asin(math.sqrt(a))


def _load_station_data() -> list[dict]:
    """Load UK station data from bundled JSON file (blocking I/O)."""
    data_path = Path(__file__).parent / "station_data.json"
    with open(data_path) as f:
        return json.load(f)


STEP_USER_DATA_SCHEMA = vol.Schema(
    {
        vol.Required(CONF_API_KEY): str,
    }
)


async def validate_api_key(hass: HomeAssistant, api_key: str) -> dict[str, Any]:
    """Validate the API key.

    Args:
        hass: Home Assistant instance
        api_key: API key to validate

    Returns:
        Dict with validation result

    Raises:
        AuthenticationError: If authentication fails
    """
    session = async_get_clientsession(hass)
    api = NationalRailAPI(api_key, session)

    await api.validate_api_key()

    return {"title": DEFAULT_NAME}


async def validate_arrival_api_key(hass: HomeAssistant, api_key: str) -> bool:
    """Validate an arrival board API key (a separate Rail Data product).

    Raises:
        AuthenticationError: If the key is rejected
        NationalRailAPIError: If the API cannot be reached
    """
    session = async_get_clientsession(hass)
    api = NationalRailAPI(api_key, session, arrival_api_key=api_key)
    return await api.validate_arrival_api_key()


async def validate_service_details_api_key(hass: HomeAssistant, api_key: str) -> bool:
    """Validate a service details API key (a separate Rail Data product).

    Raises:
        AuthenticationError: If the key is rejected
        NationalRailAPIError: If the API cannot be reached
    """
    session = async_get_clientsession(hass)
    api = NationalRailAPI(api_key, session, service_details_api_key=api_key)
    return await api.validate_service_details_api_key()


async def validate_product_keys(
    hass: HomeAssistant,
    user_input: dict[str, Any],
    current: dict[str, Any] | None = None,
) -> dict[str, str]:
    """Validate any newly entered arrival board / service details keys.

    Blank keys are fine (the feature just stays on forecasts) and keys equal
    to the stored value are not re-checked. Returns errors keyed by field.
    """
    current = current or {}
    errors: dict[str, str] = {}
    for conf_key, validator, auth_error in (
        (CONF_ARRIVAL_API_KEY, validate_arrival_api_key, "invalid_arrival_auth"),
        (
            CONF_SERVICE_DETAILS_API_KEY,
            validate_service_details_api_key,
            "invalid_service_details_auth",
        ),
    ):
        value = (user_input.get(conf_key) or "").strip()
        if not value or value == current.get(conf_key):
            continue
        try:
            await validator(hass, value)
        except AuthenticationError:
            errors[conf_key] = auth_error
        except NationalRailAPIError:
            errors[conf_key] = "cannot_connect"
    return errors


def _key_selector() -> selector.TextSelector:
    """Return a masked text box for an API key."""
    return selector.TextSelector(
        selector.TextSelectorConfig(type=selector.TextSelectorType.PASSWORD)
    )


async def validate_stations(
    hass: HomeAssistant,
    api_key: str,
    origin: str,
    destination: str,
) -> dict[str, str]:
    """Validate station codes.

    Args:
        hass: Home Assistant instance
        api_key: API key
        origin: Origin station CRS code
        destination: Destination station CRS code

    Returns:
        Dict with origin_name and destination_name

    Raises:
        InvalidStationError: If station codes are invalid
        ValueError: If stations are the same
    """
    session = async_get_clientsession(hass)
    api = NationalRailAPI(api_key, session)

    # Validate stations are different
    if origin.upper() == destination.upper():
        raise ValueError("Origin and destination must be different")

    # Validate both stations
    try:
        origin_name = await api.validate_station(origin)
    except InvalidStationError as err:
        raise InvalidStationError(str(err), field=CONF_ORIGIN) from err
    try:
        destination_name = await api.validate_station(destination)
    except InvalidStationError as err:
        raise InvalidStationError(str(err), field=CONF_DESTINATION) from err

    if not origin_name or not destination_name:
        raise InvalidStationError(
            "Could not validate station codes",
            field=CONF_ORIGIN if not origin_name else CONF_DESTINATION,
        )

    return {
        "origin_name": origin_name,
        "destination_name": destination_name,
    }


def validate_delay_thresholds(
    severe: int,
    major: int,
    minor: int,
) -> None:
    """Validate delay threshold values maintain proper hierarchy.

    Args:
        severe: Severe disruption threshold (minutes)
        major: Major delays threshold (minutes)
        minor: Minor delays threshold (minutes)

    Raises:
        ValueError: If thresholds don't maintain hierarchy (severe >= major >= minor >= 1)
    """
    if not (severe >= major >= minor >= MIN_DELAY_THRESHOLD):
        raise ValueError(
            f"Delay thresholds must maintain hierarchy: "
            f"severe ({severe}) >= major ({major}) >= minor ({minor}) >= {MIN_DELAY_THRESHOLD}"
        )


def _operator_selector(
    observed: dict[str, str] | None, selected: list[str]
) -> selector.SelectSelector:
    """Dropdown (multi-select) of the operators that can be shown."""
    choices = operator_options(observed, selected)
    return selector.SelectSelector(
        selector.SelectSelectorConfig(
            options=[
                selector.SelectOptionDict(value=code, label=f"{name} ({code})")
                for code, name in choices.items()
            ],
            multiple=True,
            mode=selector.SelectSelectorMode.DROPDOWN,
        )
    )


def _minutes_slider(
    minimum: int, maximum: int, step: int = 1
) -> selector.NumberSelector:
    """Return a slider for a number of minutes."""
    return selector.NumberSelector(
        selector.NumberSelectorConfig(
            min=minimum,
            max=maximum,
            step=step,
            unit_of_measurement="minutes",
            mode=selector.NumberSelectorMode.SLIDER,
        ),
    )


def _claim_window_selector() -> selector.NumberSelector:
    """Return a box for the Delay Repay claim window in days."""
    return selector.NumberSelector(
        selector.NumberSelectorConfig(
            min=MIN_DELAY_REPAY_CLAIM_WINDOW_DAYS,
            max=MAX_DELAY_REPAY_CLAIM_WINDOW_DAYS,
            step=1,
            unit_of_measurement="days",
            mode=selector.NumberSelectorMode.BOX,
        ),
    )


def _validate_favourites(user_input: dict[str, Any]) -> dict[str, str]:
    """Return an error if the favourite trains are not valid HH:MM times."""
    try:
        parse_favourite_trains(user_input.get(CONF_FAVOURITE_TRAINS))
    except ValueError as err:
        _LOGGER.error("Invalid favourite trains: %s", err)
        return {"base": "invalid_favourite_trains"}
    return {}


def _validate_thresholds(user_input: dict[str, Any]) -> dict[str, str]:
    """Return an error if the disruption thresholds break the hierarchy."""
    try:
        validate_delay_thresholds(
            user_input[CONF_SEVERE_DELAY_THRESHOLD],
            user_input[CONF_MAJOR_DELAY_THRESHOLD],
            user_input[CONF_MINOR_DELAY_THRESHOLD],
        )
    except ValueError as err:
        _LOGGER.error("Invalid delay thresholds: %s", err)
        return {"base": "invalid_thresholds"}
    return {}


def _validate_delay_repay_schemes(user_input: dict[str, Any]) -> dict[str, str]:
    """Return an error if the Delay Repay thresholds/overrides do not parse."""
    try:
        build_scheme_set(
            user_input.get(CONF_DELAY_REPAY_THRESHOLDS)
            or DEFAULT_DELAY_REPAY_THRESHOLDS,
            user_input.get(CONF_DELAY_REPAY_OPERATORS) or "",
        )
    except ValueError as err:
        _LOGGER.error("Invalid Delay Repay schemes: %s", err)
        return {"base": "invalid_delay_repay_schemes"}
    return {}


def _disruption_schema(get: Callable[[str, Any], Any]) -> dict[Any, Any]:
    """Fields for the disruption alerts page (``get`` supplies the defaults)."""
    return {
        vol.Required(
            CONF_SEVERE_DELAY_THRESHOLD,
            default=get(CONF_SEVERE_DELAY_THRESHOLD, DEFAULT_SEVERE_DELAY_THRESHOLD),
        ): _minutes_slider(MIN_DELAY_THRESHOLD, MAX_DELAY_THRESHOLD),
        vol.Required(
            CONF_MAJOR_DELAY_THRESHOLD,
            default=get(CONF_MAJOR_DELAY_THRESHOLD, DEFAULT_MAJOR_DELAY_THRESHOLD),
        ): _minutes_slider(MIN_DELAY_THRESHOLD, MAX_DELAY_THRESHOLD),
        vol.Required(
            CONF_MINOR_DELAY_THRESHOLD,
            default=get(CONF_MINOR_DELAY_THRESHOLD, DEFAULT_MINOR_DELAY_THRESHOLD),
        ): _minutes_slider(MIN_DELAY_THRESHOLD, MAX_DELAY_THRESHOLD),
        vol.Required(
            CONF_DEPARTED_TRAIN_GRACE_PERIOD,
            default=get(
                CONF_DEPARTED_TRAIN_GRACE_PERIOD, DEFAULT_DEPARTED_TRAIN_GRACE_PERIOD
            ),
        ): _minutes_slider(MIN_GRACE_PERIOD, MAX_GRACE_PERIOD),
        vol.Required(
            CONF_NIGHT_UPDATES,
            default=get(CONF_NIGHT_UPDATES, DEFAULT_NIGHT_UPDATES),
        ): selector.BooleanSelector(),
    }


def _delay_repay_details_schema(get: Callable[[str, Any], Any]) -> dict[Any, Any]:
    """Fields for the Delay Repay details page (API keys are added by the caller)."""
    return {
        vol.Optional(
            CONF_DELAY_REPAY_THRESHOLDS,
            default=get(CONF_DELAY_REPAY_THRESHOLDS, DEFAULT_DELAY_REPAY_THRESHOLDS),
        ): selector.TextSelector(),
        vol.Optional(
            CONF_DELAY_REPAY_OPERATORS,
            default=get(CONF_DELAY_REPAY_OPERATORS, ""),
        ): selector.TextSelector(selector.TextSelectorConfig(multiline=True)),
        vol.Required(
            CONF_DELAY_REPAY_CLAIM_WINDOW_DAYS,
            default=get(
                CONF_DELAY_REPAY_CLAIM_WINDOW_DAYS,
                DEFAULT_DELAY_REPAY_CLAIM_WINDOW_DAYS,
            ),
        ): _claim_window_selector(),
    }


def _connection_schema(get: Callable[[str, Any], Any]) -> dict[Any, Any]:
    """Multi-leg only fields for the trains-to-watch page."""
    return {
        vol.Required(
            CONF_MIN_CONNECTION_TIME,
            default=get(CONF_MIN_CONNECTION_TIME, DEFAULT_MIN_CONNECTION_TIME),
        ): _minutes_slider(MIN_CONNECTION_TIME, MAX_CONNECTION_TIME),
        vol.Required(
            CONF_ONLY_CATCHABLE_SERVICES,
            default=get(CONF_ONLY_CATCHABLE_SERVICES, False),
        ): selector.BooleanSelector(),
    }


class NationalRailCommuteConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    """Handle a config flow for My Rail Commute."""

    VERSION = 1

    def __init__(self) -> None:
        """Initialize the config flow."""
        self._api_key: str | None = None
        self._origin: str | None = None
        self._destination: str | None = None
        self._origin_name: str | None = None
        self._destination_name: str | None = None
        self._all_departures: bool = False
        self._commute_name: str | None = None
        self._time_window: int | None = None
        self._num_services: int | None = None
        self._night_updates: bool | None = None
        self._severe_delay_threshold: int | None = None
        self._major_delay_threshold: int | None = None
        self._minor_delay_threshold: int | None = None
        self._departed_train_grace_period: int | None = None
        self._min_connection_time: int | None = None
        self._only_catchable_services: bool = False
        self._favourite_trains: str = ""
        self._operator_filter: list[str] = []
        self._delay_repay_enabled: bool = False
        self._delay_repay_settings: dict[str, Any] = {}
        self._nearby_stations: list[tuple[float, dict]] | None = None
        self._legs: list[dict[str, Any]] = []
        self._leg_names: list[dict[str, str]] = []
        self._current_point: str | None = None
        self._current_point_name: str | None = None

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> FlowResult:
        """Handle the initial step - API key input.

        Args:
            user_input: User input data

        Returns:
            FlowResult for next step or errors
        """
        # Check if we already have an existing config entry with an API key
        existing_entries = self._async_current_entries()
        if existing_entries:
            # Reuse API key from existing entry
            existing_api_key = existing_entries[0].data.get(CONF_API_KEY)
            if existing_api_key:
                _LOGGER.debug("Reusing API key from existing integration")
                self._api_key = existing_api_key
                return await self.async_step_stations()

        errors: dict[str, str] = {}

        if user_input is not None:
            try:
                await validate_api_key(self.hass, user_input[CONF_API_KEY])

                self._api_key = user_input[CONF_API_KEY]

                return await self.async_step_stations()

            except AuthenticationError:
                errors["base"] = "invalid_auth"
            except NationalRailAPIError:
                errors["base"] = "cannot_connect"
            except Exception:  # pylint: disable=broad-except
                _LOGGER.exception("Unexpected exception")
                errors["base"] = "unknown"

        return self.async_show_form(
            step_id="user",
            data_schema=STEP_USER_DATA_SCHEMA,
            errors=errors,
            description_placeholders={
                "signup_url": "https://raildata.org.uk/",
            },
        )

    async def _find_nearby_stations(self) -> list[tuple[float, dict]]:
        """Find UK rail stations near the HA home location.

        Searches within LOCATION_SEARCH_MIN_RADIUS_MILES first. If no stations
        are found, expands the search up to LOCATION_SEARCH_MAX_RADIUS_MILES.

        Returns:
            List of (distance_miles, station_dict) tuples sorted by distance,
            or an empty list if HA location is not set or no stations are found.
        """
        home_lat = self.hass.config.latitude
        home_lon = self.hass.config.longitude

        if not home_lat and not home_lon:
            return []

        try:
            stations = await self.hass.async_add_executor_job(_load_station_data)
        except (OSError, ValueError):
            _LOGGER.warning("Could not load station data for location-based lookup")
            return []

        with_distances = [
            (_haversine_miles(home_lat, home_lon, s["lat"], s["lon"]), s)
            for s in stations
        ]

        nearby_min = sorted(
            [(d, s) for d, s in with_distances if d <= LOCATION_SEARCH_MIN_RADIUS_MILES],
            key=lambda x: x[0],
        )
        if nearby_min:
            return nearby_min

        return sorted(
            [(d, s) for d, s in with_distances if d <= LOCATION_SEARCH_MAX_RADIUS_MILES],
            key=lambda x: x[0],
        )

    async def async_step_stations(
        self, user_input: dict[str, Any] | None = None
    ) -> FlowResult:
        """Handle station configuration step.

        For origin, nearby stations (within 5–10 miles of the HA home location)
        are presented as a dropdown. The user may also type a CRS code directly.
        Destination is always a free-text CRS code entry.

        Args:
            user_input: User input data

        Returns:
            FlowResult for next step or errors
        """
        errors: dict[str, str] = {}

        # Discover nearby stations once on first visit to this step
        if self._nearby_stations is None:
            self._nearby_stations = await self._find_nearby_stations()

        if user_input is not None:
            try:
                origin = user_input[CONF_ORIGIN].strip().upper()
                all_departures = bool(user_input.get(CONF_ALL_DEPARTURES, False))

                if all_departures:
                    # Validate only the origin station
                    session = async_get_clientsession(self.hass)
                    api = NationalRailAPI(self._api_key, session)
                    try:
                        origin_name = await api.validate_station(origin)
                    except InvalidStationError as err:
                        raise InvalidStationError(str(err), field=CONF_ORIGIN) from err
                    if not origin_name:
                        raise InvalidStationError(
                            "Could not validate origin station", field=CONF_ORIGIN
                        )

                    self._origin = origin
                    self._destination = None
                    self._origin_name = origin_name
                    self._destination_name = None
                    self._all_departures = True
                    self._legs = [{"origin": self._origin, "destination": None}]
                    self._leg_names = [
                        {"origin_name": self._origin_name, "destination_name": None}
                    ]
                    self._current_point = None
                    self._current_point_name = None
                else:
                    destination = user_input.get(CONF_DESTINATION, "").strip()
                    if not destination:
                        errors[CONF_DESTINATION] = "required"
                        raise ValueError("destination_required")

                    # Validate both stations (destination passed as-is, matching original behaviour)
                    station_info = await validate_stations(
                        self.hass, self._api_key, origin, destination
                    )

                    self._origin = origin
                    self._destination = destination.upper()  # normalise after validation
                    self._origin_name = station_info["origin_name"]
                    self._destination_name = station_info["destination_name"]
                    self._all_departures = False
                    # The itinerary is built up as connecting legs are added below;
                    # origin and destination stay fixed as the journey's endpoints.
                    self._legs = []
                    self._leg_names = []
                    self._current_point = self._origin
                    self._current_point_name = self._origin_name

                if self._all_departures:
                    return await self.async_step_settings()

                return await self.async_step_add_leg()

            except ValueError as err:
                if "destination_required" not in str(err):
                    errors["base"] = "same_station"
            except InvalidStationError as err:
                if err.field == CONF_ORIGIN:
                    errors[CONF_ORIGIN] = "invalid_origin"
                elif err.field == CONF_DESTINATION:
                    errors[CONF_DESTINATION] = "invalid_destination"
                else:
                    errors["base"] = "invalid_station"
            except AuthenticationError:
                errors["base"] = "invalid_auth"
            except NationalRailAPIError:
                errors["base"] = "cannot_connect"
            except Exception:  # pylint: disable=broad-except
                _LOGGER.exception("Unexpected exception")
                errors["base"] = "unknown"

        # Build origin field: dropdown of nearby stations (with manual entry
        # fallback via custom_value=True), or plain text if none found
        if self._nearby_stations:
            origin_field = selector.SelectSelector(
                selector.SelectSelectorConfig(
                    options=[
                        selector.SelectOptionDict(
                            value=s["crs"],
                            label=f"{s['name']} ({dist:.1f} mi)",
                        )
                        for dist, s in self._nearby_stations
                    ],
                    custom_value=True,
                    mode=selector.SelectSelectorMode.LIST,
                )
            )
        else:
            origin_field = str

        data_schema = vol.Schema(
            {
                vol.Required(CONF_ORIGIN): origin_field,
                vol.Optional(CONF_ALL_DEPARTURES, default=False): selector.BooleanSelector(),
                vol.Optional(CONF_DESTINATION): str,
            }
        )

        return self.async_show_form(
            step_id="stations",
            data_schema=data_schema,
            errors=errors,
        )

    async def async_step_add_leg(
        self, user_input: dict[str, Any] | None = None
    ) -> FlowResult:
        """Offer to insert a connecting leg (a change of train) into the journey.

        The origin and destination chosen in the stations step stay fixed as
        the journey's endpoints. Each accepted station here is inserted as an
        interchange between the last confirmed point and that destination.
        Declining closes the itinerary with a final leg to the destination.

        Args:
            user_input: User input data

        Returns:
            FlowResult for the next add_leg prompt or the settings step
        """
        errors: dict[str, str] = {}

        if user_input is not None:
            if not user_input.get(CONF_ADD_LEG, False):
                # Close the chain with a final leg from the last confirmed
                # point (origin, if no interchanges were inserted) to the
                # fixed destination.
                self._legs.append(
                    {"origin": self._current_point, "destination": self._destination}
                )
                return await self.async_step_settings()

            try:
                new_station = user_input.get(CONF_LEG_DESTINATION, "").strip()
                if not new_station:
                    errors[CONF_LEG_DESTINATION] = "required"
                    raise ValueError("destination_required")

                if new_station.strip().upper() == self._destination:
                    errors[CONF_LEG_DESTINATION] = "same_as_destination"
                    raise ValueError("same_as_destination")

                station_info = await validate_stations(
                    self.hass, self._api_key, self._current_point, new_station
                )

                new_station = new_station.upper()
                self._legs.append(
                    {"origin": self._current_point, "destination": new_station}
                )
                self._leg_names.append(
                    {
                        "origin_name": station_info["origin_name"],
                        "destination_name": station_info["destination_name"],
                    }
                )
                self._current_point = new_station
                self._current_point_name = station_info["destination_name"]

                # Loop back to offer another leg
                return await self.async_step_add_leg()

            except ValueError as err:
                if "destination_required" not in str(err) and "same_as_destination" not in str(err):
                    errors["base"] = "same_station"
            except InvalidStationError as err:
                # The current point was already validated, so the new
                # interchange is the code at fault (unless origin == it)
                if err.field == CONF_ORIGIN:
                    errors["base"] = "invalid_station"
                else:
                    errors[CONF_LEG_DESTINATION] = "invalid_station"
            except AuthenticationError:
                errors["base"] = "invalid_auth"
            except NationalRailAPIError:
                errors["base"] = "cannot_connect"
            except Exception:  # pylint: disable=broad-except
                _LOGGER.exception("Unexpected exception")
                errors["base"] = "unknown"

        itinerary = " → ".join(
            [self._origin_name] + [n["destination_name"] for n in self._leg_names]
        )

        return self.async_show_form(
            step_id="add_leg",
            data_schema=vol.Schema(
                {
                    vol.Optional(CONF_ADD_LEG, default=False): selector.BooleanSelector(),
                    vol.Optional(CONF_LEG_DESTINATION): str,
                }
            ),
            errors=errors,
            description_placeholders={
                "itinerary": itinerary,
                "current_point": self._current_point_name,
                "destination": self._destination_name,
            },
        )

    async def async_step_settings(
        self, user_input: dict[str, Any] | None = None
    ) -> FlowResult:
        """Handle the trains-to-watch step (name, favourites, filters, window).

        Args:
            user_input: User input data

        Returns:
            FlowResult for the disruption step
        """
        errors: dict[str, str] = {}

        if self._all_departures:
            default_name = f"Departures from {self._origin_name}"
        else:
            default_name = f"{self._origin_name} to {self._destination_name}"

        if user_input is not None:
            errors.update(_validate_favourites(user_input))

            if not errors:
                self._commute_name = user_input.get(CONF_COMMUTE_NAME, default_name)
                self._favourite_trains = (
                    user_input.get(CONF_FAVOURITE_TRAINS) or ""
                ).strip()
                self._operator_filter = clean_operator_filter(
                    user_input.get(CONF_OPERATOR_FILTER)
                )
                self._num_services = user_input[CONF_NUM_SERVICES]
                self._time_window = user_input[CONF_TIME_WINDOW]
                if len(self._legs) > 1:
                    self._min_connection_time = user_input.get(
                        CONF_MIN_CONNECTION_TIME, DEFAULT_MIN_CONNECTION_TIME
                    )
                    self._only_catchable_services = user_input.get(
                        CONF_ONLY_CATCHABLE_SERVICES, False
                    )

                # Set unique ID based on the full route chain (all-departures
                # gets a distinct suffix; single-leg routes match the historical format)
                await self.async_set_unique_id(build_route_id(self._legs))
                self._abort_if_unique_id_configured()

                return await self.async_step_disruption()

        schema_dict: dict[Any, Any] = {
            vol.Optional(CONF_COMMUTE_NAME, default=default_name): str,
            vol.Optional(CONF_FAVOURITE_TRAINS, default=""): selector.TextSelector(),
            vol.Optional(CONF_OPERATOR_FILTER, default=[]): _operator_selector(
                None, []
            ),
            vol.Required(
                CONF_NUM_SERVICES, default=DEFAULT_NUM_SERVICES
            ): selector.NumberSelector(
                selector.NumberSelectorConfig(
                    min=MIN_NUM_SERVICES,
                    max=MAX_NUM_SERVICES,
                    step=1,
                    mode=selector.NumberSelectorMode.SLIDER,
                ),
            ),
            vol.Required(
                CONF_TIME_WINDOW, default=DEFAULT_TIME_WINDOW
            ): _minutes_slider(MIN_TIME_WINDOW, MAX_TIME_WINDOW, step=5),
        }
        if len(self._legs) > 1:
            schema_dict.update(_connection_schema(lambda _key, default: default))

        return self.async_show_form(
            step_id="settings",
            data_schema=vol.Schema(schema_dict),
            errors=errors,
            description_placeholders={
                "origin": self._origin_name,
                "destination": self._destination_name or "All destinations",
            },
        )

    async def async_step_disruption(
        self, user_input: dict[str, Any] | None = None
    ) -> FlowResult:
        """Handle the disruption alerts step (thresholds, grace, night updates).

        Args:
            user_input: User input data

        Returns:
            FlowResult for the Delay Repay step or the end of the flow
        """
        errors: dict[str, str] = {}

        if user_input is not None:
            errors.update(_validate_thresholds(user_input))

            if not errors:
                self._severe_delay_threshold = user_input[CONF_SEVERE_DELAY_THRESHOLD]
                self._major_delay_threshold = user_input[CONF_MAJOR_DELAY_THRESHOLD]
                self._minor_delay_threshold = user_input[CONF_MINOR_DELAY_THRESHOLD]
                self._departed_train_grace_period = user_input.get(
                    CONF_DEPARTED_TRAIN_GRACE_PERIOD, DEFAULT_DEPARTED_TRAIN_GRACE_PERIOD
                )
                self._night_updates = user_input[CONF_NIGHT_UPDATES]

                # Delay Repay needs a destination to judge arrival delays against
                if self._all_departures:
                    return await self._async_after_settings()
                return await self.async_step_delay_repay()

        return self.async_show_form(
            step_id="disruption",
            data_schema=vol.Schema(
                _disruption_schema(lambda _key, default: default)
            ),
            errors=errors,
        )

    async def _async_after_settings(self) -> FlowResult:
        """Continue after the settings (and optional Delay Repay) steps."""
        # Skip return-journey step when showing all departures
        if self._all_departures:
            return self._create_entry()

        return await self.async_step_return_journey()

    async def async_step_delay_repay(
        self, user_input: dict[str, Any] | None = None
    ) -> FlowResult:
        """Ask whether to track Delay Repay claims.

        Home Assistant forms can't reveal fields conditionally, so the Delay
        Repay options get their own step when this toggle is on.

        Args:
            user_input: User input data

        Returns:
            FlowResult for the details step or the end of the flow
        """
        if user_input is not None:
            self._delay_repay_enabled = bool(
                user_input.get(CONF_DELAY_REPAY_ENABLED, False)
            )
            if self._delay_repay_enabled:
                return await self.async_step_delay_repay_details()
            return await self._async_after_settings()

        return self.async_show_form(
            step_id="delay_repay",
            data_schema=vol.Schema(
                {
                    vol.Required(
                        CONF_DELAY_REPAY_ENABLED, default=False
                    ): selector.BooleanSelector()
                }
            ),
        )

    async def async_step_delay_repay_details(
        self, user_input: dict[str, Any] | None = None
    ) -> FlowResult:
        """Configure Delay Repay tracking (shown only when it was enabled).

        Args:
            user_input: User input data

        Returns:
            FlowResult for the next step
        """
        errors: dict[str, str] = {}
        shared_keys = {
            conf_key: key
            for conf_key in (CONF_ARRIVAL_API_KEY, CONF_SERVICE_DETAILS_API_KEY)
            if (key := find_shared_key(self.hass, conf_key))
        }

        if user_input is not None:
            errors.update(_validate_delay_repay_schemes(user_input))

            if not errors:
                errors.update(await validate_product_keys(self.hass, user_input))

            if not errors:
                self._delay_repay_settings = {
                    CONF_DELAY_REPAY_THRESHOLDS: user_input.get(
                        CONF_DELAY_REPAY_THRESHOLDS
                    )
                    or DEFAULT_DELAY_REPAY_THRESHOLDS,
                    CONF_DELAY_REPAY_OPERATORS: user_input.get(
                        CONF_DELAY_REPAY_OPERATORS
                    )
                    or "",
                    CONF_DELAY_REPAY_CLAIM_WINDOW_DAYS: int(
                        user_input.get(
                            CONF_DELAY_REPAY_CLAIM_WINDOW_DAYS,
                            DEFAULT_DELAY_REPAY_CLAIM_WINDOW_DAYS,
                        )
                    ),
                }
                # Keys are per Rail Data subscription, not per commute: keep
                # whichever was just entered, else the one already stored
                for conf_key in (CONF_ARRIVAL_API_KEY, CONF_SERVICE_DETAILS_API_KEY):
                    key = (user_input.get(conf_key) or "").strip() or shared_keys.get(
                        conf_key
                    )
                    if key:
                        self._delay_repay_settings[conf_key] = key
                return await self._async_after_settings()

        schema = _delay_repay_details_schema(lambda _key, default: default)
        # Only ask for a key that no other commute already holds
        for conf_key in (CONF_ARRIVAL_API_KEY, CONF_SERVICE_DETAILS_API_KEY):
            if conf_key not in shared_keys:
                schema[vol.Optional(conf_key)] = _key_selector()

        return self.async_show_form(
            step_id="delay_repay_details",
            data_schema=vol.Schema(schema),
            errors=errors,
        )

    async def async_step_return_journey(
        self, user_input: dict[str, Any] | None = None
    ) -> FlowResult:
        """Offer to set up the reverse commute if it doesn't already exist.

        Args:
            user_input: User input data

        Returns:
            FlowResult for creating entry
        """
        # Reverse the whole leg sequence: swap origin/destination within each
        # leg and reverse leg order (e.g. A->B->C becomes C->B->A)
        reversed_legs = [
            {"origin": leg["destination"], "destination": leg["origin"]}
            for leg in reversed(self._legs)
        ]
        reverse_unique_id = build_route_id(reversed_legs)
        reverse_exists = any(
            entry.unique_id == reverse_unique_id
            for entry in self._async_current_entries()
        )

        if reverse_exists:
            return self._create_entry()

        if user_input is not None:
            if user_input.get(CONF_ADD_RETURN_JOURNEY, False):
                reverse_data: dict[str, Any] = {
                    CONF_API_KEY: self._api_key,
                    CONF_ORIGIN: self._destination,
                    CONF_DESTINATION: self._origin,
                    CONF_COMMUTE_NAME: f"{self._destination_name} to {self._origin_name}",
                    CONF_TIME_WINDOW: self._time_window,
                    CONF_NUM_SERVICES: self._num_services,
                    CONF_NIGHT_UPDATES: self._night_updates,
                    CONF_SEVERE_DELAY_THRESHOLD: self._severe_delay_threshold,
                    CONF_MAJOR_DELAY_THRESHOLD: self._major_delay_threshold,
                    CONF_MINOR_DELAY_THRESHOLD: self._minor_delay_threshold,
                    CONF_DEPARTED_TRAIN_GRACE_PERIOD: self._departed_train_grace_period,
                }
                if self._operator_filter:
                    reverse_data[CONF_OPERATOR_FILTER] = self._operator_filter
                if self._delay_repay_enabled:
                    reverse_data[CONF_DELAY_REPAY_ENABLED] = True
                    reverse_data.update(self._delay_repay_settings)
                if len(self._legs) > 1:
                    reverse_data[CONF_LEGS] = reversed_legs
                    reverse_data[CONF_MIN_CONNECTION_TIME] = (
                        self._min_connection_time or DEFAULT_MIN_CONNECTION_TIME
                    )
                    reverse_data[CONF_ONLY_CATCHABLE_SERVICES] = (
                        self._only_catchable_services
                    )

                self.hass.async_create_task(
                    self.hass.config_entries.flow.async_init(
                        DOMAIN,
                        context={"source": config_entries.SOURCE_IMPORT},
                        data=reverse_data,
                    )
                )
            return self._create_entry()

        return self.async_show_form(
            step_id="return_journey",
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_ADD_RETURN_JOURNEY, default=True): selector.BooleanSelector(),
                }
            ),
            description_placeholders={
                "origin": self._origin_name,
                "destination": self._destination_name,
            },
        )

    async def async_step_import(
        self, user_input: dict[str, Any]
    ) -> FlowResult:
        """Handle automatic creation of a return journey config entry.

        Called programmatically (no UI) when the user accepts the return
        journey offer. Creates the reverse route using the same settings.

        Args:
            user_input: Pre-populated entry data for the reverse route

        Returns:
            FlowResult creating the entry, or aborting if already configured
        """
        legs = user_input.get(CONF_LEGS) or [
            {"origin": user_input[CONF_ORIGIN], "destination": user_input.get(CONF_DESTINATION)}
        ]
        await self.async_set_unique_id(build_route_id(legs))
        self._abort_if_unique_id_configured()
        return self.async_create_entry(
            title=user_input[CONF_COMMUTE_NAME],
            data=user_input,
        )

    def _create_entry(self) -> FlowResult:
        """Create the config entry using stored instance variables."""
        data: dict[str, Any] = {
            CONF_API_KEY: self._api_key,
            CONF_ORIGIN: self._origin,
            CONF_ALL_DEPARTURES: self._all_departures,
            CONF_COMMUTE_NAME: self._commute_name,
            CONF_TIME_WINDOW: self._time_window,
            CONF_NUM_SERVICES: self._num_services,
            CONF_NIGHT_UPDATES: self._night_updates,
            CONF_SEVERE_DELAY_THRESHOLD: self._severe_delay_threshold,
            CONF_MAJOR_DELAY_THRESHOLD: self._major_delay_threshold,
            CONF_MINOR_DELAY_THRESHOLD: self._minor_delay_threshold,
            CONF_DEPARTED_TRAIN_GRACE_PERIOD: self._departed_train_grace_period,
        }
        if self._favourite_trains:
            data[CONF_FAVOURITE_TRAINS] = self._favourite_trains
        if self._operator_filter:
            data[CONF_OPERATOR_FILTER] = self._operator_filter
        if self._delay_repay_enabled:
            data[CONF_DELAY_REPAY_ENABLED] = True
            data.update(self._delay_repay_settings)
        if self._destination:
            data[CONF_DESTINATION] = self._destination
        if len(self._legs) > 1:
            data[CONF_LEGS] = self._legs
            data[CONF_ORIGIN] = self._legs[0]["origin"]
            data[CONF_DESTINATION] = self._legs[-1]["destination"]
            data[CONF_MIN_CONNECTION_TIME] = (
                self._min_connection_time or DEFAULT_MIN_CONNECTION_TIME
            )
            data[CONF_ONLY_CATCHABLE_SERVICES] = self._only_catchable_services
        return self.async_create_entry(title=self._commute_name, data=data)

    @staticmethod
    @callback
    def async_get_options_flow(
        config_entry: config_entries.ConfigEntry,
    ) -> config_entries.OptionsFlow:
        """Get the options flow for this handler.

        Args:
            config_entry: Config entry instance

        Returns:
            Options flow handler
        """
        return NationalRailCommuteOptionsFlow()


class NationalRailCommuteOptionsFlow(config_entries.OptionsFlow):
    """Handle options flow for My Rail Commute.

    The flow is a menu of pages. Each page edits an in-memory draft and returns
    to the menu; nothing is stored (and the entry is not reloaded) until Save.
    """

    def __init__(self) -> None:
        """Initialize the options flow."""
        self._draft: dict[str, Any] = {}

    def _get(self, key: str, default: Any = None) -> Any:
        """Current value: unsaved draft, else saved option, else setup data."""
        if key in self._draft:
            return self._draft[key]
        if key in self.config_entry.options:
            return self.config_entry.options[key]
        return self.config_entry.data.get(key, default)

    def _stored_key(self, conf_key: str) -> str:
        """This commute's own API key, else one entered on another commute.

        The keys belong to the Rail Data subscription, not to a route.
        """
        return (
            self._get(conf_key)
            or find_shared_key(
                self.hass, conf_key, exclude_entry_id=self.config_entry.entry_id
            )
            or ""
        )

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> FlowResult:
        """Show the menu of settings pages."""
        return self.async_show_menu(
            step_id="init",
            menu_options=["trains", "disruption", "leave_by", "delay_repay", "save"],
        )

    async def async_step_trains(
        self, user_input: dict[str, Any] | None = None
    ) -> FlowResult:
        """Edit which trains to watch (favourites, operators, window)."""
        errors: dict[str, str] = {}

        if user_input is not None:
            errors.update(_validate_favourites(user_input))
            if not errors:
                self._draft.update(user_input)
                return await self.async_step_init()

        selected_operators = clean_operator_filter(self._get(CONF_OPERATOR_FILTER))
        coordinator = self.hass.data.get(DOMAIN, {}).get(self.config_entry.entry_id)

        schema_dict: dict[Any, Any] = {
            vol.Optional(
                CONF_FAVOURITE_TRAINS, default=self._get(CONF_FAVOURITE_TRAINS, "")
            ): selector.TextSelector(),
            vol.Optional(
                CONF_OPERATOR_FILTER, default=selected_operators
            ): _operator_selector(
                getattr(coordinator, "observed_operators", None), selected_operators
            ),
            vol.Required(
                CONF_NUM_SERVICES,
                default=self._get(CONF_NUM_SERVICES, DEFAULT_NUM_SERVICES),
            ): selector.NumberSelector(
                selector.NumberSelectorConfig(
                    min=MIN_NUM_SERVICES,
                    max=MAX_NUM_SERVICES,
                    step=1,
                    mode=selector.NumberSelectorMode.SLIDER,
                ),
            ),
            vol.Required(
                CONF_TIME_WINDOW,
                default=self._get(CONF_TIME_WINDOW, DEFAULT_TIME_WINDOW),
            ): _minutes_slider(MIN_TIME_WINDOW, MAX_TIME_WINDOW, step=5),
        }
        if len(self.config_entry.data.get(CONF_LEGS) or []) > 1:
            schema_dict.update(_connection_schema(self._get))

        return self.async_show_form(
            step_id="trains",
            data_schema=vol.Schema(schema_dict),
            errors=errors,
        )

    async def async_step_disruption(
        self, user_input: dict[str, Any] | None = None
    ) -> FlowResult:
        """Edit disruption thresholds, grace period and night updates."""
        errors: dict[str, str] = {}

        if user_input is not None:
            errors.update(_validate_thresholds(user_input))
            if not errors:
                self._draft.update(user_input)
                return await self.async_step_init()

        data = self.config_entry.data

        def get(key: str, default: Any) -> Any:
            # Older entries stored the severe/major thresholds under legacy keys
            if key == CONF_SEVERE_DELAY_THRESHOLD:
                default = data.get(CONF_DISRUPTION_SINGLE_DELAY, default)
            elif key == CONF_MAJOR_DELAY_THRESHOLD:
                default = data.get(CONF_DISRUPTION_MULTIPLE_DELAY, default)
            return self._get(key, default)

        return self.async_show_form(
            step_id="disruption",
            data_schema=vol.Schema(_disruption_schema(get)),
            errors=errors,
        )

    async def async_step_leave_by(
        self, user_input: dict[str, Any] | None = None
    ) -> FlowResult:
        """Toggle the leave-by sensors; their details open only when on."""
        if user_input is not None:
            enabled = bool(user_input.get(CONF_LEAVE_BY_ENABLED, False))
            self._draft[CONF_LEAVE_BY_ENABLED] = enabled
            if enabled:
                return await self.async_step_leave_by_details()
            # Switching off keeps the stored details for when it is turned back on
            return await self.async_step_init()

        return self.async_show_form(
            step_id="leave_by",
            data_schema=vol.Schema(
                {
                    vol.Required(
                        CONF_LEAVE_BY_ENABLED,
                        default=bool(self._get(CONF_LEAVE_BY_ENABLED, False)),
                    ): selector.BooleanSelector()
                }
            ),
        )

    async def async_step_leave_by_details(
        self, user_input: dict[str, Any] | None = None
    ) -> FlowResult:
        """Edit walk time, buffer and the optional travel-time sensor."""
        if user_input is not None:
            data = dict(user_input)
            # An emptied selector is simply absent from the input; store that
            # as "none" so it overrides a previously saved sensor
            data[CONF_TRAVEL_TIME_ENTITY] = data.get(CONF_TRAVEL_TIME_ENTITY) or ""
            self._draft.update(data)
            return await self.async_step_init()

        travel_key = vol.Optional(CONF_TRAVEL_TIME_ENTITY)
        current_entity = self._get(CONF_TRAVEL_TIME_ENTITY)
        if current_entity:
            travel_key = vol.Optional(
                CONF_TRAVEL_TIME_ENTITY, description={"suggested_value": current_entity}
            )

        return self.async_show_form(
            step_id="leave_by_details",
            data_schema=vol.Schema(
                {
                    vol.Required(
                        CONF_WALK_TIME,
                        default=self._get(CONF_WALK_TIME, DEFAULT_WALK_TIME),
                    ): _minutes_slider(MIN_WALK_TIME, MAX_WALK_TIME),
                    vol.Required(
                        CONF_LEAVE_BUFFER,
                        default=self._get(CONF_LEAVE_BUFFER, DEFAULT_LEAVE_BUFFER),
                    ): _minutes_slider(MIN_LEAVE_BUFFER, MAX_LEAVE_BUFFER),
                    travel_key: selector.EntitySelector(
                        selector.EntitySelectorConfig(
                            domain="sensor", device_class="duration"
                        )
                    ),
                }
            ),
        )

    async def async_step_delay_repay(
        self, user_input: dict[str, Any] | None = None
    ) -> FlowResult:
        """Toggle Delay Repay; its details page opens only when it is on."""
        if user_input is not None:
            enabled = bool(user_input.get(CONF_DELAY_REPAY_ENABLED, False))
            self._draft[CONF_DELAY_REPAY_ENABLED] = enabled
            if enabled:
                return await self.async_step_delay_repay_details()
            # Switching off keeps the stored details for when it is turned back on
            return await self.async_step_init()

        return self.async_show_form(
            step_id="delay_repay",
            data_schema=vol.Schema(
                {
                    vol.Required(
                        CONF_DELAY_REPAY_ENABLED,
                        default=bool(self._get(CONF_DELAY_REPAY_ENABLED, False)),
                    ): selector.BooleanSelector()
                }
            ),
        )

    async def async_step_delay_repay_details(
        self, user_input: dict[str, Any] | None = None
    ) -> FlowResult:
        """Edit Delay Repay thresholds, overrides, claim window and API keys."""
        errors: dict[str, str] = {}

        if user_input is not None:
            errors.update(_validate_delay_repay_schemes(user_input))

            if not errors:
                errors.update(
                    await validate_product_keys(
                        self.hass,
                        user_input,
                        {
                            conf_key: key
                            for conf_key in (
                                CONF_ARRIVAL_API_KEY,
                                CONF_SERVICE_DETAILS_API_KEY,
                            )
                            if (key := self._stored_key(conf_key))
                        },
                    )
                )

            if not errors:
                data = dict(user_input)
                for conf_key in (CONF_ARRIVAL_API_KEY, CONF_SERVICE_DETAILS_API_KEY):
                    if conf_key in data:
                        data[conf_key] = (data[conf_key] or "").strip()
                self._draft.update(data)
                return await self.async_step_init()

        schema = _delay_repay_details_schema(self._get)
        for conf_key in (CONF_ARRIVAL_API_KEY, CONF_SERVICE_DETAILS_API_KEY):
            schema[vol.Optional(conf_key, default=self._stored_key(conf_key))] = (
                _key_selector()
            )

        return self.async_show_form(
            step_id="delay_repay_details",
            data_schema=vol.Schema(schema),
            errors=errors,
        )

    async def async_step_save(
        self, user_input: dict[str, Any] | None = None
    ) -> FlowResult:
        """Store everything edited on the pages above in one go."""
        return self.async_create_entry(
            title="", data={**self.config_entry.options, **self._draft}
        )
