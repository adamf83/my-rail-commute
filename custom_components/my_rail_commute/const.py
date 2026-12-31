"""Constants for the My Rail Commute integration."""

from datetime import timedelta
from typing import Final

# Integration domain
DOMAIN: Final = "my_rail_commute"

# Configuration keys
CONF_ORIGIN: Final = "origin"
CONF_DESTINATION: Final = "destination"
CONF_COMMUTE_NAME: Final = "commute_name"
CONF_TIME_WINDOW: Final = "time_window"
CONF_NUM_SERVICES: Final = "num_services"
CONF_NIGHT_UPDATES: Final = "night_updates"
CONF_SEVERE_DELAY_THRESHOLD: Final = "severe_delay_threshold"
CONF_MAJOR_DELAY_THRESHOLD: Final = "major_delay_threshold"
CONF_MINOR_DELAY_THRESHOLD: Final = "minor_delay_threshold"
CONF_DEPARTED_TRAIN_GRACE_PERIOD: Final = "departed_train_grace_period"
CONF_ADD_RETURN_JOURNEY: Final = "add_return_journey"
CONF_ALL_DEPARTURES: Final = "all_departures"
CONF_LEGS: Final = "legs"
CONF_ADD_LEG: Final = "add_leg"
CONF_LEG_DESTINATION: Final = "leg_destination"
CONF_MIN_CONNECTION_TIME: Final = "min_connection_time"
CONF_ONLY_CATCHABLE_SERVICES: Final = "only_catchable_services"
# Operator (TOC) codes to show; empty means every operator
CONF_OPERATOR_FILTER: Final = "operator_filter"

# Optional keys for the other Rail Data products used to confirm Delay Repay
# journeys (the main CONF_API_KEY is the departure board product)
CONF_ARRIVAL_API_KEY: Final = "arrival_api_key"
CONF_SERVICE_DETAILS_API_KEY: Final = "service_details_api_key"

# Legacy config keys (for migration)
CONF_DISRUPTION_SINGLE_DELAY: Final = "disruption_single_delay"
CONF_DISRUPTION_MULTIPLE_DELAY: Final = "disruption_multiple_delay"
CONF_DISRUPTION_MULTIPLE_COUNT: Final = "disruption_multiple_count"

# API Configuration
API_BASE_URL: Final = (
    "https://api1.raildata.org.uk/1010-live-departure-board-dep1_2/LDBWS/api/20220120"
)
# Arrival boards and service details are separate Rail Data Marketplace
# products from the departure board, each with its own subscription and key
ARRIVAL_API_BASE_URL: Final = (
    "https://api1.raildata.org.uk/1010-live-arrival-board-arr1_1/LDBWS/api/20220120"
)
SERVICE_DETAILS_API_BASE_URL: Final = (
    "https://api1.raildata.org.uk/1010-service-details1_2/LDBWS/api/20220120"
)
API_TIMEOUT: Final = 30

# Default values
DEFAULT_TIME_WINDOW: Final = 60
DEFAULT_NUM_SERVICES: Final = 3
DEFAULT_NIGHT_UPDATES: Final = False
DEFAULT_NAME: Final = "My Rail Commute"
DEFAULT_DEPARTED_TRAIN_GRACE_PERIOD: Final = 5  # minutes
DEFAULT_MIN_CONNECTION_TIME: Final = 5  # minutes

# Limits
MIN_TIME_WINDOW: Final = 15
MAX_TIME_WINDOW: Final = 120
MIN_NUM_SERVICES: Final = 1
MAX_NUM_SERVICES: Final = 10
MIN_GRACE_PERIOD: Final = 0  # minutes
MAX_GRACE_PERIOD: Final = 15  # minutes
MIN_CONNECTION_TIME: Final = 0  # minutes
MAX_CONNECTION_TIME: Final = 30  # minutes

# Additional buffer above min_connection_time that still counts as "comfortable"
# rather than "tight" for a connection that's otherwise on the planned train
TIGHT_CONNECTION_MARGIN: Final = 5  # minutes

# Location-based station lookup radius (miles)
LOCATION_SEARCH_MIN_RADIUS_MILES: Final = 5.0
LOCATION_SEARCH_MAX_RADIUS_MILES: Final = 10.0

# Update intervals (in minutes)
UPDATE_INTERVAL_PEAK: Final = timedelta(minutes=2)
UPDATE_INTERVAL_OFF_PEAK: Final = timedelta(minutes=5)
UPDATE_INTERVAL_NIGHT: Final = timedelta(minutes=15)

# Time windows for update intervals (hours)
PEAK_HOURS: Final = [(6, 10), (16, 20)]  # Morning and evening peaks
NIGHT_HOURS: Final = (23, 5)  # Night time

# Service status
STATUS_ON_TIME: Final = "on_time"
STATUS_DELAYED: Final = "delayed"
STATUS_CANCELLED: Final = "cancelled"

# User-configurable delay thresholds (default values)
DEFAULT_SEVERE_DELAY_THRESHOLD: Final = 15  # minutes
DEFAULT_MAJOR_DELAY_THRESHOLD: Final = 10  # minutes
DEFAULT_MINOR_DELAY_THRESHOLD: Final = 3  # minutes

# Threshold limits (for validation)
MIN_DELAY_THRESHOLD: Final = 1  # minutes
MAX_DELAY_THRESHOLD: Final = 60  # minutes
# Validation enforces: severe >= major >= minor >= MIN_DELAY_THRESHOLD

# Sensor types
SENSOR_SUMMARY: Final = "summary"
SENSOR_STATUS: Final = "status"
SENSOR_NEXT_TRAIN: Final = "next_train"
SENSOR_DISRUPTION: Final = "disruption"

# Commute status levels (unified hierarchy for all sensors)
# These are checked in priority order from highest to lowest:
# 1. CRITICAL: Any cancellations (highest priority)
# 2. SEVERE_DISRUPTION: Any train ≥ severe_delay_threshold (user-configurable)
# 3. MAJOR_DELAYS: Any train ≥ major_delay_threshold (user-configurable)
# 4. MINOR_DELAYS: Any train ≥ minor_delay_threshold (user-configurable)
# 5. NORMAL: All trains on time
#
# Users configure all three thresholds with validation ensuring: severe >= major >= minor
STATUS_NORMAL: Final = "Normal"
STATUS_MINOR_DELAYS: Final = "Minor Delays"
STATUS_MAJOR_DELAYS: Final = "Major Delays"
STATUS_SEVERE_DISRUPTION: Final = "Severe Disruption"
STATUS_CRITICAL: Final = "Critical"

# Per-connection (interchange) feasibility statuses for multi-leg journeys.
# These describe whether the next train on the outgoing leg is catchable
# given the incoming leg's expected arrival, and are mapped onto the
# STATUS_* hierarchy above when combined into the journey's overall_status.
STATUS_CONNECTION_OK: Final = "Connection OK"
STATUS_CONNECTION_TIGHT: Final = "Tight Connection"
STATUS_CONNECTION_DELAYED: Final = "Delayed Connection"
STATUS_CONNECTION_MISSED: Final = "Missed Connection"
STATUS_CONNECTION_UNKNOWN: Final = "Unknown"

# Attributes
ATTR_ORIGIN: Final = "origin"
ATTR_ORIGIN_NAME: Final = "origin_name"
ATTR_DESTINATION: Final = "destination"
ATTR_DESTINATION_NAME: Final = "destination_name"
ATTR_TIME_WINDOW: Final = "time_window"
ATTR_SERVICES_TRACKED: Final = "services_tracked"
ATTR_TOTAL_SERVICES: Final = "total_services_found"
ATTR_ON_TIME_COUNT: Final = "on_time_count"
ATTR_DELAYED_COUNT: Final = "delayed_count"
ATTR_CANCELLED_COUNT: Final = "cancelled_count"
ATTR_SCHEDULED_DEPARTURE: Final = "scheduled_departure"
ATTR_EXPECTED_DEPARTURE: Final = "expected_departure"
ATTR_PLATFORM: Final = "platform"
ATTR_COACH_COUNT: Final = "coach_count"
ATTR_OPERATOR: Final = "operator"
ATTR_OPERATOR_CODE: Final = "operator_code"
ATTR_OPERATOR_FILTER: Final = "operator_filter"
ATTR_SERVICE_ID: Final = "service_id"
ATTR_CALLING_POINTS: Final = "calling_points"
ATTR_DELAY_MINUTES: Final = "delay_minutes"
ATTR_STATUS: Final = "status"
ATTR_IS_CANCELLED: Final = "is_cancelled"
ATTR_CANCELLATION_REASON: Final = "cancellation_reason"
ATTR_DELAY_REASON: Final = "delay_reason"
ATTR_ESTIMATED_ARRIVAL: Final = "estimated_arrival"
ATTR_SCHEDULED_ARRIVAL: Final = "scheduled_arrival"
ATTR_DISRUPTION_TYPE: Final = "disruption_type"
ATTR_AFFECTED_SERVICES: Final = "affected_services"
ATTR_MAX_DELAY: Final = "max_delay_minutes"
ATTR_DISRUPTION_REASONS: Final = "disruption_reasons"
ATTR_LEGS: Final = "legs"
ATTR_IS_MULTI_LEG: Final = "is_multi_leg"
ATTR_CONNECTIONS: Final = "connections"
ATTR_JOURNEY_FEASIBLE: Final = "journey_feasible"
ATTR_CATCHABLE: Final = "catchable"

# API Error Messages
ERROR_AUTH: Final = "Authentication failed. Please check your API key."
ERROR_INVALID_STATION: Final = (
    "Invalid station code. Please use a valid 3-letter CRS code."
)
ERROR_NO_SERVICES: Final = "No services found for this route."
ERROR_API_UNAVAILABLE: Final = "Rail API is currently unavailable."
ERROR_RATE_LIMIT: Final = "API rate limit exceeded. Retrying later."
ERROR_NETWORK: Final = "Network error occurred while contacting Rail API."

# User Agent
USER_AGENT: Final = f"{DOMAIN}/1.0.0"

# Historical statistics storage
STORAGE_VERSION: Final = 1
STATS_RETENTION_DAYS: Final = 90

# Favourite trains: daily-repeating departure times tracked on the first leg
CONF_FAVOURITE_TRAINS: Final = "favourite_trains"
MAX_FAVOURITE_TRAINS: Final = 10
FAVOURITES_STORAGE_VERSION: Final = 1

FAVOURITE_STATE_UPCOMING: Final = "upcoming"
FAVOURITE_STATE_DEPARTED: Final = "departed"
FAVOURITE_STATE_CANCELLED: Final = "cancelled"
FAVOURITE_STATE_SCHEDULED: Final = "scheduled"
FAVOURITE_STATE_NOT_RUNNING: Final = "not_running"
FAVOURITE_STATES: Final = [
    FAVOURITE_STATE_UPCOMING,
    FAVOURITE_STATE_DEPARTED,
    FAVOURITE_STATE_CANCELLED,
    FAVOURITE_STATE_SCHEDULED,
    FAVOURITE_STATE_NOT_RUNNING,
]
# Rows requested from the board when favourites are set, so a favourite is
# not cut off by a low num_services setting
FAVOURITE_BOARD_MIN_ROWS: Final = 20

# Rows requested from the board when an operator filter is set, so the chosen
# operators' trains are not cut off by a low num_services setting
OPERATOR_FILTER_MIN_ROWS: Final = 20

# "Leave by" sensors: the latest moment to leave and still catch a train
# (opt-in per config entry)
CONF_LEAVE_BY_ENABLED: Final = "leave_by_enabled"
CONF_WALK_TIME: Final = "walk_time"
CONF_LEAVE_BUFFER: Final = "leave_buffer"
# Optional travel-time sensor (Waze, Google, HERE ...); when it has a value it
# replaces the fixed walk time
CONF_TRAVEL_TIME_ENTITY: Final = "travel_time_entity"

DEFAULT_WALK_TIME: Final = 10  # minutes
DEFAULT_LEAVE_BUFFER: Final = 5  # minutes
MIN_WALK_TIME: Final = 0
MAX_WALK_TIME: Final = 120
MIN_LEAVE_BUFFER: Final = 0
MAX_LEAVE_BUFFER: Final = 30

TRAVEL_SOURCE_LIVE: Final = "live"
TRAVEL_SOURCE_FIXED: Final = "fixed"

# Attribute names for historical sensors
ATTR_ON_TIME_PCT_TODAY: Final = "on_time_pct_today"
ATTR_ON_TIME_PCT_7D: Final = "on_time_pct_7day"
ATTR_ON_TIME_PCT_30D: Final = "on_time_pct_30day"
ATTR_AVG_DELAY_TODAY: Final = "avg_delay_today"
ATTR_AVG_DELAY_7D: Final = "avg_delay_7day"
ATTR_WORST_DAY: Final = "worst_day"
ATTR_BEST_DAY: Final = "best_day"
ATTR_TOTAL_OBSERVATIONS_TODAY: Final = "total_observations_today"
ATTR_ON_TIME_COUNT_TODAY: Final = "on_time_count_today"
ATTR_DELAYED_COUNT_TODAY: Final = "delayed_count_today"
ATTR_CANCELLED_COUNT_TODAY: Final = "cancelled_count_today"
ATTR_DAILY_BREAKDOWN: Final = "daily_breakdown"

# Reverse-route stats attributes (exposed on CommuteSummarySensor for the paired direction)
ATTR_REVERSE_ON_TIME_PCT_TODAY: Final = "reverse_on_time_pct_today"
ATTR_REVERSE_ON_TIME_PCT_7D: Final = "reverse_on_time_pct_7day"
ATTR_REVERSE_ON_TIME_PCT_30D: Final = "reverse_on_time_pct_30day"
ATTR_REVERSE_AVG_DELAY_7D: Final = "reverse_avg_delay_7day"
ATTR_REVERSE_WORST_DAY: Final = "reverse_worst_day"
ATTR_REVERSE_BEST_DAY: Final = "reverse_best_day"
ATTR_REVERSE_DAILY_BREAKDOWN: Final = "reverse_daily_breakdown"

# Delay Repay claim tracking (opt-in per config entry)
CONF_DELAY_REPAY_ENABLED: Final = "delay_repay_enabled"
CONF_DELAY_REPAY_THRESHOLDS: Final = "delay_repay_thresholds"
CONF_DELAY_REPAY_OPERATORS: Final = "delay_repay_operators"
CONF_DELAY_REPAY_CLAIM_WINDOW_DAYS: Final = "delay_repay_claim_window_days"

# Default scheme: the common "DR15" tiers (15/30/60/120 minutes). Operator
# specific schemes are user-configurable; none are bundled because they
# change over time and have not been verified per operator.
DEFAULT_DELAY_REPAY_THRESHOLDS: Final = "15,30,60,120"
DEFAULT_DELAY_REPAY_CLAIM_WINDOW_DAYS: Final = 28
MIN_DELAY_REPAY_CLAIM_WINDOW_DAYS: Final = 7
MAX_DELAY_REPAY_CLAIM_WINDOW_DAYS: Final = 90

DELAY_REPAY_STORAGE_VERSION: Final = 1
# Claims are kept this many days beyond the claim window so claimed and
# expired journeys stay visible for a while
DELAY_REPAY_RETENTION_EXTRA_DAYS: Final = 28
# A tracked journey stays "live" (its delay may still change) until this many
# minutes after its scheduled arrival, then it is frozen as eligible
DELAY_REPAY_LIVE_GRACE_MINUTES: Final = 10
# Maximum journeys listed in the claims sensor attribute (the recorder drops
# attributes over 16KB); the full list is available via the get service
DELAY_REPAY_MAX_ATTRIBUTE_CLAIMS: Final = 30

# Confirming a forecast against the actual arrival: the destination board is
# checked from the expected arrival time until this long afterwards (the
# arrival board can look back at most two hours), at most this many times per
# journey and this many journeys per coordinator update. Only a check that
# reached the board and found no outcome counts as an attempt; API errors do
# not, so an outage cannot use them up. The attempt cap allows a check at
# every peak-hour poll (every 2 minutes) across the whole window
DELAY_REPAY_CONFIRM_WINDOW_MINUTES: Final = 120
DELAY_REPAY_CONFIRM_MAX_ATTEMPTS: Final = 60
DELAY_REPAY_CONFIRM_MAX_PER_UPDATE: Final = 3
# A timer independent of the coordinator also runs the checks, because the
# coordinator polls only hourly overnight and could miss the whole window.
# A journey checked less than the minimum gap ago (by either) is skipped
DELAY_REPAY_CONFIRM_INTERVAL: Final = timedelta(minutes=5)
DELAY_REPAY_CONFIRM_MIN_GAP: Final = timedelta(minutes=4)
# How long after its window closes an unconfirmed journey is still reported
DELAY_REPAY_UNCONFIRMED_REPORT_HOURS: Final = 24
# Furthest the arrival board can look back from now, and how far ahead of the
# scheduled arrival a lookup starts
ARRIVAL_BOARD_MAX_LOOKBACK_MINUTES: Final = 120
ARRIVAL_BOARD_LEAD_MINUTES: Final = 10

SERVICE_MARK_DELAY_REPAY_CLAIMED: Final = "mark_delay_repay_claimed"
SERVICE_DISMISS_DELAY_REPAY: Final = "dismiss_delay_repay"
SERVICE_GET_DELAY_REPAY_CLAIMS: Final = "get_delay_repay_claims"

# Debugging actions returning the raw Rail Data Marketplace response
SERVICE_GET_DEPARTURE_BOARD: Final = "get_departure_board"
SERVICE_GET_ARRIVAL_BOARD: Final = "get_arrival_board"
SERVICE_GET_SERVICE_DETAILS: Final = "get_service_details"

ATTR_ENTRY_ID: Final = "entry_id"
ATTR_CLAIMS: Final = "claims"
ATTR_CLAIMS_TRUNCATED: Final = "claims_truncated"
ATTR_PENDING_COUNT: Final = "pending_count"
ATTR_PENDING_CLAIMS: Final = "pending_claims"
ATTR_OLDEST_UNCLAIMED_DATE: Final = "oldest_unclaimed_date"
ATTR_OLDEST_CLAIM_DEADLINE: Final = "oldest_claim_deadline"
ATTR_CLAIM_WINDOW_DAYS: Final = "claim_window_days"
