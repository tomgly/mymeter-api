"""Tests for MyMeter authentication and session management."""

import json
from unittest.mock import AsyncMock, MagicMock

import aiohttp
import pytest
from yarl import URL

from mymeter_api import (
    AuthenticationError,
    ConnectionError,
    RequestError,
)
from mymeter_api.auth import AuthManager

from .conftest import BASE_URL, REMEMBER_ME, MockHTTP


@pytest.mark.parametrize(
    "base_url",
    [
        "http://utility.example.com",
        "ftp://utility.example.com",
        "https://",
        "https://user:password@utility.example.com",
        "https://utility.example.com/path",
        "https://utility.example.com?query=1",
        "https://utility.example.com#fragment",
    ],
)
def test_invalid_base_url(base_url: str) -> None:
    with pytest.raises(ValueError):
        AuthManager(base_url, REMEMBER_ME)


def test_valid_base_url() -> None:
    auth = AuthManager(f"{BASE_URL}/", REMEMBER_ME)

    assert auth.base_url == BASE_URL
    assert not auth.authenticated


@pytest.mark.parametrize("remember_me", ["", " ", "\n"])
def test_invalid_remember_me(remember_me: str) -> None:
    with pytest.raises(ValueError):
        AuthManager(BASE_URL, remember_me)


@pytest.mark.parametrize("timeout", [0, -1])
def test_invalid_timeout(timeout: float) -> None:
    with pytest.raises(ValueError):
        AuthManager(
            BASE_URL,
            REMEMBER_ME,
            timeout=timeout,
        )


def test_build_url() -> None:
    auth = AuthManager(BASE_URL, REMEMBER_ME)

    assert auth._build_url("/Dashboard") == URL(f"{BASE_URL}/Dashboard")


@pytest.mark.parametrize(
    "path",
    [
        "Dashboard",
        "//other.example.com",
        "https://other.example.com",
    ],
)
def test_invalid_request_path(path: str) -> None:
    auth = AuthManager(BASE_URL, REMEMBER_ME)

    with pytest.raises(ValueError):
        auth._build_url(path)


def test_extract_csrf_token(dashboard_html: str) -> None:
    assert AuthManager.extract_csrf_token(dashboard_html) == "test-dashboard-token"


def test_missing_csrf_token() -> None:
    with pytest.raises(RequestError):
        AuthManager.extract_csrf_token("<html></html>")


@pytest.mark.parametrize(
    "html",
    [
        '<input name="__RequestVerificationToken">',
        '<input name="__RequestVerificationToken" value="">',
    ],
)
def test_invalid_csrf_token(html: str) -> None:
    with pytest.raises(RequestError):
        AuthManager.extract_csrf_token(html)


def test_detect_html_login_page(login_html: str) -> None:
    assert AuthManager._is_login_page(login_html)


def test_detect_ajax_login_redirect(
    login_redirect: dict,
) -> None:
    assert AuthManager._is_login_page(json.dumps(login_redirect))


@pytest.mark.parametrize(
    "content",
    [
        "",
        "Start,gal\n2026-01-01,1",
        "<html><body>Dashboard</body></html>",
        '{"AjaxResults": [], "Data": null}',
        '{"AjaxResults": null}',
        '{"AjaxResults": [null]}',
        '{"AjaxResults": [{"Action": "Replace"}]}',
        '{"AjaxResults": [{"Action": "Redirect", "Value": "/Dashboard"}]}',
        "{invalid json}",
    ],
)
def test_normal_response_is_not_login(content: str) -> None:
    assert not AuthManager._is_login_page(content)


async def test_authenticate(mock_http: MockHTTP) -> None:
    mock_http.authenticate()

    auth = AuthManager(BASE_URL, REMEMBER_ME)

    try:
        await auth.authenticate()

        assert auth.authenticated

        session = await auth._get_session()

        cookies = session.cookie_jar.filter_cookies(URL(BASE_URL))

        assert cookies["MM_RememberMe"].value == REMEMBER_ME
        assert cookies["MM_SID"].value == "test-session"

        assert "__RequestVerificationToken" in cookies

        assert len(mock_http.requests) == 1

        request = mock_http.requests[0]

        assert request.method == "GET"
        assert request.url == f"{BASE_URL}/Dashboard"

        assert request.cookies["MM_RememberMe"] == REMEMBER_ME

        assert request.kwargs["allow_redirects"] is False

        mock_http.assert_complete()

    finally:
        await auth.close()


async def test_authenticate_only_once(
    mock_http: MockHTTP,
) -> None:
    mock_http.authenticate()

    auth = AuthManager(BASE_URL, REMEMBER_ME)

    try:
        await auth.authenticate()
        await auth.authenticate()

        assert auth.authenticated
        assert len(mock_http.requests) == 1

        mock_http.assert_complete()

    finally:
        await auth.close()


@pytest.mark.parametrize(
    "status",
    [301, 302, 303, 307, 308, 401, 403],
)
async def test_authentication_rejected(
    mock_http: MockHTTP,
    status: int,
) -> None:
    mock_http.get("/Dashboard", status=status)

    auth = AuthManager(BASE_URL, REMEMBER_ME)

    try:
        with pytest.raises(AuthenticationError):
            await auth.authenticate()

        assert not auth.authenticated

        mock_http.assert_complete()

    finally:
        await auth.close()


async def test_dashboard_server_error(
    mock_http: MockHTTP,
) -> None:
    mock_http.get("/Dashboard", status=500)

    auth = AuthManager(BASE_URL, REMEMBER_ME)

    try:
        with pytest.raises(RequestError, match="HTTP 500"):
            await auth.authenticate()

        assert not auth.authenticated

        mock_http.assert_complete()

    finally:
        await auth.close()


async def test_expired_remember_me(
    mock_http: MockHTTP,
    login_html: str,
) -> None:
    mock_http.get(
        "/Dashboard",
        body=login_html,
    )

    auth = AuthManager(BASE_URL, REMEMBER_ME)

    try:
        with pytest.raises(AuthenticationError):
            await auth.authenticate()

        assert not auth.authenticated

        mock_http.assert_complete()

    finally:
        await auth.close()


async def test_ajax_login_redirect(
    mock_http: MockHTTP,
    login_redirect: dict,
) -> None:
    mock_http.get(
        "/Dashboard",
        body=json.dumps(login_redirect),
    )

    auth = AuthManager(BASE_URL, REMEMBER_ME)

    try:
        with pytest.raises(AuthenticationError):
            await auth.authenticate()

        assert not auth.authenticated

        mock_http.assert_complete()

    finally:
        await auth.close()


async def test_missing_session_cookie(
    mock_http: MockHTTP,
    dashboard_html: str,
) -> None:
    mock_http.get(
        "/Dashboard",
        body=dashboard_html,
    )

    auth = AuthManager(BASE_URL, REMEMBER_ME)

    try:
        with pytest.raises(
            AuthenticationError,
            match="did not establish a session",
        ):
            await auth.authenticate()

        mock_http.assert_complete()

    finally:
        await auth.close()


async def test_dashboard_missing_csrf(
    mock_http: MockHTTP,
) -> None:
    mock_http.get(
        "/Dashboard",
        body="<html><body>Dashboard</body></html>",
        cookies={"MM_SID": "test-session"},
    )

    auth = AuthManager(BASE_URL, REMEMBER_ME)

    try:
        with pytest.raises(RequestError, match="CSRF"):
            await auth.authenticate()

        assert not auth.authenticated

        mock_http.assert_complete()

    finally:
        await auth.close()


@pytest.mark.parametrize(
    "exception",
    [
        aiohttp.ClientConnectionError(),
        TimeoutError(),
    ],
)
async def test_connection_failure(
    mock_http: MockHTTP,
    exception: Exception,
) -> None:
    mock_http.get(
        "/Dashboard",
        exception=exception,
    )

    auth = AuthManager(BASE_URL, REMEMBER_ME)

    try:
        with pytest.raises(ConnectionError):
            await auth.authenticate()

        mock_http.assert_complete()

    finally:
        await auth.close()


async def test_invalidate_session(
    mock_http: MockHTTP,
) -> None:
    mock_http.authenticate()

    auth = AuthManager(BASE_URL, REMEMBER_ME)

    try:
        await auth.authenticate()

        assert auth.authenticated

        await auth.invalidate()

        assert not auth.authenticated

        mock_http.assert_complete()

    finally:
        await auth.close()


async def test_reauthentication(
    mock_http: MockHTTP,
) -> None:
    mock_http.authenticate(session_id="first-session")
    mock_http.authenticate(session_id="second-session")

    auth = AuthManager(BASE_URL, REMEMBER_ME)

    try:
        await auth.authenticate()

        session = await auth._get_session()

        cookies = session.cookie_jar.filter_cookies(URL(BASE_URL))

        assert cookies["MM_SID"].value == "first-session"

        await auth.invalidate()
        await auth.authenticate()

        cookies = session.cookie_jar.filter_cookies(URL(BASE_URL))

        assert cookies["MM_SID"].value == "second-session"
        assert cookies["MM_RememberMe"].value == REMEMBER_ME

        assert len(mock_http.requests) == 2

        assert "MM_SID" not in mock_http.requests[1].cookies

        mock_http.assert_complete()

    finally:
        await auth.close()


@pytest.mark.parametrize("status", [401, 403, 302])
async def test_request_authentication_failure(
    mock_http: MockHTTP,
    status: int,
) -> None:
    mock_http.authenticate()

    mock_http.get(
        "/Usage/InitializeDownloadSettings",
        status=status,
    )

    auth = AuthManager(BASE_URL, REMEMBER_ME)

    try:
        with pytest.raises(AuthenticationError):
            await auth.request(
                "GET",
                "/Usage/InitializeDownloadSettings",
            )

        assert not auth.authenticated

        mock_http.assert_complete()

    finally:
        await auth.close()


async def test_authenticated_request(
    mock_http: MockHTTP,
    download_response: str,
) -> None:
    mock_http.authenticate()

    mock_http.get(
        "/Usage/InitializeDownloadSettings",
        body=download_response,
    )

    auth = AuthManager(BASE_URL, REMEMBER_ME)

    try:
        response = await auth.request(
            "GET",
            "/Usage/InitializeDownloadSettings",
            headers={
                "X-Requested-With": "XMLHttpRequest",
            },
        )

        async with response:
            assert response.status == 200
            assert await response.text() == download_response

        request = mock_http.requests[-1]

        assert request.cookies["MM_SID"] == "test-session"

        assert request.kwargs["headers"]["X-Requested-With"] == "XMLHttpRequest"

        assert request.kwargs["headers"]["Referer"] == f"{BASE_URL}/Dashboard"

        assert request.kwargs["allow_redirects"] is False

        mock_http.assert_complete()

    finally:
        await auth.close()


async def test_external_session_isolation() -> None:
    async with aiohttp.ClientSession() as external:
        external.cookie_jar.update_cookies(
            {"external_cookie": "external-value"},
            response_url=URL(BASE_URL),
        )

        auth = AuthManager(
            BASE_URL,
            REMEMBER_ME,
            session=external,
        )

        try:
            internal = await auth._get_session()

            assert internal is not external
            assert internal.connector is external.connector
            assert internal.cookie_jar is not external.cookie_jar

            await auth._reset_cookies()

            internal_cookies = internal.cookie_jar.filter_cookies(URL(BASE_URL))

            external_cookies = external.cookie_jar.filter_cookies(URL(BASE_URL))

            assert "MM_RememberMe" in internal_cookies
            assert "MM_RememberMe" not in external_cookies

            assert "external_cookie" in external_cookies
            assert "external_cookie" not in internal_cookies

        finally:
            await auth.close()

        assert internal.closed
        assert not external.closed
        assert external.connector is not None
        assert not external.connector.closed


async def test_closed_external_session() -> None:
    external = aiohttp.ClientSession()
    await external.close()

    auth = AuthManager(
        BASE_URL,
        REMEMBER_ME,
        session=external,
    )

    try:
        with pytest.raises(RuntimeError):
            await auth._get_session()

    finally:
        await auth.close()


async def test_close_session() -> None:
    auth = AuthManager(BASE_URL, REMEMBER_ME)

    session = await auth._get_session()

    await auth.close()

    assert session.closed
    assert not auth.authenticated

    await auth.close()


async def test_close_without_session() -> None:
    auth = AuthManager(BASE_URL, REMEMBER_ME)

    await auth.close()

    assert not auth.authenticated


async def test_use_after_close() -> None:
    auth = AuthManager(BASE_URL, REMEMBER_ME)

    await auth.close()

    with pytest.raises(RuntimeError):
        await auth._get_session()


async def test_read_response_text() -> None:
    response = MagicMock(spec=aiohttp.ClientResponse)

    response.text = AsyncMock(return_value="Test response")

    assert await AuthManager.read_text(response) == "Test response"


@pytest.mark.parametrize(
    "exception",
    [
        aiohttp.ClientPayloadError(),
        TimeoutError(),
    ],
)
async def test_read_response_connection_error(
    exception: Exception,
) -> None:
    response = MagicMock(spec=aiohttp.ClientResponse)

    response.text = AsyncMock(side_effect=exception)

    with pytest.raises(ConnectionError):
        await AuthManager.read_text(response)


@pytest.mark.parametrize(
    "exception",
    [
        UnicodeError(),
        LookupError(),
    ],
)
async def test_read_response_decoding_error(
    exception: Exception,
) -> None:
    response = MagicMock(spec=aiohttp.ClientResponse)

    response.text = AsyncMock(side_effect=exception)

    with pytest.raises(RequestError):
        await AuthManager.read_text(response)
