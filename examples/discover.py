"""Discover available MyMeter utility services and meters."""

import asyncio
import os

from dotenv import load_dotenv

from mymeter_api import MyMeterClient


async def main() -> None:
    load_dotenv()

    async with MyMeterClient(
        base_url=os.environ["MYMETER_URL"],
        remember_me=os.environ["MM_REMEMBER_ME"],
        timezone=os.environ["MYMETER_TIMEZONE"],
    ) as client:
        await client.authenticate()

        print("Authentication successful.")

        services = await client.get_services()

        for service in services:
            print(f"\nService: {service.name}")

            meters = await client.get_meters(service)

            for meter in meters:
                print(f"  Meter: {meter.name}")

                intervals = await client.get_intervals(meter)

                for interval in intervals:
                    print(f"    Interval: {interval.name}")

                usage_types = await client.get_usage_types(meter)

                for usage_type in usage_types:
                    print(f"    Usage type: {usage_type.name}")


if __name__ == "__main__":
    asyncio.run(main())
