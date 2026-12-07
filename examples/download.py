"""Download recent utility consumption records."""

import asyncio
import os
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from dotenv import load_dotenv

from mymeter_api import MyMeterClient


async def main() -> None:
    load_dotenv()

    timezone = os.environ["MYMETER_TIMEZONE"]

    end = datetime.now(ZoneInfo(timezone)).date()
    start = end - timedelta(days=7)

    async with MyMeterClient(
        base_url=os.environ["MYMETER_URL"],
        remember_me=os.environ["MM_REMEMBER_ME"],
        timezone=timezone,
    ) as client:
        meters = await client.get_meters()

        for meter in meters:
            intervals = await client.get_intervals(meter)

            interval = next(
                (item for item in intervals if item.name.lower() == "hourly"),
                None,
            )

            if interval is None:
                print("Hourly consumption is unavailable.")
                continue

            records = await client.get_consumption(
                meter=meter,
                interval=interval,
                start=start,
                end=end,
            )

            print(f"Meter: {meter.name}")
            print(f"Records: {len(records)}")

            for record in records[:10]:
                print(
                    record.timestamp.isoformat(),
                    record.value,
                    record.unit,
                )


if __name__ == "__main__":
    asyncio.run(main())
