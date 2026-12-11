# API Reference

This document describes the public API provided by `mymeter-api`.

All network operations are asynchronous and must be awaited.

## Installation

```bash
pip install mymeter-utility
```

The PyPI installation command becomes available once the package is published.

## Imports

All public classes, data models, and exceptions can be imported directly from `mymeter_api`.

```python
from mymeter_api import (
    MyMeterClient,
    UtilityService,
    Meter,
    Interval,
    UsageType,
    ConsumptionRecord,
    MyMeterError,
    AuthenticationError,
    ConnectionError,
    RequestError,
    DiscoveryError,
    DataParsingError,
    UnsupportedOperationError,
)
```

## MyMeterClient

The `MyMeterClient` class provides the primary interface for interacting with a MyMeter utility provider.

### Constructor

```python
MyMeterClient(
    base_url: str,
    remember_me: str,
    timezone: str,
    *,
    session: aiohttp.ClientSession | None = None,
    timeout: float = 60.0,
)
```

| Parameter | Type | Required | Description |
| --- | --- | --- | --- |
| `base_url` | `str` | Yes | HTTPS origin of the utility provider. |
| `remember_me` | `str` | Yes | Value of the `MM_RememberMe` authentication cookie. |
| `timezone` | `str` | Yes | IANA timezone used by the utility provider. |
| `session` | `aiohttp.ClientSession \| None` | No | Existing HTTP session whose connector can be reused. |
| `timeout` | `float` | No | Total HTTP request timeout in seconds. Defaults to `60.0`. |

The base URL must use HTTPS and must not contain credentials, a non-root path, query parameters, or a fragment.

The timezone must be a valid IANA timezone identifier.

### Context Manager

The recommended way to use the client is through an asynchronous context manager.

```python
async with MyMeterClient(
    base_url=base_url,
    remember_me=remember_me,
    timezone=timezone,
) as client:
    services = await client.get_services()
```

The client automatically closes its internal HTTP session when the context exits.

### authenticate

```python
async def authenticate(self) -> None
```

Establish an authenticated session using the configured RememberMe cookie.

The client obtains the provider's session cookies and validates the availability of a CSRF form token.

Calling this method again while the client considers the session authenticated does not initiate another authentication request.

Explicit authentication is optional because other public methods authenticate automatically when required.

```python
await client.authenticate()
```

### get_services

```python
async def get_services(self) -> list[UtilityService]
```

Discover the utility services available to the authenticated account.

```python
services = await client.get_services()

for service in services:
    print(service.id, service.name)
```

Service identifiers and names are discovered dynamically from the provider.

### get_meters

```python
async def get_meters(
    self,
    service: UtilityService | None = None,
) -> list[Meter]
```

Discover available utility meters.

| Parameter | Type | Description |
| --- | --- | --- |
| `service` | `UtilityService \| None` | Optional utility service used to filter meter discovery. |

When no service is specified, meters are discovered across all available utility services.

```python
meters = await client.get_meters()

for meter in meters:
    print(meter.id, meter.name, meter.service.name)
```

To retrieve meters for a specific utility service:

```python
services = await client.get_services()

for service in services:
    meters = await client.get_meters(service)

    for meter in meters:
        print(meter.name)
```

The meter identifier represents the provider's internal meter identifier and may differ from the meter number displayed in the utility portal.

### get_intervals

```python
async def get_intervals(
    self,
    meter: Meter,
) -> list[Interval]
```

Discover the consumption intervals available for a meter.

```python
intervals = await client.get_intervals(meter)

for interval in intervals:
    print(interval.id, interval.name)
```

Available intervals depend on the provider and meter.

Verified interval names include Hourly, Daily, Weekly, and Billing.

### get_usage_types

```python
async def get_usage_types(
    self,
    meter: Meter,
) -> list[UsageType]
```

Discover the usage types available for a meter under the provider's current download configuration.

```python
usage_types = await client.get_usage_types(meter)

for usage_type in usage_types:
    print(
        usage_type.id,
        usage_type.name,
        usage_type.unit,
    )
```

The measurement unit is extracted from the provider's usage type label when available.

Available usage types may depend on the selected consumption interval.

### get_consumption

```python
async def get_consumption(
    self,
    meter: Meter,
    interval: Interval,
    start: date,
    end: date,
    usage_type: UsageType | None = None,
) -> list[ConsumptionRecord]
```

Retrieve historical consumption records from the utility provider.

| Parameter | Type | Required | Description |
| --- | --- | --- | --- |
| `meter` | `Meter` | Yes | Meter from which consumption data is retrieved. |
| `interval` | `Interval` | Yes | Requested consumption interval. |
| `start` | `datetime.date` | Yes | Requested start date. |
| `end` | `datetime.date` | Yes | Requested end date. |
| `usage_type` | `UsageType \| None` | No | Requested usage type. |

The start date must not be later than the end date.

The client prefers Green Button XML when the provider offers it. When Green Button is unavailable, the client uses CSV. Authentication and parsing failures are reported to the caller.

When exactly one usage type is available for the selected configuration, the client can select it automatically.

When multiple usage types are available, the caller must explicitly specify the desired usage type.

```python
from datetime import date

records = await client.get_consumption(
    meter=meter,
    interval=interval,
    start=date(2026, 1, 1),
    end=date(2026, 1, 7),
    usage_type=usage_type,
)

for record in records:
    print(
        record.timestamp,
        record.value,
        record.unit,
    )
```

#### Returned Records

Consumption records are returned in chronological order using UTC timestamps.

Consumption values are represented using `decimal.Decimal` to preserve numeric precision.

Missing values explicitly represented in the provider's CSV response are returned as `None`.

The library does not generate records for missing timestamps or replace missing consumption values with zero.

The provider determines the actual available historical date range and the interpretation of the requested date boundaries. The returned records may not cover the entire requested period.

An empty CSV containing a valid header returns an empty list.

#### Timezone Handling

Green Button records use the UTC start of each `IntervalReading`.

CSV timestamps without timezone information are interpreted using the configured IANA timezone and converted to UTC.

Timezone-aware timestamps are converted directly to UTC.

During daylight saving time transitions:

- A single ambiguous local timestamp is assigned to the earlier UTC occurrence, and a warning is logged.
- Two occurrences of the same ambiguous local timestamp are assigned to the earlier and later UTC occurrences in their original input order.
- More than two occurrences of an ambiguous timestamp raise `DataParsingError`.
- Nonexistent local timestamps raise `DataParsingError`.
- Duplicate resolved UTC timestamps raise `DataParsingError`.

### close

```python
async def close(self) -> None
```

Close the client's internal HTTP session and release its resources.

```python
await client.close()
```

Calling `close()` multiple times is safe.

A closed client must not be reused. Create a new client instance instead.

## Data Models

All public data models are immutable dataclasses.

### UtilityService

Represents a utility service available to the authenticated account.

| Field | Type | Description |
| --- | --- | --- |
| `id` | `str` | Provider-specific service identifier. |
| `name` | `str` | Display name of the utility service. |

### Meter

Represents a utility meter.

| Field | Type | Description |
| --- | --- | --- |
| `id` | `str` | Internal provider-specific meter identifier. |
| `name` | `str` | Display name of the meter. |
| `service` | `UtilityService` | Associated utility service. |

### Interval

Represents an available consumption interval.

| Field | Type | Description |
| --- | --- | --- |
| `id` | `str` | Provider-specific interval identifier. |
| `name` | `str` | Display name of the interval. |

### UsageType

Represents a measurement or consumption type.

| Field | Type | Description |
| --- | --- | --- |
| `id` | `str` | Provider-specific usage type identifier. |
| `name` | `str` | Display name of the usage type. |
| `unit` | `str \| None` | Measurement unit, when available. |

### ConsumptionRecord

Represents a single historical consumption measurement.

| Field | Type | Description |
| --- | --- | --- |
| `timestamp` | `datetime.datetime` | Timezone-aware UTC timestamp. |
| `value` | `decimal.Decimal \| None` | Consumption value or an explicitly missing value. |
| `unit` | `str` | Measurement unit. |
| `meter_id` | `str` | Internal identifier of the associated meter. |

## Authentication and Session Recovery

The client authenticates using the `MM_RememberMe` cookie.

Session cookies and CSRF tokens are obtained automatically from the utility provider.

When an operation encounters a recognized authentication failure, the client attempts to establish a new session and retry the complete operation once.

For consumption downloads, this includes retrieving the download configuration again so that the retried request uses a fresh CSRF form token.

If authentication cannot be restored, `AuthenticationError` is raised.

The RememberMe cookie must remain valid for automatic session recovery to succeed.

Operations on a single client instance are serialized to prevent overlapping authentication recovery and download configuration changes.

## External HTTP Sessions

An existing `aiohttp.ClientSession` can be supplied to reuse its HTTP connector.

```python
import aiohttp

async with aiohttp.ClientSession() as session:
    async with MyMeterClient(
        base_url=base_url,
        remember_me=remember_me,
        timezone=timezone,
        session=session,
    ) as client:
        meters = await client.get_meters()
```

The client creates its own internal HTTP session with an isolated cookie jar.

The external session's cookies are not copied or modified.

Only the external connector is reused. Other external session settings are not automatically inherited.

Closing the MyMeter client does not close the external session or its connector.

The caller is responsible for keeping the external session and connector open while the MyMeter client is in use.

## Exceptions

All library-specific exceptions inherit from `MyMeterError`.

```text
MyMeterError
├── AuthenticationError
├── ConnectionError
├── RequestError
├── DiscoveryError
├── DataParsingError
└── UnsupportedOperationError
```

| Exception | Description |
| --- | --- |
| `MyMeterError` | Base class for library-specific exceptions. |
| `AuthenticationError` | Authentication was rejected or could not be restored. |
| `ConnectionError` | Network communication, response reading, or timeout failure. |
| `RequestError` | Unexpected HTTP response, response decoding failure, or missing required CSRF token. |
| `DiscoveryError` | The provider's download configuration could not be parsed. |
| `DataParsingError` | Consumption data could not be parsed or validated. |
| `UnsupportedOperationError` | The requested service, meter, interval, usage type, or download format is unavailable. |

Standard Python exceptions may also be raised for invalid constructor arguments, invalid timezone identifiers, invalid date ranges, or incorrect client lifecycle usage.

### Exception Handling

```python
from mymeter_api import (
    AuthenticationError,
    ConnectionError,
    MyMeterError,
)

try:
    meters = await client.get_meters()

except AuthenticationError:
    print("Authentication failed. Obtain a new cookie if required.")

except ConnectionError:
    print("Unable to communicate with the utility provider.")

except MyMeterError as error:
    print(f"MyMeter operation failed: {error}")
```

## Logging

The library uses Python's standard `logging` module.

It does not configure the application's root logger.

Applications may configure logging according to their own requirements.

```python
import logging

logging.getLogger("mymeter_api").setLevel(logging.INFO)
```

Authentication credentials and private utility data should not be included in application logs.

## Complete Example

```python
import asyncio
import os
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from mymeter_api import MyMeterClient


async def main() -> None:
    timezone = os.environ["MYMETER_TIMEZONE"]

    async with MyMeterClient(
        base_url=os.environ["MYMETER_URL"],
        remember_me=os.environ["MM_REMEMBER_ME"],
        timezone=timezone,
    ) as client:
        await client.authenticate()

        end = datetime.now(ZoneInfo(timezone)).date()
        start = end - timedelta(days=7)

        services = await client.get_services()

        for service in services:
            meters = await client.get_meters(service)

            for meter in meters:
                intervals = await client.get_intervals(meter)
                usage_types = await client.get_usage_types(meter)

                for interval in intervals:
                    for usage_type in usage_types:
                        records = await client.get_consumption(
                            meter=meter,
                            interval=interval,
                            start=start,
                            end=end,
                            usage_type=usage_type,
                        )

                        print(
                            service.name,
                            meter.name,
                            interval.name,
                            usage_type.name,
                            len(records),
                        )


asyncio.run(main())
```

The example assumes that the discovered usage types are available for each requested interval. Providers with interval-dependent usage types may require explicit configuration selection and exception handling.
