"""Verify authentication recovery and cookie isolation."""

import asyncio
import os

import aiohttp
from dotenv import load_dotenv
from yarl import URL

from mymeter_api import MyMeterClient


async def main() -> None:
    load_dotenv()

    base_url = os.environ["MYMETER_URL"]
    remember_me = os.environ["MM_REMEMBER_ME"]
    timezone = os.environ["MYMETER_TIMEZONE"]

    async with aiohttp.ClientSession() as external_session:
        external_session.cookie_jar.update_cookies(
            {"test_cookie": "external-session"},
            response_url=URL(base_url),
        )

        async with MyMeterClient(
            base_url=base_url,
            remember_me=remember_me,
            timezone=timezone,
            session=external_session,
        ) as client:
            print("\n--- Initial authentication ---")

            await client.authenticate()

            services = await client.get_services()

            assert services, "No services discovered."

            print("Status: PASS")

            print("\n--- Cookie isolation ---")

            session = await client._auth._get_session()

            assert session is not external_session
            assert session.connector is external_session.connector
            assert session.cookie_jar is not external_session.cookie_jar

            external_cookies = external_session.cookie_jar.filter_cookies(
                URL(base_url)
            )

            assert "MM_RememberMe" not in external_cookies
            assert "MM_SID" not in external_cookies
            assert "__RequestVerificationToken" not in external_cookies
            assert "test_cookie" in external_cookies

            print("Status: PASS")

            print("\n--- Session recovery ---")

            session.cookie_jar.clear()

            assert client._auth.authenticated

            recovered_services = await client.get_services()

            assert recovered_services == services
            assert client._auth.authenticated

            recovered_cookies = session.cookie_jar.filter_cookies(
                URL(base_url)
            )

            assert "MM_RememberMe" in recovered_cookies
            assert "MM_SID" in recovered_cookies

            print("Status: PASS")

            print("\n--- Discovery after recovery ---")

            meters = await client.get_meters()

            assert meters, "No meters discovered after recovery."

            for meter in meters:
                intervals = await client.get_intervals(meter)
                usage_types = await client.get_usage_types(meter)

                assert intervals
                assert usage_types

                print(f"Meter: {meter.name}")
                print(f"Intervals: {len(intervals)}")
                print(f"Usage types: {len(usage_types)}")

            print("Status: PASS")

        print("\n--- External session lifecycle ---")

        assert not external_session.closed
        assert external_session.connector is not None
        assert not external_session.connector.closed
        assert session.closed

        print("Status: PASS")

    print("\nAll authentication checks passed.")


if __name__ == "__main__":
    asyncio.run(main())
