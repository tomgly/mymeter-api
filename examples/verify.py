"""Verify consumption retrieval for all supported intervals."""

import asyncio
import os
from datetime import datetime, timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo

from dotenv import load_dotenv

from mymeter_api import MyMeterClient, MyMeterError


async def main() -> None:
    load_dotenv()

    timezone = os.environ["MYMETER_TIMEZONE"]
    end = datetime.now(ZoneInfo(timezone)).date()
    start = end - timedelta(days=90)

    async with MyMeterClient(
        base_url=os.environ["MYMETER_URL"],
        remember_me=os.environ["MM_REMEMBER_ME"],
        timezone=timezone,
    ) as client:
        meters = await client.get_meters()

        for meter in meters:
            print(f"\nMeter: {meter.name}")
            print(f"Date range: {start} - {end}")

            intervals = await client.get_intervals(meter)

            for interval in intervals:
                print(f"\n--- {interval.name} ---")

                try:
                    records = await client.get_consumption(
                        meter=meter,
                        interval=interval,
                        start=start,
                        end=end,
                    )

                    print(f"Records: {len(records)}")

                    if not records:
                        print("No records available.")
                        continue

                    timestamps = {record.timestamp for record in records}

                    missing = sum(record.value is None for record in records)

                    duplicates = len(records) - len(timestamps)

                    total = sum(
                        (
                            record.value
                            for record in records
                            if record.value is not None
                        ),
                        Decimal("0"),
                    )

                    print(f"First: {records[0].timestamp.isoformat()}")
                    print(f"Last: {records[-1].timestamp.isoformat()}")
                    print(f"Unit: {records[0].unit}")
                    print(f"Missing values: {missing}")
                    print(f"Duplicate timestamps: {duplicates}")
                    print(f"Total: {total} {records[0].unit}")
                    print("Status: PASS")

                except MyMeterError as error:
                    print(f"Status: FAIL ({type(error).__name__})")
                    print(f"Error: {error}")


if __name__ == "__main__":
    asyncio.run(main())
