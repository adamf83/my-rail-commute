# My Rail Commute - Home Assistant Integration

[![hacs_badge](https://img.shields.io/badge/HACS-Custom-orange.svg)](https://github.com/hacs/integration)
[![GitHub Release](https://img.shields.io/github/release/adamf83/my-rail-commute.svg)](https://github.com/adamf83/my-rail-commute/releases)
[![License](https://img.shields.io/github/license/adamf83/my-rail-commute.svg)](LICENSE)

A custom Home Assistant integration that tracks regular commutes using National Rail real-time data from the Darwin API. Monitor train services, get disruption alerts, and automate your commuting routine.

## Features

- **Real-time Train Tracking**: Monitor upcoming train services between any two UK rail stations
- **Smart Update Intervals**: Automatically adjusts polling frequency based on time of day (peak/off-peak/night)
- **Disruption Detection**: Binary sensor that alerts on cancellations or significant delays
- **Rich Sensor Data**: Comprehensive attributes including platforms, delays, calling points, and more
- **Multi-Route Support**: Configure multiple commutes (e.g., morning and evening journeys)
- **Multi-Leg Journeys**: Track commutes with one or more interchanges, with per-leg sensors and per-connection status (Connection OK, Tight Connection, Delayed Connection, Missed Connection)
- **All Departures Mode**: Optionally track all departures from an origin station with no fixed destination
- **Leave By Sensors** (opt-in): Timestamp sensors for the latest moment to leave home and still catch each train, with an optional live travel-time sensor
- **Historical Performance Tracking**: Persistent daily statistics with rolling 7-day and 30-day on-time percentages and average delays
- **UI Configuration**: Easy setup through Home Assistant's config flow interface
- **HACS Compatible**: Simple installation via Home Assistant Community Store
- **Custom Lovelace Card**: Beautiful, dedicated [dashboard card](https://github.com/adamf83/lovelace-my-rail-commute-card) for displaying train information

## Sensors

The integration creates multiple sensors for each configured commute:

### 1. Commute Summary Sensor
- **Entity ID**: `sensor.{commute_name}_summary`
- **State**: Summary of overall commute status (e.g., "3 trains on time", "2 trains delayed")
- **Attributes**:
  - Origin/destination names and CRS codes
  - Service counts (requested, tracked, total found)
  - On-time/delayed/cancelled counts
  - Time window setting
  - `all_trains`: Complete array of all tracked trains (useful for custom Lovelace cards). Each entry includes a `service_type` field (`train` or `bus`) — rail replacement buses are merged into this list in departure order alongside trains, with `platform` showing `via Bus` instead of a platform number. Bus entries are only as complete as what National Rail staff have entered into Darwin for that disruption, so they can be absent, appear late, or disappear between updates
  - `all_trains_json`: Same data as `all_trains`, serialized as a JSON string (useful for consumers like ESPHome that can only read a flat string attribute)
  - `nrcc_messages`: Free-text disruption notices from National Rail (e.g. "Rail replacement buses operate between X and Y due to..."), when any are in effect for the origin station
  - Last updated and next update timestamps

### 2. Commute Status Sensor
- **Entity ID**: `sensor.{commute_name}_status`
- **State**: Overall commute status for easy automation triggers (hierarchical - highest severity wins)
  - `Normal` - All trains running on time (or below minor threshold)
  - `Minor Delays` - One or more trains delayed ≥ minor threshold (default 3 min, user-configurable)
  - `Major Delays` - One or more trains delayed ≥ major threshold (default 10 min, user-configurable)
  - `Severe Disruption` - One or more trains delayed ≥ severe threshold (default 15 min, user-configurable)
  - `Critical` - One or more trains cancelled (highest priority)
- **Icon**: Dynamic based on status
  - `mdi:train` - Normal
  - `mdi:train-variant` - Minor Delays
  - `mdi:clock-alert` - Major Delays
  - `mdi:alert-circle` - Severe Disruption
  - `mdi:alert-octagon` - Critical
- **Attributes**:
  - `total_trains`: Total tracked trains
  - `on_time_count`: Number of on-time trains
  - `minor_delays_count`: Number of trains above minor threshold
  - `major_delays_count`: Number of trains above major threshold
  - `cancelled_count`: Number of cancelled trains
  - `max_delay_minutes`: Maximum delay across all trains
  - Origin/destination information
  - Last updated timestamp
- **Use Case**: Simple state-based automation triggers without template conditions

### 3. Next Train Sensor
- **Entity ID**: `sensor.{commute_name}_next_train`
- **State**: Departure status (e.g., "On Time", "Delayed", "Cancelled", "Expected", "No service")
- **Icon**: Dynamic based on train status
  - `mdi:train-car` - Normal service
  - `mdi:train-variant` - Minor delay (1-10 minutes)
  - `mdi:clock-alert` - Significant delay (>10 minutes)
  - `mdi:alert-circle` - Cancelled
- **Attributes**:
  - `train_number`: Always 1 (next train)
  - `total_trains`: Total number of trains being tracked
  - `departure_time`: Display departure time (HH:MM) - expected time if delayed, otherwise scheduled
  - `scheduled_departure`: Original scheduled departure time (HH:MM)
  - `expected_departure`: Expected departure time including delays (HH:MM)
  - `platform`: Platform number or "TBA"
  - `platform_changed`: Boolean indicating if platform has changed from original
  - `previous_platform`: Previous platform number if changed (null otherwise)
  - `coach_count`: Number of coaches (null if unknown)
  - `operator`: Train operating company
  - `service_id`: Unique service identifier
  - `status`: Internal status code
  - `delay_minutes`: Number of minutes delayed (0 if on time)
  - `is_cancelled`: Boolean indicating cancellation
  - `calling_points`: List of stops the train will make (filtered to your configured destination)
  - `scheduled_arrival`: Original scheduled arrival time (HH:MM)
  - `estimated_arrival`: Expected arrival time including delays (HH:MM)
  - `cancellation_reason`: Reason if cancelled
  - `delay_reason`: Reason if delayed
  - `last_updated`: Timestamp of last data update

### 4. Individual Train Sensors
- **Entity IDs**: `sensor.{commute_name}_train_1`, `sensor.{commute_name}_train_2`, etc.
- **Count**: Created dynamically based on your "Number of Services" configuration (1-10)
- **State**: Departure status (e.g., "On Time", "Delayed", "Cancelled", "Expected", "No service")
- **Icon**: Dynamic based on train status
  - `mdi:train-car` - Next train (Train 1) in normal service
  - `mdi:train` - Later trains in normal service
  - `mdi:train-variant` - Minor delay (1-10 minutes)
  - `mdi:clock-alert` - Significant delay (>10 minutes)
  - `mdi:alert-circle` - Cancelled
- **Attributes**: Same as Next Train Sensor, with `train_number` indicating position (1 = next train, 2 = second train, etc.)
  - Includes `departure_time` attribute showing the display time (HH:MM)
  - Includes `platform_changed` and `previous_platform` for platform change detection
- **Use Case**: Track multiple upcoming trains individually for more detailed monitoring and automations

**Note**: The Next Train Sensor mirrors Train 1 for convenience. Train sensors automatically filter out departed trains (2-minute grace period after scheduled departure).

### 5. Has Disruption Binary Sensor
- **Entity ID**: `binary_sensor.{commute_name}_has_disruption`
- **State**: "on" when disruption detected, "off" when services are normal
- **Icon**: Dynamic based on disruption status
  - `mdi:alert-circle` - When on (disruption detected)
  - `mdi:check-circle` - When off (normal service)
- **Attributes**:
  - `current_status`: Current overall status (Normal, Minor Delays, Major Delays, Severe Disruption, or Critical)
  - `cancelled_count`: Total count of cancelled trains
  - `delayed_count`: Total count of delayed trains (all delays, not just severe)
  - `max_delay_minutes`: Maximum delay in minutes across all trains
  - `disruption_reasons`: List of reasons for disruptions (cancellations and delays)
  - `last_checked`: Timestamp of last update
- **Trigger Logic**: Binary sensor is "on" when status is anything other than Normal

### 6. Historical Reliability Sensor
- **Entity ID**: `sensor.{commute_name}_historical_reliability`
- **State**: On-time percentage over the last 7 days (as a `%` measurement)
- **Attributes**:
  - `on_time_pct_today`: Today's on-time percentage
  - `on_time_pct_7day`: Rolling 7-day on-time percentage
  - `on_time_pct_30day`: Rolling 30-day on-time percentage
  - `on_time_count_today` / `delayed_count_today` / `cancelled_count_today`: Today's raw counts
  - `total_observations_today`: Number of data points recorded today
  - `days_with_data_7day` / `days_with_data_30day`: Days with recorded data in each window
  - `daily_breakdown`: Per-day statistics for the last 30 days
- **Use Case**: Track your route's reliability over time and spot long-term trends

### 7. Historical Delays Sensor
- **Entity ID**: `sensor.{commute_name}_historical_delays`
- **State**: Average delay in minutes over the last 7 days (as a `min` measurement)
- **Attributes**:
  - `avg_delay_today`: Average delay in minutes today
  - `avg_delay_7day`: Rolling 7-day average delay
  - `worst_day`: Date and stats for the worst day in the last 30 days
  - `best_day`: Date and stats for the best day in the last 30 days
  - `days_with_data_7day`: Days with recorded data in the 7-day window
- **Use Case**: Understand whether your route is getting better or worse, and identify your worst days

### 8. Delay Repay Claims (opt-in)

Tracks late and cancelled journeys that may qualify for [Delay Repay](https://www.nationalrail.co.uk/help-and-support/refunds-and-compensation/) compensation, so you can claim in bulk later. Enable it with **Track Delay Repay claims** when adding a commute, or later under **Configure**. It is off by default and adds nothing until enabled.

- **Delay Repay Claims** (`sensor.{commute_name}_delay_repay_claims`): number of unclaimed journeys. The `claims` attribute lists the most recent 30 (date, leg, route, scheduled and expected arrival, delay minutes, tier, operator, service ID, delay reason, claim link and claim deadline), with `claims_truncated`, `pending_count`, `pending_claims` (live late or cancelled journeys that become claimable once they finish), `oldest_unclaimed_date` and `oldest_claim_deadline`.
- **Delay Repay Eligible** (`binary_sensor.{commute_name}_delay_repay_eligible`): on while a journey today may be claimable, so it can trigger a same-day notification.

**How delays are measured:** a journey is first recorded from the departure board's *forecast* arrival time (`confirmation: estimated`). From the expected arrival time the integration looks the train up on the destination's arrivals board and, once the train has actually arrived, replaces the forecast with the real arrival time (`confirmation: confirmed`). A forecast that turns out to be under the threshold is removed, and a train cancelled en route becomes a cancellation. This costs a few extra API calls (an arrivals board and a service lookup) only for journeys already forecast as late, for up to two hours after their expected arrival. These checks run on their own every few minutes, independent of the departure-board polling, so they still happen overnight when polling is hourly. An API outage doesn't use up the checks; they are retried on the next update.

**Confirming arrivals needs two extra API keys (optional).** Rail Data Marketplace sells the arrivals board and service details as separate products from the departure board, each with its own subscription (free) and its own key, so the Live Departure Board key from [Prerequisites](#rail-data-marketplace-api-key) will not work for them. For each product, the API key is the **Consumer Key** on its Specification tab:

1. On [Rail Data Marketplace](https://raildata.org.uk/), subscribe to the **Live Arrival Board** product and copy its Rail Data Marketplace API key (Consumer Key).
2. Subscribe to the **Service Details** product and copy its Rail Data Marketplace API key (Consumer Key).
3. Paste them into **Arrival Board API key** and **Service Details API key** when you enable Delay Repay, or later under **Configure**.

You only enter them once: other commutes reuse a key already stored on any commute. Without the arrival board key, journeys simply stay `estimated`, and a warning in the log says so. With only the arrival board key, journeys are confirmed only if the arrivals board itself reports the actual time. If a key is rejected, confirmation stops with one warning in the log until you correct it under **Configure**.

If the arrival can't be confirmed (for example the train is no longer on the destination board), the entry stays an estimate. **Check the real arrival time before you claim** anything marked `estimated`. Journeys are recorded per leg for multi-leg commutes, and a cancelled train is always listed.

Thresholds default to the common 15/30/60/120 minute tiers. If an operator uses a different scheme, add an override in the options, one per line:

```
Southern = 30,60,120 | https://example.com/where-to-claim
```

Journeys expire from the list after the claim window (28 days by default).

### 9. Favourite Train Sensors (opt-in)

Keep an eye on the same train every day, such as your usual 08:15, even after it has left the departure board. Favourites are set in the options, not through actions: go to **Settings** → **Devices & Services** → **Configure** and enter the departure times you care about in **Favourite trains**, separated by commas (for example `07:42, 08:15`, up to 10). Times are 24-hour `HH:MM` and match each train's *scheduled* departure from your origin station. They repeat every day.

- **Favourite HH:MM** (`sensor.{commute_name}_favourite_hh_mm`): one sensor per favourite. The state is one of:
  - `upcoming`: on the board and due to depart (the `delay_minutes` and `expected_departure` attributes show the live delay)
  - `departed`: seen earlier today and now gone. It keeps the last known delay, and survives Home Assistant restarts
  - `cancelled`: reported as cancelled
  - `scheduled`: later than the time window, so not on the board yet
  - `not_running`: inside the window or already past, but not on today's board and not seen earlier today
- **Summary sensor `favourite_trains` attribute**: lists every favourite with its live state (plus platform, number of coaches, operator, arrival times, calling points, status and any delay or cancellation reason), so a dashboard card can read them from the summary sensor alone. It only appears when favourites are set.

Departed results reset on the first update of each new day. Removing a time from the options removes its sensor. With a favourite set, the integration asks for a longer departure board (at least 20 rows) so a favourite is not cut off by a low *Number of Services* setting; the sensors and attributes for your tracked trains are unchanged.

**Multi-leg commutes:** favourites apply to the first leg only.

Pair it with the `my-rail-commute-favourites-card` in the [Lovelace card](https://github.com/adamf83/lovelace-my-rail-commute-card) to show them on a dashboard.

### 10. Leave By Sensors (opt-in)

The latest moment you can leave home and still catch a train: **departure − travel time − buffer**. Each one is a **timestamp** sensor, so "tell me 5 minutes before I have to leave" is a single trigger. They follow delays, and a cancelled train has no leave-by time. Turn them on in **Configure** → **Leave by**, then set:

- **Walking or travel time to the station**: the fixed time, in minutes.
- **Safety buffer**: extra minutes on top.
- **Live travel time sensor** (optional): a sensor reporting your journey time, such as one from Waze, Google Maps or HERE. While it has a value it **replaces** the fixed time, and the leave-by time moves with traffic between rail updates. If it is unknown or unavailable, the fixed time is used.

Sensors created:

- **Next Leave By** (`sensor.{commute_name}_next_leave_by`): the first train you can still catch. It skips cancelled trains and moves on to the next train the moment a leave-by time passes.
- **Train N Leave By** (`sensor.{commute_name}_train_n_leave_by`): the train in position N on the board, one per tracked train.
- **Favourite HH:MM Leave By** (`sensor.{commute_name}_favourite_hh_mm_leave_by`): one for each [favourite train](#9-favourite-train-sensors-opt-in), so a specific train, such as your weekend one, always has its own sensor. It has a value while the train is still to come, even before it appears on the live board (the timetable time is used), and none once it has left or been cancelled.

Attributes: `departure_time`, `scheduled_departure`, `delay_minutes`, `departure_confirmed` (false when the board says "Delayed" with no new time, so the scheduled time is used), `travel_minutes`, `travel_time_source` (`live` or `fixed`, so you can see which is in use), `buffer_minutes`, `minutes_until_leave`, `leave_by_passed`, `platform` and `service_id`.

**Multi-leg commutes:** leave-by applies to the first leg only, since that is the leg you leave home for.

Notify 5 minutes before you need to leave:

```yaml
automation:
  - alias: "Leave for the 08:15"
    triggers:
      - trigger: time
        at:
          entity_id: sensor.morning_commute_favourite_08_15_leave_by
          offset: "-00:05:00"
    actions:
      - action: notify.mobile_app_my_phone
        data:
          message: "Time to leave for the 08:15"
```

Or use the [Leave by alert blueprint](#automation-blueprints), which can also switch itself off after a one-off train.

#### Choosing a travel-time sensor

Any sensor whose state is a duration works (minutes by default; seconds and hours are converted). Home Assistant has three built-in integrations:

| Integration | Needs an API key | Notes |
|---|---|---|
| [Waze Travel Time](https://www.home-assistant.io/integrations/waze_travel_time/) | See its page | Reports minutes. A good first choice. |
| [Google Maps Travel Time](https://www.home-assistant.io/integrations/google_travel_time/) | Yes, with billing enabled | Traffic-aware by default. Check Google's free quota. |
| [HERE Travel Time](https://www.home-assistant.io/integrations/here_travel_time/) | Yes (free allowance) | Creates two sensors: choose **Duration in traffic**, not plain **Duration**. |

**Make it follow you (phone `device_tracker` as the origin):** when you set up the travel-time integration, use your phone's `device_tracker` (or your `person`) as the **origin** and the station as the **destination**. The origin is then wherever you are right now, so the same sensor gives home to station in the morning and work to station in the evening, with no second sensor. A fixed origin such as `zone.home` only suits a commute that always starts there. The origin updates when the travel-time integration polls (about every 5 minutes), so it may lag briefly just after you move.

### Operator filter (opt-in)

Only want trains from certain operators, such as your direct service rather than the stopping one? Go to **Settings** → **Devices & Services** → **Configure** and pick the operators you want in the **Train operators to show** dropdown (also offered when you first set up a commute). Trains from every other operator are hidden from that commute's sensors, summary and statistics. Leave it empty to show every operator.

- The filter applies to every leg of a multi-leg journey, and connections are worked out from the filtered trains only.
- Operators seen on the live board are added to the list automatically, so new or unusual operators can still be chosen.
- Any service without an operator code (some rail-replacement buses) is hidden while a filter is set.
- Favourite trains are not filtered.
- The return journey created at setup gets the same filter.
- The summary sensor's `operator_filter` attribute lists the active codes, and each train sensor has an `operator_code` attribute.

## Actions

The integration provides several actions (callable via **Developer Tools → Actions** or automations):

### Add Favourite
Save a departure time as a favourite so it persists even after the train has departed.

### Remove Favourite / Clear Favourites
Remove a saved favourite departure time, or clear all favourites for a commute.

### Flag Train / Unflag Train / Clear Flagged Trains
Flag a specific train service for later review (e.g., to note a delay or overcrowding issue). Flagged trains persist after departure.

### Get Historical Raw Data
Retrieve the full raw historical daily statistics for a commute — up to 90 days of per-day on-time and delay data. Useful for exporting data or building custom dashboards.

```yaml
action: my_rail_commute.get_historical_raw_data
data:
  entry_id: "your_config_entry_id"
```

The response includes an array of daily records with `date`, `on_time_count`, `delayed_count`, `cancelled_count`, `total_observations`, and `total_delay_minutes`.

### Delay Repay Claims
Manage the Delay Repay claims list (only for commutes with tracking enabled). Select journeys by their `key` (shown in the claims attribute), by a date range, or both.

```yaml
action: my_rail_commute.mark_delay_repay_claimed   # or dismiss_delay_repay
data:
  entry_id: "your_config_entry_id"
  journeys:
    - "2026-10-08|1|9494208WHYTELF"
```

```yaml
action: my_rail_commute.mark_delay_repay_claimed
data:
  entry_id: "your_config_entry_id"
  from_date: "2026-10-01"
  to_date: "2026-10-31"
```

`my_rail_commute.get_delay_repay_claims` returns the full outstanding list (the sensor attribute is capped); pass `include_handled: true` to include claimed, dismissed and expired journeys. Pass `journeys` (a list of keys) to fetch specific journeys of any status; each is returned with a `details` snapshot of the service as last seen live (platform, and calling points with scheduled and expected times). The snapshot is left out of the sensor attribute to keep it under the recorder's size limit; the attribute carries `has_details` instead.

### Debugging: Raw Rail Data Responses

Three read-only actions return exactly what Rail Data Marketplace sends back, using the API keys already configured, so you can check a data problem without logging in to the Rail Data Marketplace website. Run them from **Developer tools → Actions**; the JSON appears in the response panel.

| Action | Rail Data operation | Fields |
|--------|--------------------|--------|
| `my_rail_commute.get_departure_board` | `GetDepBoardWithDetails` | `crs`, `filter_crs`, `time_window`, `num_rows` |
| `my_rail_commute.get_arrival_board` | `GetArrBoardWithDetails` | `crs`, `filter_crs` (services from this origin), `time_offset`, `time_window`, `num_rows` |
| `my_rail_commute.get_service_details` | `GetServiceDetails` | `service_id` |

Fields you leave blank are not sent, so the API's own default applies. `entry_id` (shown as **Commute**) is optional: leave it blank and the first commute that has a key for that product is used, so you can look up any station or service ID without choosing a commute. Pick one only to test that commute's own key. The arrival board and service details keys are the ones from [Delay Repay keys](#delay-repay-keys-optional), and are used even if Delay Repay is switched off. A service ID only works while the service is still on the board that issued it, so use one from a board response straight away.

```yaml
action: my_rail_commute.get_arrival_board
data:
  crs: RDG
  filter_crs: PAD
  time_offset: -10
  time_window: 45
response_variable: board
```

The response is the HTTP `status` and the `body` as received, with the `request` that was made (the API key is never included). An error from the API, such as a 400 for a bad station code, comes back the same way instead of failing the action, so you can see the message. These calls are not retried and count towards your Rail Data Marketplace usage.

## Prerequisites

### Rail Data Marketplace API Key

You'll need a free **Rail Data Marketplace API key** for the **Live Departure Board** product. On Rail Data Marketplace this key is shown as the **Consumer Key**.

1. Visit [Rail Data Marketplace](https://raildata.org.uk/)
2. Create a free account
3. Navigate to the [Live Departure Boards API](https://raildata.org.uk/dataProduct/P-d81d6eaf-8060-4467-a339-1c833e50cbbe/overview)
4. Subscribe to the product (it's free). Two versions are offered; v1.1 is the one this integration is developed and tested against, so choose that
5. Open the product's **Specification** tab, which shows a **Consumer Key** and a **Consumer Secret**
6. Copy the **Consumer Key** (this is your API key) and paste it into the **API Key** field when adding the integration. You don't need the Consumer Secret

> **Wrong key?** A rejected key shows "Authentication failed. Please check your API key." in the setup dialog. Make sure you copied the Consumer Key (not the Consumer Secret) from the **Live Departure Board** product, not from another product.
>
> **"Invalid flow specified"** is a Home Assistant message, not one from this integration. It means the setup dialog was no longer valid when you submitted it (for example it sat open for a long time or Home Assistant restarted). Close the dialog and start **Add Integration** again.

#### Delay Repay keys (optional)

Only needed to confirm actual arrival times for [Delay Repay claims](#8-delay-repay-claims-opt-in). The arrival board and service details are separate Rail Data Marketplace products, each with their own free subscription and Rail Data Marketplace API key. You can add them when you enable Delay Repay or later under **Configure**.

### Station CRS Codes

You'll need the 3-letter CRS (Computer Reservation System) codes for your stations:
- **PAD** = London Paddington
- **RDG** = Reading
- **MAN** = Manchester Piccadilly
- **BHM** = Birmingham New Street

Find your station codes at [National Rail Enquiries](https://www.nationalrail.co.uk/stations/).

## Installation

### HACS Installation (Recommended)

1. Open HACS in Home Assistant
2. Click on "Integrations"
3. Click the three dots in the top right corner
4. Select "Custom repositories"
5. Add `https://github.com/adamf83/my-rail-commute` as repository
6. Select "Integration" as category
7. Click "Add"
8. Find "My Rail Commute" in the integration list
9. Click "Download"
10. Restart Home Assistant

### Manual Installation

1. Download the latest release from [GitHub](https://github.com/adamf83/my-rail-commute/releases)
2. Extract the `custom_components/my_rail_commute` directory
3. Copy it to your Home Assistant `custom_components` directory
4. Restart Home Assistant

## Configuration

### Initial Setup

1. Go to **Settings** → **Devices & Services**
2. Click **+ Add Integration**
3. Search for "My Rail Commute"
4. Follow the configuration steps:

#### Step 1: API Authentication
- Enter your Rail Data Marketplace API key
- The integration will validate your credentials

#### Step 2: Route Configuration
- **Origin Station**: Enter the 3-letter CRS code (e.g., `PAD`)
- **Destination Station**: Enter the 3-letter CRS code (e.g., `RDG`)
- The integration will validate the stations and show their full names

#### Step 3: Trains to Watch
- **Commute Name**: Friendly name (default: "Origin to Destination")
- **Favourite trains**: Daily departure times to keep track of (optional)
- **Train operators to show**: Hide operators you don't use (optional)
- **Number of Services**: How many trains to track (1-10, default: 3)
- **Time Window**: How many minutes ahead to look (15-120 minutes, default: 60)

#### Step 4: Disruption Alerts
- **Severe Disruption Threshold**: Minutes of delay to trigger "Severe Disruption" status for any train (1-60 minutes, default: 15)
- **Major Delays Threshold**: Minutes of delay to trigger "Major Delays" status for any train (1-60 minutes, default: 10)
- **Minor Delays Threshold**: Minutes of delay to trigger "Minor Delays" status for any train (1-60 minutes, default: 3)
- **Departed Train Grace Period**: How long a train stays listed after it has left
- **Enable Night-Time Updates**: Keep polling during night hours (23:00-05:00)

#### Step 5: Delay Repay
- **Track Delay Repay claims**: Off by default. Turn it on and the next page asks for the delay thresholds, operator overrides, claim window and API keys (see [Delay Repay Claims](#8-delay-repay-claims-opt-in))

**Note on Status Hierarchy**: The Status sensor uses a 5-level hierarchy based on the maximum delay across all trains:
- **"Normal"**: All trains on time (or below minor threshold)
- **"Minor Delays"**: Any train delayed ≥ Minor Delays Threshold (default 3 minutes)
- **"Major Delays"**: Any train delayed ≥ Major Delays Threshold (default 10 minutes)
- **"Severe Disruption"**: Any train delayed ≥ Severe Disruption Threshold (default 15 minutes)
- **"Critical"**: Any train cancelled (highest priority, always overrides other statuses)

All three delay thresholds are fully customizable. Validation ensures the hierarchy is maintained: Severe ≥ Major ≥ Minor ≥ 1 minute.

### Modifying Settings

1. Go to **Settings** → **Devices & Services**
2. Find your My Rail Commute integration
3. Click **Configure**
4. Pick a section from the menu and adjust it. Submitting a section saves it and closes the dialog (reopen **Configure** to edit another):
   - **Trains to watch**: favourite trains, train operators to show (see [Operator filter](#operator-filter-opt-in)), number of services, time window, and for multi-leg journeys the minimum connection time
   - **Disruption alerts**: severe, major and minor delay thresholds, departed train grace period, night-time updates
   - **Leave by**: the on/off switch for the [Leave By sensors](#10-leave-by-sensors-opt-in). Turning it on opens a page for walking or travel time, buffer and an optional live travel-time sensor; turning it off keeps your saved details
   - **Delay Repay**: the on/off switch. Turning it on opens the Delay Repay details page; turning it off keeps your saved details

**Note**: When you update your configuration, any old threshold settings will automatically migrate to the new format.

### Multiple Commutes

To track multiple routes:
1. Add the integration multiple times
2. Configure different origin/destination pairs for each
3. Each commute will appear as a separate device with its own sensors

### Multi-Leg Journeys

Many commutes require a change of train partway through (e.g. Home → Interchange, then a different service Interchange → Work). To set one up:

1. During setup, configure your Origin and final Destination as usual (e.g. Home → Work) — these stay fixed as the journey's overall endpoints
2. When asked "Add a connecting leg?", choose yes and enter the station where you change trains (e.g. Interchange) — it's inserted between the last confirmed point and your final destination
3. Repeat for as many changes as your journey needs, then decline once you can travel straight through to your destination
4. Continue through the settings step as normal (time window, number of services tracked, and delay thresholds apply to every leg). For multi-leg journeys you'll also be asked for a **Minimum Connection Time** (default 5 minutes) — the buffer needed to make each change

A multi-leg journey creates one device with sensors per leg instead of the flat train list:
- `sensor.{commute_name}_leg{n}_summary`, `_status`, `_next_train`, and `_train_{m}` for each leg `n`
- `sensor.{commute_name}_connection{n}_status` for each interchange, reporting whether that change is actually achievable given the current expected times: **Connection OK**, **Tight Connection** (feasible but under a comfortable margin), **Delayed Connection** (you'll miss the planned train but a later one still works), or **Missed Connection** (no tracked service leaves in time). Attributes include the interchange station, arrival/departure times, buffer in minutes, and the connecting service actually matched
- The top-level `Summary`/`Status` sensors (and the `Has Disruption` binary sensor) reflect the **whole journey**: the worst case across all legs *and* all connections — so a missed connection pushes the overall status to Critical even if every individual leg is otherwise on time. The `Summary` sensor also exposes `connections` (the full per-connection detail) and `journey_feasible` (false if any connection is missed)

**Note**: Historical Reliability/Delays sensors report on-time percentage and average delay for the **combined whole journey**, not broken down by individual leg.

If you also enable "Add return journey" for a multi-leg journey, the return route reverses the entire leg sequence (e.g. Home→Interchange→Work becomes Work→Interchange→Home), not just the overall origin/destination.

## Update Intervals

The integration automatically adjusts update frequency based on time of day:

- **Peak Hours** (06:00-10:00, 16:00-20:00): Every 2 minutes
- **Off-Peak Hours**: Every 5 minutes
- **Night Time** (23:00-05:00): Every 15 minutes (or disabled if "Enable Night-Time Updates" is off)

This smart polling reduces API usage while ensuring timely updates when you need them most.

## Automation Blueprints

Ready-made [automation blueprints](https://www.home-assistant.io/docs/automation/using_blueprints/) cover the common patterns below, so you can set them up from the UI without writing YAML or templates. Each one has a dropdown that only lists this integration's sensors.

| Blueprint | What it does | Pick this sensor | Import |
|---|---|---|---|
| [Status change alert](blueprints/automation/my_rail_commute/commute_status_change.yaml) | Notifies when the commute status worsens (and optionally recovers). | Commute **Status** sensor | [![Import blueprint](https://my.home-assistant.io/badges/blueprint_import.svg)](https://my.home-assistant.io/redirect/blueprint_import/?blueprint_url=https%3A%2F%2Fgithub.com%2Fadamf83%2Fmy-rail-commute%2Fblob%2Fmain%2Fblueprints%2Fautomation%2Fmy_rail_commute%2Fcommute_status_change.yaml) |
| [Pre-departure reminder](blueprints/automation/my_rail_commute/pre_departure_reminder.yaml) | Reminds you N minutes before your next train leaves, following delays; skips cancelled trains. | **Next Train** sensor | [![Import blueprint](https://my.home-assistant.io/badges/blueprint_import.svg)](https://my.home-assistant.io/redirect/blueprint_import/?blueprint_url=https%3A%2F%2Fgithub.com%2Fadamf83%2Fmy-rail-commute%2Fblob%2Fmain%2Fblueprints%2Fautomation%2Fmy_rail_commute%2Fpre_departure_reminder.yaml) |
| [Time to leave](blueprints/automation/my_rail_commute/time_to_leave.yaml) | Tells you when to leave home for the next train: departure minus a fixed travel time minus a buffer. Optional "only when home" check. For a specific train or live travel time, use *Leave by alert*. | **Next Train** sensor | [![Import blueprint](https://my.home-assistant.io/badges/blueprint_import.svg)](https://my.home-assistant.io/redirect/blueprint_import/?blueprint_url=https%3A%2F%2Fgithub.com%2Fadamf83%2Fmy-rail-commute%2Fblob%2Fmain%2Fblueprints%2Fautomation%2Fmy_rail_commute%2Ftime_to_leave.yaml) |
| [Leave by alert](blueprints/automation/my_rail_commute/leave_by_alert.yaml) | Alerts a set number of minutes before the leave-by time of a train you choose, for example one favourite train. Can switch itself off after alerting, for a one-off journey. | A **Leave By** sensor (needs [Leave By sensors](#10-leave-by-sensors-opt-in)) | [![Import blueprint](https://my.home-assistant.io/badges/blueprint_import.svg)](https://my.home-assistant.io/redirect/blueprint_import/?blueprint_url=https%3A%2F%2Fgithub.com%2Fadamf83%2Fmy-rail-commute%2Fblob%2Fmain%2Fblueprints%2Fautomation%2Fmy_rail_commute%2Fleave_by_alert.yaml) |
| [Disruption alert](blueprints/automation/my_rail_commute/disruption_alert.yaml) | Notifies with the reasons when disruption starts (and optionally when it clears). | **Has Disruption** binary sensor | [![Import blueprint](https://my.home-assistant.io/badges/blueprint_import.svg)](https://my.home-assistant.io/redirect/blueprint_import/?blueprint_url=https%3A%2F%2Fgithub.com%2Fadamf83%2Fmy-rail-commute%2Fblob%2Fmain%2Fblueprints%2Fautomation%2Fmy_rail_commute%2Fdisruption_alert.yaml) |
| [Platform change alert](blueprints/automation/my_rail_commute/platform_change_alert.yaml) | Notifies when the platform of an upcoming train changes. | **Next Train** / **Train N** sensors | [![Import blueprint](https://my.home-assistant.io/badges/blueprint_import.svg)](https://my.home-assistant.io/redirect/blueprint_import/?blueprint_url=https%3A%2F%2Fgithub.com%2Fadamf83%2Fmy-rail-commute%2Fblob%2Fmain%2Fblueprints%2Fautomation%2Fmy_rail_commute%2Fplatform_change_alert.yaml) |
| [Connection alert](blueprints/automation/my_rail_commute/connection_alert.yaml) | Multi-leg journeys: warns about tight, delayed or missed connections and the train you would now catch. | **Connection N Status** sensors | [![Import blueprint](https://my.home-assistant.io/badges/blueprint_import.svg)](https://my.home-assistant.io/redirect/blueprint_import/?blueprint_url=https%3A%2F%2Fgithub.com%2Fadamf83%2Fmy-rail-commute%2Fblob%2Fmain%2Fblueprints%2Fautomation%2Fmy_rail_commute%2Fconnection_alert.yaml) |
| [Delay Repay alert](blueprints/automation/my_rail_commute/delay_repay_alert.yaml) | Same-day alert when a journey may qualify for Delay Repay, with deadline and claim link. | **Delay Repay Eligible** binary sensor | [![Import blueprint](https://my.home-assistant.io/badges/blueprint_import.svg)](https://my.home-assistant.io/redirect/blueprint_import/?blueprint_url=https%3A%2F%2Fgithub.com%2Fadamf83%2Fmy-rail-commute%2Fblob%2Fmain%2Fblueprints%2Fautomation%2Fmy_rail_commute%2Fdelay_repay_alert.yaml) |
| [Delay Repay claims reminder](blueprints/automation/my_rail_commute/delay_repay_reminder.yaml) | Weekly reminder of unclaimed Delay Repay journeys and the oldest deadline. | **Delay Repay Claims** sensor | [![Import blueprint](https://my.home-assistant.io/badges/blueprint_import.svg)](https://my.home-assistant.io/redirect/blueprint_import/?blueprint_url=https%3A%2F%2Fgithub.com%2Fadamf83%2Fmy-rail-commute%2Fblob%2Fmain%2Fblueprints%2Fautomation%2Fmy_rail_commute%2Fdelay_repay_reminder.yaml) |

**To use one:** click its **Import blueprint** badge (or go to **Settings** → **Automations & Scenes** → **Blueprints** → **Import Blueprint** and paste the file's GitHub URL), then **Create Automation** from it and choose your commute's sensor.

- **Notifications:** every blueprint sends a ready-made title and message (naming your commute). Pick your phone in the *Phone to notify* dropdown and you're done; until then it shows a Home Assistant notification. *Other notify service* is optional for non-app targets such as `notify.telegram`, and *Additional actions* for anything extra, such as a speaker announcement (`title` and `message` are available there).
- **Days of the week:** each blueprint lets you restrict which days it runs. The time-based ones default to Monday to Friday.
- **Requires Home Assistant 2024.10 or newer** (the integration itself still supports 2024.1). Re-import a blueprint to pick up improvements.
- The Delay Repay blueprints need Delay Repay tracking enabled for the commute, and the connection alert only applies to [multi-leg journeys](#multi-leg-journeys).
- For multi-leg journeys, point the status, disruption and next-train blueprints at the whole-journey sensors, or at a `leg` sensor to watch one leg.

The examples below remain useful if you want to write an automation by hand.

## Automation Examples

### Simple Status Change Alert (NEW!)

Get notified when your commute status changes - no templates needed!

```yaml
automation:
  - alias: "Alert on Commute Status Change"
    trigger:
      - platform: state
        entity_id: sensor.morning_commute_status
        to:
          - "Minor Delays"
          - "Major Delays"
          - "Severe Disruption"
          - "Critical"
    action:
      - service: notify.mobile_app
        data:
          title: "Commute Status: {{ states('sensor.morning_commute_status') }}"
          message: >
            Your commute has {{ state_attr('sensor.morning_commute_status', 'minor_delays_count') + state_attr('sensor.morning_commute_status', 'major_delays_count') + state_attr('sensor.morning_commute_status', 'cancelled_count') }} affected trains.
            Max delay: {{ state_attr('sensor.morning_commute_status', 'max_delay_minutes') }} minutes.
```

### Train Status Trigger (NEW!)

Alert when a specific train becomes delayed - simple state-based trigger:

```yaml
automation:
  - alias: "Alert When Next Train Delayed"
    trigger:
      - platform: state
        entity_id: sensor.morning_commute_next_train
        to: "Delayed"
    action:
      - service: notify.mobile_app
        data:
          title: "Next Train Delayed"
          message: >
            Your next train ({{ state_attr('sensor.morning_commute_next_train', 'departure_time') }})
            is delayed by {{ state_attr('sensor.morning_commute_next_train', 'delay_minutes') }} minutes.
```

### Disruption Notification

Get a mobile notification when disruption is detected:

```yaml
automation:
  - alias: "Alert on Commute Disruption"
    trigger:
      - platform: state
        entity_id: binary_sensor.morning_commute_has_disruption
        to: "on"
    action:
      - service: notify.mobile_app
        data:
          title: "Commute Disruption!"
          message: >
            {{ state_attr('binary_sensor.morning_commute_has_disruption', 'disruption_reasons')[0] }}
          data:
            priority: high
```

### Pre-Departure Reminder

Receive a notification 10 minutes before your train departs:

```yaml
automation:
  - alias: "Next Train Departure Soon"
    trigger:
      - platform: template
        value_template: >
          {% set dep = state_attr('sensor.morning_commute_next_train', 'departure_time') %}
          {% if dep %}
            {% set dep_time = today_at(dep) %}
            {{ (dep_time - now()).total_seconds() / 60 < 10 and (dep_time - now()).total_seconds() > 0 }}
          {% else %}
            false
          {% endif %}
    condition:
      - condition: time
        weekday:
          - mon
          - tue
          - wed
          - thu
          - fri
    action:
      - service: notify.mobile_app
        data:
          title: "Train Departing Soon"
          message: >
            Your train ({{ states('sensor.morning_commute_next_train') }}) departs in 10 minutes from platform
            {{ state_attr('sensor.morning_commute_next_train', 'platform') }}
```

### Smart Departure Alert

Get notified if you should leave for the station based on delays:

```yaml
automation:
  - alias: "Time to Leave for Train"
    trigger:
      - platform: template
        value_template: >
          {% set dep = state_attr('sensor.morning_commute_next_train', 'departure_time') %}
          {% set delay = state_attr('sensor.morning_commute_next_train', 'delay_minutes') | int %}
          {% if dep %}
            {% set dep_time = today_at(dep) %}
            {% set travel_time = 20 %}
            {{ (dep_time - now()).total_seconds() / 60 < (travel_time + 5) and (dep_time - now()).total_seconds() > 0 }}
          {% else %}
            false
          {% endif %}
    action:
      - service: notify.mobile_app
        data:
          title: "Time to Leave!"
          message: >
            {% set delay = state_attr('sensor.morning_commute_next_train', 'delay_minutes') | int %}
            {% if delay > 0 %}
              Your train ({{ states('sensor.morning_commute_next_train') }}) is delayed by {{ delay }} minutes. Adjust your departure time.
            {% else %}
              Leave now to catch your train ({{ states('sensor.morning_commute_next_train') }})!
            {% endif %}
```

### Monitor Specific Train

Track a specific train in your commute (e.g., your preferred service):

```yaml
automation:
  - alias: "Alert if Preferred Train is Delayed"
    trigger:
      - platform: state
        entity_id: sensor.morning_commute_train_2
        to: "Delayed"
    action:
      - service: notify.mobile_app
        data:
          title: "Your Preferred Train is Delayed"
          message: >
            Train 2 ({{ state_attr('sensor.morning_commute_train_2', 'departure_time') }}) is delayed by
            {{ state_attr('sensor.morning_commute_train_2', 'delay_minutes') }} minutes.
            {% if state_attr('sensor.morning_commute_train_2', 'delay_reason') %}
            Reason: {{ state_attr('sensor.morning_commute_train_2', 'delay_reason') }}
            {% endif %}
```

## Lovelace Card

For a better user experience, we've created a dedicated custom Lovelace card specifically designed to display your rail commute information beautifully.

### Installation

The custom Lovelace card is available in a separate repository and can be installed via HACS:

1. Open HACS in Home Assistant
2. Go to "Frontend"
3. Click the three dots in the top right corner
4. Select "Custom repositories"
5. Add `https://github.com/adamf83/lovelace-my-rail-commute-card` as repository
6. Select "Lovelace" as category
7. Click "Add"
8. Find "My Rail Commute Card" in the list
9. Click "Download"

For more information, documentation, and manual installation instructions, visit the [Lovelace My Rail Commute Card repository](https://github.com/adamf83/lovelace-my-rail-commute-card).

### Dashboard Card Example (Using Standard Cards)

Alternatively, you can create a commute card using standard Home Assistant cards:

```yaml
type: vertical-stack
cards:
  - type: entity
    entity: sensor.morning_commute_status
    name: Morning Commute Status

  - type: entity
    entity: sensor.morning_commute_summary
    name: Summary
    icon: mdi:train

  - type: conditional
    conditions:
      - entity: binary_sensor.morning_commute_has_disruption
        state: "on"
    card:
      type: markdown
      content: >
        **⚠️ Disruption Detected**

        {{ state_attr('binary_sensor.morning_commute_has_disruption', 'disruption_reasons') | join(', ') }}

  - type: entities
    title: Next Train
    entities:
      - entity: sensor.morning_commute_next_train
        name: Status
        secondary_info: last-changed
      - type: attribute
        entity: sensor.morning_commute_next_train
        attribute: departure_time
        name: Departure Time
      - type: attribute
        entity: sensor.morning_commute_next_train
        attribute: platform
        name: Platform
      - type: attribute
        entity: sensor.morning_commute_next_train
        attribute: operator
        name: Operator
      - type: attribute
        entity: sensor.morning_commute_next_train
        attribute: delay_minutes
        name: Delay (minutes)
```

## Troubleshooting

### Integration Not Showing Up

1. Ensure you've restarted Home Assistant after installation
2. Check the logs for any errors: **Settings** → **System** → **Logs**
3. Verify the `custom_components/my_rail_commute` directory exists

### Delay Repay Journeys Stay "estimated"
- Confirming arrivals needs the **Live Arrival Board** (and ideally **Service Details**) Rail Data Marketplace API keys, which are separate from the Live Departure Board key. Check **Configure** and see [Delay Repay Claims](#8-delay-repay-claims-opt-in).
- Look in the log for `Delay Repay has no arrival board API key` (key missing), `key was rejected` (wrong product or key) or `Could not confirm ... yet, will retry` (the API was unavailable).
- `could not be confirmed before its confirmation window closed` means the arrival board never reported the actual arrival within two hours of the expected time (it can't look back any further). That journey stays `estimated`, so verify the real arrival time before claiming.

### Authentication Errors

- Double-check you pasted the Rail Data Marketplace API key (the **Consumer Key**, not the Consumer Secret) from the **Live Departure Board** product's Specification tab
- "Invalid flow specified" is a Home Assistant message meaning the setup dialog expired; close it and start again
- Ensure you're subscribed to the Live Departure Boards API on Rail Data Marketplace
- Check if your Rail Data Marketplace API key has expired or needs renewal

### Invalid Station Codes

- Station codes must be exactly 3 letters
- Use CRS codes, not TIPLOC or other station identifiers
- Verify codes at [National Rail Enquiries](https://www.nationalrail.co.uk/stations/)

### No Data Showing

- Check if trains actually run on your route at this time
- Verify your time window is appropriate
- Review API status at [Rail Data Marketplace Status](https://raildata.org.uk/)
- Check Home Assistant logs for API errors

### Sensors Not Updating

- Check your update interval settings
- If during night hours, ensure "Enable Night-Time Updates" is on
- Verify network connectivity to the API
- Look for rate limit errors in logs

### Rate Limiting

The integration includes automatic retry with exponential backoff. If you see rate limit errors:
- Reduce the number of configured commutes
- Increase time windows between updates
- Disable night-time updates if not needed

## API Information

This integration uses the National Rail Darwin Live Departure Boards API:

- **Provider**: Rail Delivery Group
- **API**: Darwin LDBWS (Live Departure Boards Web Service)
- **Format**: REST/JSON
- **Rate Limits**: Fair usage policy (usually no issues with default settings)
- **Terms**: [Rail Data Marketplace Terms](https://raildata.org.uk/terms)

## Contributing

Contributions are welcome! Please see [CONTRIBUTING.md](CONTRIBUTING.md) for details.

## Support

- **Issues**: [GitHub Issues](https://github.com/adamf83/my-rail-commute/issues)
- **Discussions**: [GitHub Discussions](https://github.com/adamf83/my-rail-commute/discussions)
- **Home Assistant Community**: [Community Forum Thread](https://community.home-assistant.io/)

## License

This project is licensed under the MIT License - see the [LICENSE](LICENSE) file for details.

## Acknowledgments

- National Rail and Rail Delivery Group for providing the Darwin API
- Rail Data Marketplace for API access
- Home Assistant community for integration development resources

## Disclaimer

This is an unofficial integration and is not affiliated with, endorsed by, or connected to National Rail, Network Rail, Rail Delivery Group, or any train operating company. Use at your own risk.

Train times and information are provided by National Rail's systems. While we strive for accuracy, always verify critical journey information through official channels.

---

**Version**: 1.2.0
**Minimum Home Assistant Version**: 2024.1.0
