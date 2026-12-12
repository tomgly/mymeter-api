"""Authentication and session management for MyMeter."""

import asyncio
import json
from http.cookies import SimpleCookie
from typing import Any

import aiohttp
from bs4 import BeautifulSoup
from yarl import URL

from .exceptions import AuthenticationError, ConnectionError, RequestError

_AUTH_FAILURE_STATUSES = frozenset((401, 403))
_REDIRECT_STATUSES = frozenset((301, 302, 303, 307, 308))


class AuthManager:
    """Manage an isolated authenticated MyMeter session."""

    REMEMBER_ME_COOKIE = "MM_RememberMe"
    SESSION_COOKIE = "MM_SID"
    CSRF_COOKIE = "__RequestVerificationToken"

    def __init__(
        self,
        base_url: str,
        remember_me: str,
        *,
        session: aiohttp.ClientSession | None = None,
        timeout: float = 60.0,
    ) -> None:
        url = URL(base_url)

        if (
            url.scheme != "https"
            or not url.host
            or url.user is not None
            or url.password is not None
            or url.query_string
            or url.fragment
            or url.path not in ("", "/")
        ):
            raise ValueError("A valid HTTPS provider base URL is required.")

        if not remember_me.strip():
            raise ValueError("A RememberMe cookie is required.")

        if timeout <= 0:
            raise ValueError("Timeout must be greater than zero.")

        self._base_url = url.origin()
        self._remember_me = remember_me
        self._external_session = session
        self._session: aiohttp.ClientSession | None = None
        self._timeout = aiohttp.ClientTimeout(total=timeout)
        self._authenticated = False
        self._closed = False
        self._auth_lock = asyncio.Lock()

    @property
    def base_url(self) -> str:
        """Return the provider base URL."""
        return str(self._base_url)

    @property
    def authenticated(self) -> bool:
        """Return the current authentication state."""
        return self._authenticated

    async def _get_session(self) -> aiohttp.ClientSession:
        """Create or return the isolated HTTP session."""
        if self._closed:
            raise RuntimeError("The authentication manager is closed.")

        if self._external_session is not None and self._external_session.closed:
            raise RuntimeError("The external HTTP session is closed.")

        if self._session is None:
            if self._external_session is None:
                self._session = aiohttp.ClientSession(
                    cookie_jar=aiohttp.CookieJar(),
                    timeout=self._timeout,
                )
            else:
                connector = self._external_session.connector

                if connector is None or connector.closed:
                    raise RuntimeError("The external HTTP connector is closed.")

                self._session = aiohttp.ClientSession(
                    connector=connector,
                    connector_owner=False,
                    cookie_jar=aiohttp.CookieJar(),
                    timeout=self._timeout,
                )

        if self._session.closed:
            raise RuntimeError("The HTTP session is closed.")

        return self._session

    async def _reset_cookies(self) -> None:
        """Reset cookies and restore the RememberMe credential."""
        session = await self._get_session()
        session.cookie_jar.clear()

        cookies: SimpleCookie = SimpleCookie()
        cookies[self.REMEMBER_ME_COOKIE] = self._remember_me
        cookies[self.REMEMBER_ME_COOKIE]["secure"] = True
        cookies[self.REMEMBER_ME_COOKIE]["path"] = "/"

        session.cookie_jar.update_cookies(
            cookies,
            response_url=self._base_url,
        )

    def _build_url(self, path: str) -> URL:
        """Build a same-origin provider URL."""
        if not path.startswith("/") or path.startswith("//"):
            raise ValueError("A provider-relative path is required.")

        url = self._base_url.join(URL(path))

        if url.origin() != self._base_url:
            raise ValueError("Cross-origin requests are not allowed.")

        return url

    @staticmethod
    def extract_csrf_token(html: str) -> str:
        """Extract the CSRF form token."""
        soup = BeautifulSoup(html, "html.parser")

        element = soup.find(
            "input",
            attrs={"name": "__RequestVerificationToken"},
        )

        if element is None:
            raise RequestError("CSRF form token was not found.")

        value = element.get("value")

        if not isinstance(value, str) or not value:
            raise RequestError("Invalid CSRF form token.")

        return value

    @staticmethod
    def _is_ajax_login_redirect(content: str) -> bool:
        """Detect an AJAX redirect to the provider login page."""
        try:
            payload = json.loads(content)
        except json.JSONDecodeError:
            return False

        if not isinstance(payload, dict):
            return False

        results = payload.get("AjaxResults")

        if not isinstance(results, list):
            return False

        for result in results:
            if not isinstance(result, dict):
                continue

            if result.get("Action") == "Redirect" and result.get("Value") == "/":
                return True

        return False

    @staticmethod
    def _is_login_page(content: str) -> bool:
        """Detect a login form or an AJAX login redirect."""
        stripped = content.lstrip("\ufeff \t\r\n")

        if stripped.startswith("{"):
            return AuthManager._is_ajax_login_redirect(stripped)

        if not stripped.startswith("<"):
            return False

        if stripped.startswith("<?xml"):
            return False

        soup = BeautifulSoup(stripped, "html.parser")

        return (
            soup.find("input", attrs={"name": "LoginEmail"}) is not None
            and soup.find("input", attrs={"name": "LoginPassword"}) is not None
        )

    async def _send(
        self,
        method: str,
        path: str,
        **kwargs: Any,
    ) -> aiohttp.ClientResponse:
        """Send a request without following redirects."""
        session = await self._get_session()
        url = self._build_url(path)

        headers = {
            "User-Agent": "MyMeter-Utility/0.1.2",
            "Referer": f"{self.base_url}/Dashboard",
        }

        headers.update(kwargs.pop("headers", {}))

        try:
            return await session.request(
                method,
                url,
                headers=headers,
                timeout=self._timeout,
                allow_redirects=False,
                **kwargs,
            )
        except (aiohttp.ClientError, TimeoutError):
            raise ConnectionError(
                "Unable to communicate with the utility provider."
            ) from None

    @staticmethod
    async def read_text(response: aiohttp.ClientResponse) -> str:
        """Read a response body safely."""
        try:
            return await response.text()
        except (aiohttp.ClientError, TimeoutError):
            raise ConnectionError("Unable to read the provider response.") from None
        except (UnicodeError, LookupError):
            raise RequestError("Unable to decode the provider response.") from None

    async def _establish_session(self) -> None:
        """Authenticate using the RememberMe credential."""
        self._authenticated = False
        await self._reset_cookies()

        response = await self._send("GET", "/Dashboard")

        async with response:
            if (
                response.status in _AUTH_FAILURE_STATUSES
                or response.status in _REDIRECT_STATUSES
            ):
                raise AuthenticationError(
                    "The provider rejected the authentication session."
                )

            if response.status != 200:
                raise RequestError(
                    f"Dashboard request failed with HTTP {response.status}."
                )

            html = await self.read_text(response)

            if self._is_login_page(html):
                raise AuthenticationError(
                    "The RememberMe credential is invalid or expired."
                )

            session = await self._get_session()
            cookies = session.cookie_jar.filter_cookies(self._base_url)

            if self.SESSION_COOKIE not in cookies:
                raise AuthenticationError("The provider did not establish a session.")

            self.extract_csrf_token(html)

        self._authenticated = True

    async def authenticate(self) -> None:
        """Establish an authenticated session if necessary."""
        async with self._auth_lock:
            if not self._authenticated:
                await self._establish_session()

    async def invalidate(self) -> None:
        """Mark the current session as invalid."""
        async with self._auth_lock:
            self._authenticated = False

    async def request(
        self,
        method: str,
        path: str,
        **kwargs: Any,
    ) -> aiohttp.ClientResponse:
        """Send an authenticated request."""
        await self.authenticate()

        response = await self._send(method, path, **kwargs)

        if (
            response.status in _AUTH_FAILURE_STATUSES
            or response.status in _REDIRECT_STATUSES
        ):
            response.release()
            await self.invalidate()

            raise AuthenticationError(
                "The provider authentication session was rejected."
            )

        return response

    async def close(self) -> None:
        """Close the isolated session without closing an external connector."""
        if self._closed:
            return

        self._authenticated = False
        self._closed = True

        if self._session is not None:
            await self._session.close()
