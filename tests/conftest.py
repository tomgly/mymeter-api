"""Shared fixtures and HTTP mocks for MyMeter tests."""

import json
from collections import deque
from dataclasses import dataclass, field
from http.cookies import SimpleCookie
from typing import Any
from unittest.mock import AsyncMock, MagicMock

import aiohttp
import pytest
from yarl import URL

BASE_URL = "https://utility.example.com"
REMEMBER_ME = "test-remember-me"
TIMEZONE = "America/Chicago"

DASHBOARD_HTML = """
<html>
    <body>
        <input
            type="hidden"
            name="__RequestVerificationToken"
            value="test-dashboard-token"
        >
    </body>
</html>
"""

LOGIN_HTML = """
<html>
    <body>
        <form>
            <input name="LoginEmail" type="email">
            <input name="LoginPassword" type="password">
        </form>
    </body>
</html>
"""

LOGIN_REDIRECT = {
    "AjaxResults": [
        {
            "Identifier": None,
            "Action": "Redirect",
            "Value": "/",
        }
    ],
    "Data": None,
}

DOWNLOAD_FORM = """
<form id="downloadOptions" action="/Usage/Download" method="post">
    <input type="hidden" name="__RequestVerificationToken"
           value="test-form-token">

    <select name="SelectedServiceType">
        <option value="2" selected>Water</option>
    </select>

    <select name="SelectedInterval">
        <option value="5" selected>Hourly</option>
        <option value="6">Daily</option>
        <option value="8">Weekly</option>
        <option value="7">Billing</option>
    </select>

    <select name="SelectedUsageType">
        <option value="1" selected>Consumption (gal)</option>
    </select>

    <select name="SelectedFormat">
        <option value="2" selected>CSV</option>
    </select>

    <input type="hidden" name="Meters[0].Value" value="100">
    <input type="checkbox" name="Meters[0].Selected"
           id="meter_0" value="true" checked>
    <label for="meter_0">Test Water Meter</label>

    <input type="hidden" name="HasMultipleUsageTypes" value="False">
    <input type="hidden" name="FileFormat" value="download-usage-csv">
    <input type="text" name="Start" value="2026-01-01">
    <input type="text" name="End" value="2026-01-02">

    <input type="hidden" name="ColumnOptions[0].Value"
           value="AccountNumber">
    <input type="checkbox" name="ColumnOptions[0].Checked"
           value="true">
</form>
"""

CONSUMPTION_CSV = (
    "Start,gal\n"
    '"01/01/2026 12:00:00 AM","1.00"\n'
    '"01/01/2026 01:00:00 AM","2.50"\n'
    '"01/01/2026 02:00:00 AM","0.00"\n'
)

GREEN_BUTTON_XML = """<feed xmlns="http://www.w3.org/2005/Atom"
    xmlns:espi="http://naesb.org/espi">
  <entry><content><espi:ReadingType>
    <espi:powerOfTenMultiplier>0</espi:powerOfTenMultiplier>
    <espi:uom>128</espi:uom>
  </espi:ReadingType></content></entry>
  <entry><content><espi:IntervalBlock><espi:IntervalReading>
    <espi:timePeriod>
      <espi:duration>3600</espi:duration>
      <espi:start>1793516400</espi:start>
    </espi:timePeriod>
    <espi:value>0</espi:value>
  </espi:IntervalReading></espi:IntervalBlock></content></entry>
</feed>"""


@dataclass
class MockRequest:
    """Record an outgoing HTTP request."""

    method: str
    url: str
    kwargs: dict[str, Any]
    cookies: dict[str, str]


@dataclass
class MockResponse:
    """Describe a synthetic HTTP response."""

    method: str
    path: str
    status: int = 200
    body: str = ""
    headers: dict[str, str] = field(default_factory=dict)
    cookies: dict[str, str] = field(default_factory=dict)
    exception: Exception | None = None


class MockHTTP:
    """Provide deterministic HTTP responses without network access."""

    def __init__(self) -> None:
        self.responses: deque[MockResponse] = deque()
        self.requests: list[MockRequest] = []

    def add(
        self,
        method: str,
        path: str,
        *,
        status: int = 200,
        body: str = "",
        headers: dict[str, str] | None = None,
        cookies: dict[str, str] | None = None,
        exception: Exception | None = None,
    ) -> None:
        """Queue an expected HTTP response."""
        self.responses.append(
            MockResponse(
                method=method.upper(),
                path=path,
                status=status,
                body=body,
                headers=headers or {},
                cookies=cookies or {},
                exception=exception,
            )
        )

    def get(self, path: str, **kwargs: Any) -> None:
        """Queue a GET response."""
        self.add("GET", path, **kwargs)

    def post(self, path: str, **kwargs: Any) -> None:
        """Queue a POST response."""
        self.add("POST", path, **kwargs)

    def authenticate(
        self,
        *,
        session_id: str = "test-session",
        token: str = "test-dashboard-token",
    ) -> None:
        """Queue a successful authentication response."""
        self.get(
            "/Dashboard",
            body=DASHBOARD_HTML.replace(
                "test-dashboard-token",
                token,
            ),
            cookies={
                "MM_SID": session_id,
                "__RequestVerificationToken": token,
            },
        )

    async def request(
        self,
        session: aiohttp.ClientSession,
        method: str,
        url: str | URL,
        **kwargs: Any,
    ) -> aiohttp.ClientResponse:
        """Return the next expected HTTP response."""
        request_url = URL(url)

        assert request_url.origin() == URL(BASE_URL)

        request_cookies = session.cookie_jar.filter_cookies(request_url)

        self.requests.append(
            MockRequest(
                method=method.upper(),
                url=str(request_url),
                kwargs=kwargs,
                cookies={
                    name: morsel.value for name, morsel in request_cookies.items()
                },
            )
        )

        assert self.responses, f"Unexpected HTTP request: {method} {request_url}"

        expected = self.responses.popleft()

        assert method.upper() == expected.method
        assert request_url.path == expected.path

        if expected.exception is not None:
            raise expected.exception

        if expected.cookies:
            cookies = SimpleCookie()

            for name, value in expected.cookies.items():
                cookies[name] = value
                cookies[name]["path"] = "/"
                cookies[name]["secure"] = True

            session.cookie_jar.update_cookies(
                cookies,
                response_url=request_url,
            )

        response = MagicMock(spec=aiohttp.ClientResponse)

        response.status = expected.status
        response.headers = expected.headers
        response.url = request_url
        response.text = AsyncMock(return_value=expected.body)

        response.__aenter__ = AsyncMock(return_value=response)

        response.__aexit__ = AsyncMock(return_value=None)

        return response

    def assert_complete(self) -> None:
        """Verify that every expected request was performed."""
        assert not self.responses, (
            f"{len(self.responses)} expected responses were unused."
        )


@pytest.fixture
def mock_http(
    monkeypatch: pytest.MonkeyPatch,
) -> MockHTTP:
    """Replace network requests with deterministic responses."""
    mock = MockHTTP()

    async def request(
        session: aiohttp.ClientSession,
        method: str,
        url: str | URL,
        **kwargs: Any,
    ) -> aiohttp.ClientResponse:
        return await mock.request(
            session,
            method,
            url,
            **kwargs,
        )

    monkeypatch.setattr(
        aiohttp.ClientSession,
        "request",
        request,
    )

    return mock


@pytest.fixture
def dashboard_html() -> str:
    """Return a synthetic authenticated dashboard."""
    return DASHBOARD_HTML


@pytest.fixture
def login_html() -> str:
    """Return a synthetic login page."""
    return LOGIN_HTML


@pytest.fixture
def login_redirect() -> dict[str, Any]:
    """Return a synthetic AJAX login redirect."""
    return LOGIN_REDIRECT


@pytest.fixture
def download_form() -> str:
    """Return a synthetic download configuration form."""
    return DOWNLOAD_FORM


@pytest.fixture
def download_response() -> str:
    """Return a synthetic AJAX download configuration response."""
    return json.dumps(
        {
            "AjaxResults": [
                {
                    "Identifier": "#ajaxContent",
                    "Action": "Replace",
                    "Value": DOWNLOAD_FORM,
                }
            ],
            "Data": None,
        }
    )


@pytest.fixture
def consumption_csv() -> str:
    """Return synthetic consumption data."""
    return CONSUMPTION_CSV
