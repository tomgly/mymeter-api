# MyMeter API

[![PyPI](https://img.shields.io/pypi/v/mymeter-utility?style=flat-square)](https://pypi.org/project/mymeter-utility/)
[![Python](https://img.shields.io/badge/python-3.12%2B-blue?style=flat-square)](https://www.python.org/)
[![CI](https://img.shields.io/github/actions/workflow/status/tomgly/mymeter-api/ci.yml?branch=main&style=flat-square&label=CI)](https://github.com/tomgly/mymeter-api/actions/workflows/ci.yml)
[![Downloads](https://img.shields.io/pypi/dm/mymeter-utility?style=flat-square)](https://pypi.org/project/mymeter-utility/)
[![License](https://img.shields.io/github/license/tomgly/mymeter-api?style=flat-square)](LICENSE)

An asynchronous Python client for discovering utility meters and retrieving historical consumption data from MyMeter-powered utility portals.

## Features

- Async HTTP client built on `aiohttp`.
- RememberMe cookie authentication; no account password required.
- Automatic session recovery and CSRF token refresh.
- Dynamic discovery of services, meters, intervals, and usage types.
- Historical consumption downloads with timezone-aware UTC timestamps.
- Daylight saving time handling and precise `Decimal` values.
- Typed API, structured exceptions, and optional external HTTP connector reuse.

## Provider Compatibility

The following provider has been verified through live testing:

| Provider | Location | Utility | Verified intervals |
| --- | --- | --- | --- |
| City of Lawrence | Kansas, US | Water | Hourly, Daily, Weekly, Billing |

Other MyMeter-powered providers and utility types may work but have not yet been verified. Provider compatibility reports are welcome.

## Requirements

- Python 3.12 or later
- A MyMeter-powered utility account
- The provider's `MM_RememberMe` cookie
- The provider's IANA timezone

## Installation

Install from PyPI:

```bash
pip install mymeter-utility
```

## Quick Start

Set these environment variables before running the example:

```dotenv
MYMETER_URL=https://your-provider.example
MM_REMEMBER_ME=your-cookie-value
MYMETER_TIMEZONE=America/Chicago
```

```python
import asyncio
import os
from datetime import date, timedelta

from mymeter_api import MyMeterClient


async def main() -> None:
    async with MyMeterClient(
        base_url=os.environ["MYMETER_URL"],
        remember_me=os.environ["MM_REMEMBER_ME"],
        timezone=os.environ["MYMETER_TIMEZONE"],
    ) as client:
        meters = await client.get_meters()
        end = date.today()
        start = end - timedelta(days=7)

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

                    for record in records:
                        print(record.timestamp, record.value, record.unit)


asyncio.run(main())
```

## Documentation

- [API Reference](docs/API.md) — methods, models, exceptions, and usage details
- [Technical Specification](docs/SPEC.md) — implementation and protocol details
- [Examples](examples/)
- [Changelog](CHANGELOG.md)
- [Contributing](CONTRIBUTING.md)
- [Security Policy](SECURITY.md)

## Home Assistant

[MyMeter for Home Assistant](https://github.com/tomgly/ha-mymeter) is a separate
custom integration powered by this library. It discovers utility meters and
usage types, monitors current-month consumption, and imports historical hourly
readings into the Home Assistant Energy Dashboard. It requires Home Assistant
2026.12.0 or later.

Use the button below to open the MyMeter repository in your Home Assistant
Marketplace.

[![Open your Home Assistant instance and open a repository in the Marketplace.](https://my.home-assistant.io/badges/marketplace_repository.svg)](https://my.home-assistant.io/redirect/marketplace_repository/?owner=tomgly&repository=ha-mymeter&category=integration)

See the integration's [installation instructions](https://github.com/tomgly/ha-mymeter#installation)
for manual installation and the [configuration guide](https://github.com/tomgly/ha-mymeter#configuration)
for initial setup.

## License

Licensed under the MIT License. See [LICENSE](LICENSE) for details.

## Disclaimer

This is an independent, unofficial project and is not affiliated with, endorsed by, or supported by MyMeter, its developers, or participating utility providers.
