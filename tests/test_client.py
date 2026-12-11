"""Tests for the public MyMeter client."""

import json
from datetime import UTC, date, datetime
from decimal import Decimal

import aiohttp
import pytest

from mymeter_api import (
    AuthenticationError,
    DataParsingError,
    DiscoveryError,
    Interval,
    Meter,
    MyMeterClient,
    RequestError,
    UnsupportedOperationError,
    UsageType,
    UtilityService,
)

from .conftest import (
    BASE_URL,
    DOWNLOAD_FORM,
    GREEN_BUTTON_XML,
    LOGIN_REDIRECT,
    REMEMBER_ME,
    TIMEZONE,
    MockHTTP,
)

INITIALIZE = "/Usage/InitializeDownloadSettings"
UPDATE = "/Usage/UpdateDownloadSettings"
DOWNLOAD = "/Usage/Download"
GREEN_BUTTON_FORM = DOWNLOAD_FORM.replace(
    '<option value="2" selected>CSV</option>',
    '<option value="1">Green Button</option><option value="2" selected>CSV</option>',
)

SERVICE = UtilityService(id="2", name="Water")

METER = Meter(
    id="100",
    name="Test Water Meter",
    service=SERVICE,
)

HOURLY = Interval(id="5", name="Hourly")
DAILY = Interval(id="6", name="Daily")

CONSUMPTION = UsageType(
    id="1",
    name="Consumption (gal)",
    unit="gal",
)

START = date(2026, 1, 1)
END = date(2026, 1, 2)


def create_client() -> MyMeterClient:
    """Create a client with synthetic credentials."""
    return MyMeterClient(
        base_url=BASE_URL,
        remember_me=REMEMBER_ME,
        timezone=TIMEZONE,
    )


def ajax_response(html: str) -> str:
    """Wrap HTML in a synthetic AJAX response."""
    return json.dumps(
        {
            "AjaxResults": [
                {
                    "Identifier": "#ajaxContent",
                    "Action": "Replace",
                    "Value": html,
                }
            ],
            "Data": None,
        }
    )


def queue_meter_form(
    mock_http: MockHTTP,
    form: str = DOWNLOAD_FORM,
) -> None:
    """Queue the requests required to configure a meter."""
    response = ajax_response(form)

    mock_http.get(INITIALIZE, body=response)
    mock_http.post(UPDATE, body=response)


def queue_consumption_form(
    mock_http: MockHTTP,
    form: str = DOWNLOAD_FORM,
) -> None:
    """Queue the requests required before a consumption download."""
    queue_meter_form(mock_http, form)

    response = ajax_response(form)

    mock_http.post(UPDATE, body=response)
    mock_http.post(UPDATE, body=response)


async def test_authenticate(mock_http: MockHTTP) -> None:
    mock_http.authenticate()

    async with create_client() as client:
        await client.authenticate()

        assert client._auth.authenticated

    mock_http.assert_complete()


async def test_context_manager() -> None:
    client = create_client()

    async with client as active_client:
        assert active_client is client

    assert not client._auth.authenticated


async def test_close() -> None:
    client = create_client()

    await client.close()
    await client.close()

    with pytest.raises(RuntimeError):
        await client.authenticate()


async def test_external_session_lifecycle(
    mock_http: MockHTTP,
) -> None:
    mock_http.authenticate()

    async with aiohttp.ClientSession() as session:
        async with MyMeterClient(
            base_url=BASE_URL,
            remember_me=REMEMBER_ME,
            timezone=TIMEZONE,
            session=session,
        ) as client:
            await client.authenticate()

            internal = await client._auth._get_session()

            assert internal.connector is session.connector
            assert internal is not session

        assert internal.closed
        assert not session.closed

    mock_http.assert_complete()


async def test_get_services(
    mock_http: MockHTTP,
    download_response: str,
) -> None:
    mock_http.authenticate()
    mock_http.get(INITIALIZE, body=download_response)

    async with create_client() as client:
        services = await client.get_services()

    assert services == [SERVICE]

    mock_http.assert_complete()


async def test_get_multiple_services(
    mock_http: MockHTTP,
) -> None:
    form = DOWNLOAD_FORM.replace(
        '<option value="2" selected>Water</option>',
        (
            '<option value="2" selected>Water</option>'
            '<option value="1">Electricity</option>'
            '<option value="3">Gas</option>'
        ),
    )

    mock_http.authenticate()
    mock_http.get(INITIALIZE, body=ajax_response(form))

    async with create_client() as client:
        services = await client.get_services()

    assert services == [
        SERVICE,
        UtilityService(id="1", name="Electricity"),
        UtilityService(id="3", name="Gas"),
    ]

    mock_http.assert_complete()


async def test_disabled_service(
    mock_http: MockHTTP,
) -> None:
    form = DOWNLOAD_FORM.replace(
        '<option value="2" selected>Water</option>',
        (
            '<option value="2" selected>Water</option>'
            '<option value="3" disabled>Gas</option>'
            '<option value="">Select service</option>'
        ),
    )

    mock_http.authenticate()
    mock_http.get(INITIALIZE, body=ajax_response(form))

    async with create_client() as client:
        services = await client.get_services()

    assert services == [SERVICE]

    mock_http.assert_complete()


async def test_get_meters(
    mock_http: MockHTTP,
    download_response: str,
) -> None:
    mock_http.authenticate()

    mock_http.get(INITIALIZE, body=download_response)
    mock_http.get(INITIALIZE, body=download_response)

    async with create_client() as client:
        meters = await client.get_meters()

    assert meters == [METER]

    mock_http.assert_complete()


async def test_get_meters_for_service(
    mock_http: MockHTTP,
    download_response: str,
) -> None:
    mock_http.authenticate()
    mock_http.get(INITIALIZE, body=download_response)

    async with create_client() as client:
        meters = await client.get_meters(SERVICE)

    assert meters == [METER]

    mock_http.assert_complete()


async def test_get_multiple_meters(
    mock_http: MockHTTP,
) -> None:
    form = DOWNLOAD_FORM.replace(
        "</form>",
        """
        <input type="hidden" name="Meters[1].Value"
               value="200">
        <input type="checkbox" name="Meters[1].Selected"
               id="meter_1" value="true">
        <label for="meter_1">Second Water Meter</label>
        </form>
        """,
    )

    mock_http.authenticate()
    mock_http.get(INITIALIZE, body=ajax_response(form))

    async with create_client() as client:
        meters = await client.get_meters(SERVICE)

    assert meters == [
        METER,
        Meter(
            id="200",
            name="Second Water Meter",
            service=SERVICE,
        ),
    ]

    mock_http.assert_complete()


async def test_get_meter_without_label(
    mock_http: MockHTTP,
) -> None:
    form = DOWNLOAD_FORM.replace(
        '<label for="meter_0">Test Water Meter</label>',
        "",
    )

    mock_http.authenticate()
    mock_http.get(INITIALIZE, body=ajax_response(form))

    async with create_client() as client:
        meters = await client.get_meters(SERVICE)

    assert meters == [
        Meter(
            id="100",
            name="Meter 100",
            service=SERVICE,
        ),
    ]

    mock_http.assert_complete()


async def test_switch_service(
    mock_http: MockHTTP,
) -> None:
    electricity = UtilityService(
        id="1",
        name="Electricity",
    )

    initial_form = DOWNLOAD_FORM.replace(
        '<option value="2" selected>Water</option>',
        (
            '<option value="2" selected>Water</option>'
            '<option value="1">Electricity</option>'
        ),
    )

    updated_form = (
        initial_form.replace(
            '<option value="2" selected>',
            '<option value="2">',
        )
        .replace(
            '<option value="1">',
            '<option value="1" selected>',
        )
        .replace(
            "Test Water Meter",
            "Test Electricity Meter",
        )
    )

    mock_http.authenticate()

    mock_http.get(
        INITIALIZE,
        body=ajax_response(initial_form),
    )

    mock_http.post(
        UPDATE,
        body=ajax_response(updated_form),
    )

    async with create_client() as client:
        meters = await client.get_meters(electricity)

    assert meters == [
        Meter(
            id="100",
            name="Test Electricity Meter",
            service=electricity,
        ),
    ]

    data = dict(mock_http.requests[-1].kwargs["data"])

    assert data["SelectedServiceType"] == "1"

    mock_http.assert_complete()


async def test_unavailable_service(
    mock_http: MockHTTP,
    download_response: str,
) -> None:
    mock_http.authenticate()
    mock_http.get(INITIALIZE, body=download_response)

    async with create_client() as client:
        with pytest.raises(UnsupportedOperationError):
            await client.get_meters(UtilityService(id="99", name="Unknown"))

    mock_http.assert_complete()


async def test_get_intervals(
    mock_http: MockHTTP,
) -> None:
    mock_http.authenticate()
    queue_meter_form(mock_http)

    async with create_client() as client:
        intervals = await client.get_intervals(METER)

    assert intervals == [
        HOURLY,
        DAILY,
        Interval(id="8", name="Weekly"),
        Interval(id="7", name="Billing"),
    ]

    mock_http.assert_complete()


async def test_get_usage_types(
    mock_http: MockHTTP,
) -> None:
    mock_http.authenticate()
    queue_meter_form(mock_http)

    async with create_client() as client:
        usage_types = await client.get_usage_types(METER)

    assert usage_types == [CONSUMPTION]

    mock_http.assert_complete()


async def test_usage_type_without_unit(
    mock_http: MockHTTP,
) -> None:
    form = DOWNLOAD_FORM.replace(
        "Consumption (gal)",
        "Consumption",
    )

    mock_http.authenticate()
    queue_meter_form(mock_http, form)

    async with create_client() as client:
        usage_types = await client.get_usage_types(METER)

    assert usage_types == [
        UsageType(
            id="1",
            name="Consumption",
            unit=None,
        ),
    ]

    mock_http.assert_complete()


async def test_unavailable_meter(
    mock_http: MockHTTP,
    download_response: str,
) -> None:
    mock_http.authenticate()
    mock_http.get(INITIALIZE, body=download_response)

    unavailable = Meter(
        id="999",
        name="Unknown Meter",
        service=SERVICE,
    )

    async with create_client() as client:
        with pytest.raises(UnsupportedOperationError):
            await client.get_intervals(unavailable)

    mock_http.assert_complete()


async def test_get_consumption(
    mock_http: MockHTTP,
    consumption_csv: str,
) -> None:
    mock_http.authenticate()
    queue_consumption_form(mock_http)

    mock_http.post(DOWNLOAD, body=consumption_csv)

    async with create_client() as client:
        records = await client.get_consumption(
            meter=METER,
            interval=HOURLY,
            start=START,
            end=END,
        )

    assert len(records) == 3

    assert records[0].timestamp == datetime(2026, 1, 1, 6, tzinfo=UTC)

    assert records[0].value == Decimal("1.00")
    assert records[1].value == Decimal("2.50")
    assert records[2].value == Decimal("0.00")

    assert all(record.unit == "gal" for record in records)
    assert all(record.meter_id == "100" for record in records)

    data = dict(mock_http.requests[-1].kwargs["data"])

    assert data["Start"] == "2026-01-01"
    assert data["End"] == "2026-01-02"
    assert data["SelectedServiceType"] == "2"
    assert data["SelectedInterval"] == "5"
    assert data["SelectedUsageType"] == "1"
    assert data["SelectedFormat"] == "2"
    assert data["FileFormat"] == "download-usage-csv"
    assert data["Meters[0].Selected"] == "true"

    assert data["__RequestVerificationToken"] == "test-form-token"

    mock_http.assert_complete()


async def test_explicit_usage_type(
    mock_http: MockHTTP,
    consumption_csv: str,
) -> None:
    mock_http.authenticate()
    queue_consumption_form(mock_http)
    mock_http.post(DOWNLOAD, body=consumption_csv)

    async with create_client() as client:
        records = await client.get_consumption(
            meter=METER,
            interval=HOURLY,
            start=START,
            end=END,
            usage_type=CONSUMPTION,
        )

    assert len(records) == 3

    mock_http.assert_complete()


@pytest.mark.parametrize("offer_csv", [True, False])
async def test_get_green_button_consumption_at_dst_fall_back(
    mock_http: MockHTTP,
    offer_csv: bool,
) -> None:
    form = GREEN_BUTTON_FORM
    if not offer_csv:
        form = form.replace('<option value="2" selected>CSV</option>', "")

    mock_http.authenticate()
    queue_consumption_form(mock_http, form)
    mock_http.post(DOWNLOAD, body=GREEN_BUTTON_XML)

    async with create_client() as client:
        day = date(2026, 11, 1)
        records = await client.get_consumption(METER, HOURLY, day, day)

    assert [record.timestamp for record in records] == [
        datetime(2026, 11, 1, 7, tzinfo=UTC)
    ]
    assert records[0].value == Decimal(0)
    assert records[0].unit == "gal"
    data = dict(mock_http.requests[-1].kwargs["data"])
    assert data["SelectedFormat"] == "1"
    assert data["FileFormat"] == "download-usage-xml"
    assert data["Meters[0].Selected"] == "true"
    assert data["Start"] == data["End"] == "2026-11-01"
    mock_http.assert_complete()


@pytest.mark.parametrize("body", ["<feed>", "Start,gal\n"])
async def test_green_button_parse_error_does_not_fall_back(
    mock_http: MockHTTP,
    body: str,
) -> None:
    mock_http.authenticate()
    queue_consumption_form(mock_http, GREEN_BUTTON_FORM)
    mock_http.post(DOWNLOAD, body=body)

    async with create_client() as client:
        with pytest.raises(DataParsingError, match="Green Button"):
            await client.get_consumption(METER, HOURLY, START, END)

    mock_http.assert_complete()


@pytest.mark.parametrize("status", [200, 401])
async def test_green_button_authentication_error_does_not_fall_back(
    mock_http: MockHTTP,
    login_html: str,
    status: int,
) -> None:
    for session in ("first-session", "second-session"):
        mock_http.authenticate(session_id=session)
        queue_consumption_form(mock_http, GREEN_BUTTON_FORM)
        mock_http.post(DOWNLOAD, status=status, body=login_html)

    async with create_client() as client:
        with pytest.raises(AuthenticationError):
            await client.get_consumption(METER, HOURLY, START, END)

    downloads = [
        request for request in mock_http.requests if request.url.endswith(DOWNLOAD)
    ]
    assert [dict(request.kwargs["data"])["FileFormat"] for request in downloads] == [
        "download-usage-xml",
        "download-usage-xml",
    ]
    mock_http.assert_complete()


async def test_invalid_date_range() -> None:
    async with create_client() as client:
        with pytest.raises(ValueError):
            await client.get_consumption(
                meter=METER,
                interval=HOURLY,
                start=END,
                end=START,
            )


async def test_unavailable_interval(
    mock_http: MockHTTP,
) -> None:
    mock_http.authenticate()
    queue_meter_form(mock_http)

    async with create_client() as client:
        with pytest.raises(UnsupportedOperationError):
            await client.get_consumption(
                meter=METER,
                interval=Interval(id="99", name="Unknown"),
                start=START,
                end=END,
            )

    mock_http.assert_complete()


async def test_multiple_usage_types_require_selection(
    mock_http: MockHTTP,
) -> None:
    form = DOWNLOAD_FORM.replace(
        '<option value="1" selected>Consumption (gal)</option>',
        (
            '<option value="1" selected>Consumption (gal)</option>'
            '<option value="2">Other Usage (gal)</option>'
        ),
    )

    mock_http.authenticate()
    queue_meter_form(mock_http, form)

    mock_http.post(
        UPDATE,
        body=ajax_response(form),
    )

    async with create_client() as client:
        with pytest.raises(UnsupportedOperationError):
            await client.get_consumption(
                meter=METER,
                interval=HOURLY,
                start=START,
                end=END,
            )

    mock_http.assert_complete()


async def test_unavailable_usage_type(
    mock_http: MockHTTP,
) -> None:
    mock_http.authenticate()
    queue_meter_form(mock_http)

    mock_http.post(
        UPDATE,
        body=ajax_response(DOWNLOAD_FORM),
    )

    async with create_client() as client:
        with pytest.raises(UnsupportedOperationError):
            await client.get_consumption(
                meter=METER,
                interval=HOURLY,
                start=START,
                end=END,
                usage_type=UsageType(
                    id="99",
                    name="Unknown",
                    unit=None,
                ),
            )

    mock_http.assert_complete()


async def test_csv_format_unavailable(
    mock_http: MockHTTP,
) -> None:
    form = DOWNLOAD_FORM.replace(
        '<option value="2" selected>CSV</option>',
        "",
    )

    mock_http.authenticate()
    queue_meter_form(mock_http, form)

    mock_http.post(
        UPDATE,
        body=ajax_response(form),
    )

    async with create_client() as client:
        with pytest.raises(UnsupportedOperationError):
            await client.get_consumption(
                meter=METER,
                interval=HOURLY,
                start=START,
                end=END,
            )

    mock_http.assert_complete()


async def test_empty_consumption(
    mock_http: MockHTTP,
) -> None:
    mock_http.authenticate()
    queue_consumption_form(mock_http)

    mock_http.post(
        DOWNLOAD,
        body="Start,gal\n",
    )

    async with create_client() as client:
        records = await client.get_consumption(
            meter=METER,
            interval=HOURLY,
            start=START,
            end=END,
        )

    assert records == []

    mock_http.assert_complete()


async def test_invalid_consumption_response(
    mock_http: MockHTTP,
) -> None:
    mock_http.authenticate()
    queue_consumption_form(mock_http)

    mock_http.post(
        DOWNLOAD,
        body="<html>Unexpected response</html>",
    )

    async with create_client() as client:
        with pytest.raises(DataParsingError):
            await client.get_consumption(
                meter=METER,
                interval=HOURLY,
                start=START,
                end=END,
            )

    mock_http.assert_complete()


async def test_download_server_error(
    mock_http: MockHTTP,
) -> None:
    mock_http.authenticate()
    queue_consumption_form(mock_http)

    mock_http.post(DOWNLOAD, status=500)

    async with create_client() as client:
        with pytest.raises(RequestError, match="HTTP 500"):
            await client.get_consumption(
                meter=METER,
                interval=HOURLY,
                start=START,
                end=END,
            )

    mock_http.assert_complete()


async def test_discovery_server_error(
    mock_http: MockHTTP,
) -> None:
    mock_http.authenticate()
    mock_http.get(INITIALIZE, status=500)

    async with create_client() as client:
        with pytest.raises(RequestError, match="HTTP 500"):
            await client.get_services()

    mock_http.assert_complete()


@pytest.mark.parametrize(
    "content",
    [
        "",
        "[]",
        "{}",
        '{"AjaxResults": null}',
        '{"AjaxResults": []}',
        '{"AjaxResults": [null]}',
        '{"AjaxResults": [{"Identifier": "#other"}]}',
        "<html><body>No form</body></html>",
        "{invalid json}",
    ],
)
async def test_invalid_discovery_response(
    mock_http: MockHTTP,
    content: str,
) -> None:
    mock_http.authenticate()
    mock_http.get(INITIALIZE, body=content)

    async with create_client() as client:
        with pytest.raises(DiscoveryError):
            await client.get_services()

    mock_http.assert_complete()


async def test_plain_html_discovery(
    mock_http: MockHTTP,
) -> None:
    mock_http.authenticate()
    mock_http.get(INITIALIZE, body=DOWNLOAD_FORM)

    async with create_client() as client:
        services = await client.get_services()

    assert services == [SERVICE]

    mock_http.assert_complete()


@pytest.mark.parametrize("status", [401, 403, 302])
async def test_session_recovery_http_status(
    mock_http: MockHTTP,
    download_response: str,
    status: int,
) -> None:
    mock_http.authenticate(session_id="first-session")
    mock_http.get(INITIALIZE, status=status)

    mock_http.authenticate(session_id="second-session")
    mock_http.get(INITIALIZE, body=download_response)

    async with create_client() as client:
        services = await client.get_services()

    assert services == [SERVICE]

    assert len(mock_http.requests) == 4

    assert mock_http.requests[1].cookies["MM_SID"] == "first-session"

    assert mock_http.requests[3].cookies["MM_SID"] == "second-session"

    mock_http.assert_complete()


async def test_session_recovery_ajax_redirect(
    mock_http: MockHTTP,
    download_response: str,
) -> None:
    mock_http.authenticate(session_id="first-session")

    mock_http.get(
        INITIALIZE,
        body=json.dumps(LOGIN_REDIRECT),
    )

    mock_http.authenticate(session_id="second-session")
    mock_http.get(INITIALIZE, body=download_response)

    async with create_client() as client:
        services = await client.get_services()

    assert services == [SERVICE]

    mock_http.assert_complete()


async def test_session_recovery_html_login(
    mock_http: MockHTTP,
    login_html: str,
    download_response: str,
) -> None:
    mock_http.authenticate(session_id="first-session")
    mock_http.get(INITIALIZE, body=login_html)

    mock_http.authenticate(session_id="second-session")
    mock_http.get(INITIALIZE, body=download_response)

    async with create_client() as client:
        services = await client.get_services()

    assert services == [SERVICE]

    mock_http.assert_complete()


async def test_session_recovery_retry_limit(
    mock_http: MockHTTP,
) -> None:
    mock_http.authenticate(session_id="first-session")
    mock_http.get(INITIALIZE, status=401)

    mock_http.authenticate(session_id="second-session")
    mock_http.get(INITIALIZE, status=401)

    async with create_client() as client:
        with pytest.raises(AuthenticationError):
            await client.get_services()

        assert not client._auth.authenticated

    assert len(mock_http.requests) == 4

    mock_http.assert_complete()


async def test_reauthentication_failure(
    mock_http: MockHTTP,
) -> None:
    mock_http.authenticate()
    mock_http.get(INITIALIZE, status=401)

    mock_http.get("/Dashboard", status=403)

    async with create_client() as client:
        with pytest.raises(AuthenticationError):
            await client.get_services()

        assert not client._auth.authenticated

    mock_http.assert_complete()


async def test_download_recovery_refreshes_csrf(
    mock_http: MockHTTP,
    consumption_csv: str,
) -> None:
    old_form = DOWNLOAD_FORM.replace(
        "test-form-token",
        "old-form-token",
    )

    new_form = DOWNLOAD_FORM.replace(
        "test-form-token",
        "new-form-token",
    )

    mock_http.authenticate(
        session_id="first-session",
        token="old-dashboard-token",
    )

    queue_consumption_form(mock_http, old_form)

    mock_http.post(
        DOWNLOAD,
        body=json.dumps(LOGIN_REDIRECT),
    )

    mock_http.authenticate(
        session_id="second-session",
        token="new-dashboard-token",
    )

    queue_consumption_form(mock_http, new_form)

    mock_http.post(
        DOWNLOAD,
        body=consumption_csv,
    )

    async with create_client() as client:
        records = await client.get_consumption(
            meter=METER,
            interval=HOURLY,
            start=START,
            end=END,
        )

    assert len(records) == 3

    downloads = [
        request
        for request in mock_http.requests
        if request.url == f"{BASE_URL}{DOWNLOAD}"
    ]

    assert len(downloads) == 2

    first_data = dict(downloads[0].kwargs["data"])
    second_data = dict(downloads[1].kwargs["data"])

    assert first_data["__RequestVerificationToken"] == "old-form-token"

    assert second_data["__RequestVerificationToken"] == "new-form-token"

    assert downloads[0].cookies["MM_SID"] == "first-session"
    assert downloads[1].cookies["MM_SID"] == "second-session"

    assert downloads[1].cookies["__RequestVerificationToken"] == "new-dashboard-token"

    mock_http.assert_complete()
