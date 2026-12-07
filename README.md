# MyMeter API

[![PyPI](https://img.shields.io/pypi/v/mymeter-api?style=flat-square)](https://pypi.org/project/mymeter-api/)
[![Python](https://img.shields.io/badge/python-3.12%2B-blue?style=flat-square)](https://www.python.org/)
[![CI](https://img.shields.io/github/actions/workflow/status/tomgly/mymeter-api/ci.yml?branch=main&style=flat-square&label=CI)](https://github.com/tomgly/mymeter-api/actions/workflows/ci.yml)
[![Downloads](https://img.shields.io/pypi/dm/mymeter-api?style=flat-square)](https://pypi.org/project/mymeter-api/)
[![License](https://img.shields.io/github/license/tomgly/mymeter-api?style=flat-square)](LICENSE)

An asynchronous Python client for the MyMeter utility monitoring platform.

MyMeter API provides a programmatic interface for discovering utility meters and retrieving historical consumption data from MyMeter-powered utility portals.

## Features

- Asynchronous HTTP communication using `aiohttp`.
- RememberMe cookie authentication without storing account passwords.
- Automatic session recovery and CSRF token refresh.
- Dynamic utility service and meter discovery.
- Dynamic discovery of available consumption intervals and usage types.
- Historical consumption data retrieval through CSV downloads.
- Timezone-aware timestamps normalized to UTC.
- Daylight saving time handling.
- Decimal-based consumption values.
- Support for multiple utility services and meters.
- Isolated cookie management.
- Optional integration with an existing `aiohttp.ClientSession`.
- Typed public API and structured exceptions.

## Supported Providers

MyMeter API is designed to work with MyMeter-powered utility portals without hardcoded provider-specific service or meter identifiers.

The following provider has been verified through live testing:

| Provider | Location | Utility | Status |
| --- | --- | --- | --- |
| City of Lawrence | Kansas, United States | Water | Verified |

The following consumption intervals have been verified with the City of Lawrence:

- Hourly
- Daily
- Weekly
- Billing

Other MyMeter providers and utility types may work but have not yet been verified through live testing.

Provider compatibility reports are welcome.

## Requirements

- Python 3.12 or later.
- An existing account with a MyMeter-powered utility provider.
- A valid `MM_RememberMe` authentication cookie.
- The IANA timezone used by the utility provider.

## Installation

Once the package is published to PyPI:

```bash
pip install mymeter-api
```

To install directly from the source repository:

```bash
pip install git+https://github.com/tomgly/mymeter-api.git
```

## Authentication

MyMeter API authenticates using the `MM_RememberMe` cookie issued by the utility provider.

To obtain the cookie:

1. Open your utility provider's MyMeter portal in a web browser.
2. Sign in with the Remember Me option enabled.
3. Open the browser's developer tools.
4. Navigate to the cookies stored for the utility provider's domain.
5. Locate the `MM_RememberMe` cookie.
6. Copy its value and store it securely.

The library uses this cookie to establish an authenticated session and automatically obtain the required session cookies and CSRF tokens.

Account passwords are not required.

The RememberMe cookie is a sensitive authentication credential. Do not commit it to source control, include it in logs, or share it in public issue reports.

If the provider invalidates the RememberMe cookie, a new cookie must be obtained.

## Quick Start

Set the following environment variables:

```dotenv
MYMETER_URL=
MM_REMEMBER_ME=
MYMETER_TIMEZONE=
```

The provider URL must be an HTTPS origin, and the timezone must be a valid IANA timezone identifier.

The following example discovers available meters and retrieves hourly consumption data.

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
        meters = await client.get_meters()

        end = datetime.now(ZoneInfo(timezone)).date()
        start = end - timedelta(days=7)

        for meter in meters:
            print(f"Meter: {meter.name}")

            intervals = await client.get_intervals(meter)

            hourly = next(
                (
                    interval
                    for interval in intervals
                    if interval.name.casefold() == "hourly"
                ),
                None,
            )

            if hourly is None:
                continue

            usage_types = await client.get_usage_types(meter)

            for usage_type in usage_types:
                records = await client.get_consumption(
                    meter=meter,
                    interval=hourly,
                    start=start,
                    end=end,
                    usage_type=usage_type,
                )

                for record in records:
                    print(
                        record.timestamp,
                        record.value,
                        record.unit,
                    )


asyncio.run(main())
```

Environment variables must be configured before running the example. The library does not automatically load `.env` files.

## API Overview

| Method | Description |
| --- | --- |
| `authenticate()` | Establish an authenticated session. |
| `get_services()` | Discover available utility services. |
| `get_meters()` | Discover available meters. |
| `get_intervals()` | Discover supported consumption intervals. |
| `get_usage_types()` | Discover supported usage types. |
| `get_consumption()` | Retrieve historical consumption records. |
| `close()` | Close the client's internal HTTP session. |

Authentication is performed automatically when required.

See the [API Reference](docs/API.md) for complete method signatures, data models, examples, and exception handling.

## Home Assistant Integration

A separate Home Assistant integration powered by MyMeter API is under development.

The integration is intended to provide historical utility consumption data for Home Assistant's Energy dashboard, including water consumption monitoring.

Home Assistant-specific functionality is not included in this Python library.

## Documentation

- [API Reference](docs/API.md)
- [Technical Specification](docs/SPEC.md)
- [Examples](examples/)
- [Changelog](CHANGELOG.md)
- [Contributing](CONTRIBUTING.md)
- [Security Policy](SECURITY.md)

## Development

Clone the repository:

```bash
git clone https://github.com/tomgly/mymeter-api.git
cd mymeter-api
```

Create a virtual environment:

```bash
python -m venv .venv
```

Activate the environment on Windows:

```powershell
.\.venv\Scripts\Activate.ps1
```

Or on Linux and macOS:

```bash
source .venv/bin/activate
```

Install the development dependencies:

```bash
python -m pip install -e ".[dev]"
```

Run the quality checks:

```bash
ruff format --check src tests
ruff check src tests
mypy src
pytest
```

Generate a coverage report:

```bash
pytest --cov=mymeter_api --cov-report=term-missing
```

The initial release has been locally validated with 185 passing automated tests and 97% combined statement and branch coverage.

Live provider verification is performed separately from the automated test suite.

## Contributing

Contributions, bug reports, and provider compatibility reports are welcome.

Please read the [Contributing Guidelines](CONTRIBUTING.md) before submitting a pull request.

## Security

Please refer to the [Security Policy](SECURITY.md) for information about reporting security vulnerabilities.

Never include authentication cookies, account information, or unredacted utility data in public reports.

## License

MyMeter API is licensed under the [MIT License](LICENSE).

## Disclaimer

MyMeter API is an independent, unofficial project and is not affiliated with, endorsed by, or supported by MyMeter, its developers, or participating utility providers.
