"""Asynchronous client for the MyMeter utility platform."""

import asyncio
import json
import re
from collections.abc import Awaitable, Callable
from datetime import date
from types import TracebackType
from zoneinfo import ZoneInfo

import aiohttp
from bs4 import BeautifulSoup, Tag

from .auth import AuthManager
from .exceptions import (
    AuthenticationError,
    DiscoveryError,
    RequestError,
    UnsupportedOperationError,
)
from .models import (
    ConsumptionRecord,
    Interval,
    Meter,
    UsageType,
    UtilityService,
)
from .parsers import parse_consumption_csv, parse_consumption_xml

type FormData = list[tuple[str, str]]

_AJAX_HEADERS = {
    "X-Requested-With": "XMLHttpRequest",
    "Accept": "application/json, text/plain, */*",
}


class MyMeterClient:
    """Asynchronous client for the MyMeter utility platform."""

    def __init__(
        self,
        base_url: str,
        remember_me: str,
        timezone: str,
        *,
        session: aiohttp.ClientSession | None = None,
        timeout: float = 60.0,
    ) -> None:
        """Initialize the MyMeter client."""
        self._auth = AuthManager(
            base_url=base_url,
            remember_me=remember_me,
            session=session,
            timeout=timeout,
        )
        self._timezone = ZoneInfo(timezone)
        self._operation_lock = asyncio.Lock()

    async def __aenter__(self) -> "MyMeterClient":
        """Enter the asynchronous context."""
        return self

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc_value: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        """Close the client when leaving the context."""
        await self.close()

    async def authenticate(self) -> None:
        """Establish an authenticated session."""
        async with self._operation_lock:
            await self._auth.authenticate()

    async def close(self) -> None:
        """Close the client and release its resources."""
        async with self._operation_lock:
            await self._auth.close()

    async def _execute[T](
        self,
        operation: Callable[[], Awaitable[T]],
    ) -> T:
        """Execute an operation with one authentication recovery attempt."""
        async with self._operation_lock:
            try:
                return await operation()

            except AuthenticationError:
                await self._auth.invalidate()
                await self._auth.authenticate()

                try:
                    return await operation()

                except AuthenticationError:
                    await self._auth.invalidate()
                    raise

    async def _read_response(
        self,
        response: aiohttp.ClientResponse,
        operation: str,
    ) -> str:
        """Read and validate an authenticated response."""
        async with response:
            if response.status != 200:
                raise RequestError(f"{operation} failed with HTTP {response.status}.")

            content = await self._auth.read_text(response)

        if self._auth._is_login_page(content):
            await self._auth.invalidate()
            raise AuthenticationError("Provider returned a login page.")

        return content

    @staticmethod
    def _attribute(element: Tag, name: str) -> str:
        """Return a string-valued HTML attribute."""
        value = element.get(name)
        return value if isinstance(value, str) else ""

    @staticmethod
    def _extract_form(content: str) -> Tag:
        """Extract the download configuration form."""
        try:
            response = json.loads(content)

        except json.JSONDecodeError:
            html = content

        else:
            if not isinstance(response, dict):
                raise DiscoveryError("Unexpected discovery response.")

            results = response.get("AjaxResults", [])

            if not isinstance(results, list):
                raise DiscoveryError("Unexpected AJAX response structure.")

            html = ""

            for result in results:
                if (
                    isinstance(result, dict)
                    and result.get("Identifier") == "#ajaxContent"
                    and isinstance(result.get("Value"), str)
                ):
                    html = result["Value"]
                    break

            if not html:
                raise DiscoveryError("Download configuration was not found.")

        soup = BeautifulSoup(html, "html.parser")
        form = soup.select_one("form#downloadOptions")

        if form is None:
            raise DiscoveryError("Provider download form was not found.")

        return form

    @classmethod
    def _options(
        cls,
        form: Tag,
        field: str,
    ) -> list[tuple[str, str]]:
        """Discover available options for a form field."""
        select = form.find("select", attrs={"name": field})

        if not isinstance(select, Tag):
            return []

        options: list[tuple[str, str]] = []

        for option in select.find_all("option"):
            value = cls._attribute(option, "value")
            name = option.get_text(strip=True)

            if value and not option.has_attr("disabled"):
                options.append((value, name))

        return options

    @classmethod
    def _serialize_form(cls, form: Tag) -> FormData:
        """Serialize the current download configuration."""
        data: FormData = []

        for element in form.find_all(["input", "select", "textarea"]):
            name = cls._attribute(element, "name")

            if not name or element.has_attr("disabled"):
                continue

            if element.name == "select":
                options = [
                    option
                    for option in element.find_all("option")
                    if not option.has_attr("disabled")
                ]

                selected = [option for option in options if option.has_attr("selected")]

                if not selected and options:
                    selected = options[:1]

                for option in selected:
                    data.append(
                        (
                            name,
                            cls._attribute(option, "value"),
                        )
                    )

            elif element.name == "textarea":
                data.append((name, element.get_text()))

            else:
                input_type = cls._attribute(
                    element,
                    "type",
                ).lower()

                if input_type in (
                    "submit",
                    "button",
                    "reset",
                    "file",
                    "image",
                ):
                    continue

                if input_type in ("checkbox", "radio") and not element.has_attr(
                    "checked"
                ):
                    continue

                data.append(
                    (
                        name,
                        cls._attribute(element, "value"),
                    )
                )

        return data

    @staticmethod
    def _set_field(
        data: FormData,
        name: str,
        value: str,
    ) -> None:
        """Replace a serialized form field."""
        data[:] = [(key, item) for key, item in data if key != name]

        data.append((name, value))

    async def _initialize_form(self) -> Tag:
        """Retrieve the initial download configuration."""
        response = await self._auth.request(
            "GET",
            "/Usage/InitializeDownloadSettings",
            headers=_AJAX_HEADERS,
        )

        content = await self._read_response(
            response,
            "Discovery",
        )

        return self._extract_form(content)

    async def _update_form(self, data: FormData) -> Tag:
        """Update the provider download configuration."""
        response = await self._auth.request(
            "POST",
            "/Usage/UpdateDownloadSettings",
            data=data,
            headers=_AJAX_HEADERS,
        )

        content = await self._read_response(
            response,
            "Configuration update",
        )

        return self._extract_form(content)

    async def _service_form(
        self,
        service: UtilityService,
    ) -> Tag:
        """Retrieve the configuration for a utility service."""
        form = await self._initialize_form()

        services = dict(self._options(form, "SelectedServiceType"))

        if service.id not in services:
            raise UnsupportedOperationError(
                "The requested utility service is unavailable."
            )

        data = self._serialize_form(form)

        if dict(data).get("SelectedServiceType") == service.id:
            return form

        self._set_field(
            data,
            "SelectedServiceType",
            service.id,
        )

        return await self._update_form(data)

    @classmethod
    def _discover_meters(
        cls,
        form: Tag,
        service: UtilityService,
    ) -> list[Meter]:
        """Discover meters associated with a utility service."""
        meters: list[Meter] = []

        for element in form.find_all("input"):
            field = cls._attribute(element, "name")

            match = re.fullmatch(
                r"Meters\[(\d+)\]\.Value",
                field,
            )

            if match is None:
                continue

            meter_id = cls._attribute(element, "value")
            index = match.group(1)

            if not meter_id:
                continue

            checkbox = form.find(
                "input",
                attrs={
                    "name": f"Meters[{index}].Selected",
                    "type": "checkbox",
                },
            )

            name = ""

            if isinstance(checkbox, Tag):
                checkbox_id = cls._attribute(
                    checkbox,
                    "id",
                )

                label = form.find(
                    "label",
                    attrs={"for": checkbox_id},
                )

                if not isinstance(label, Tag):
                    label = checkbox.find_parent("label")

                if isinstance(label, Tag):
                    name = label.get_text(" ", strip=True)

            meters.append(
                Meter(
                    id=meter_id,
                    name=name or f"Meter {meter_id}",
                    service=service,
                )
            )

        return meters

    @classmethod
    def _select_meter(
        cls,
        data: FormData,
        meter: Meter,
    ) -> None:
        """Select exactly one meter in the download form."""
        found = False

        for field, value in list(data):
            match = re.fullmatch(
                r"Meters\[(\d+)\]\.Value",
                field,
            )

            if match is None:
                continue

            selected = value == meter.id

            cls._set_field(
                data,
                f"Meters[{match.group(1)}].Selected",
                "true" if selected else "false",
            )

            found = found or selected

        if not found:
            raise UnsupportedOperationError("The requested meter is unavailable.")

    async def _meter_form(self, meter: Meter) -> Tag:
        """Retrieve the configuration for a specific meter."""
        form = await self._service_form(meter.service)
        data = self._serialize_form(form)

        self._select_meter(data, meter)

        return await self._update_form(data)

    @classmethod
    def _discover_usage_types(
        cls,
        form: Tag,
    ) -> list[UsageType]:
        """Discover available consumption measurement types."""
        usage_types: list[UsageType] = []

        for value, name in cls._options(
            form,
            "SelectedUsageType",
        ):
            match = re.search(
                r"\(([^()]+)\)\s*$",
                name,
            )

            unit = match.group(1) if match else None

            usage_types.append(
                UsageType(
                    id=value,
                    name=name,
                    unit=unit,
                )
            )

        return usage_types

    async def get_services(self) -> list[UtilityService]:
        """Discover available utility services."""

        async def operation() -> list[UtilityService]:
            form = await self._initialize_form()

            return [
                UtilityService(
                    id=value,
                    name=name,
                )
                for value, name in self._options(
                    form,
                    "SelectedServiceType",
                )
            ]

        return await self._execute(operation)

    async def get_meters(
        self,
        service: UtilityService | None = None,
    ) -> list[Meter]:
        """Discover meters for one or all utility services."""

        async def operation() -> list[Meter]:
            if service is not None:
                services = [service]

            else:
                form = await self._initialize_form()

                services = [
                    UtilityService(
                        id=value,
                        name=name,
                    )
                    for value, name in self._options(
                        form,
                        "SelectedServiceType",
                    )
                ]

            meters: list[Meter] = []

            for item in services:
                form = await self._service_form(item)

                meters.extend(self._discover_meters(form, item))

            return meters

        return await self._execute(operation)

    async def get_intervals(
        self,
        meter: Meter,
    ) -> list[Interval]:
        """Discover supported consumption intervals."""

        async def operation() -> list[Interval]:
            form = await self._meter_form(meter)

            return [
                Interval(
                    id=value,
                    name=name,
                )
                for value, name in self._options(
                    form,
                    "SelectedInterval",
                )
            ]

        return await self._execute(operation)

    async def get_usage_types(
        self,
        meter: Meter,
    ) -> list[UsageType]:
        """Discover supported consumption measurement types."""

        async def operation() -> list[UsageType]:
            form = await self._meter_form(meter)

            return self._discover_usage_types(form)

        return await self._execute(operation)

    async def get_consumption(
        self,
        meter: Meter,
        interval: Interval,
        start: date,
        end: date,
        usage_type: UsageType | None = None,
    ) -> list[ConsumptionRecord]:
        """Download historical consumption records."""
        if start > end:
            raise ValueError("Start date must not be later than end date.")

        async def operation() -> list[ConsumptionRecord]:
            form = await self._meter_form(meter)
            data = self._serialize_form(form)

            intervals = dict(self._options(form, "SelectedInterval"))

            if interval.id not in intervals:
                raise UnsupportedOperationError(
                    "The requested interval is unavailable."
                )

            self._set_field(
                data,
                "SelectedInterval",
                interval.id,
            )

            form = await self._update_form(data)

            usage_types = self._discover_usage_types(form)
            selected_usage_type = usage_type

            if selected_usage_type is None:
                if len(usage_types) != 1:
                    raise UnsupportedOperationError(
                        "An explicit usage type is required."
                    )

                selected_usage_type = usage_types[0]

            available_types = {item.id: item for item in usage_types}

            if selected_usage_type.id not in available_types:
                raise UnsupportedOperationError(
                    "The requested usage type is unavailable."
                )

            selected_usage_type = available_types[selected_usage_type.id]

            data = self._serialize_form(form)

            self._set_field(
                data,
                "SelectedUsageType",
                selected_usage_type.id,
            )

            formats = self._options(
                form,
                "SelectedFormat",
            )

            xml_format = next(
                (value for value, name in formats if "green button" in name.lower()),
                None,
            )
            csv_format = next(
                (value for value, name in formats if "csv" in name.lower()),
                None,
            )
            selected_format = xml_format or csv_format

            if selected_format is None:
                raise UnsupportedOperationError(
                    "Consumption downloads are unavailable."
                )

            self._set_field(
                data,
                "SelectedFormat",
                selected_format,
            )

            form = await self._update_form(data)
            data = self._serialize_form(form)

            self._select_meter(data, meter)
            self._set_field(data, "SelectedFormat", selected_format)

            self._set_field(
                data,
                "Start",
                start.isoformat(),
            )

            self._set_field(
                data,
                "End",
                end.isoformat(),
            )

            self._set_field(
                data,
                "FileFormat",
                "download-usage-xml" if xml_format else "download-usage-csv",
            )

            if not xml_format:
                for field, _ in list(data):
                    if re.fullmatch(r"ColumnOptions\[\d+\]\.Checked", field):
                        self._set_field(data, field, "false")

            response = await self._auth.request(
                "POST",
                "/Usage/Download",
                data=data,
            )

            content = await self._read_response(
                response,
                "Consumption download",
            )

            if xml_format:
                return parse_consumption_xml(
                    content, meter.id, selected_usage_type.unit
                )

            return parse_consumption_csv(
                content=content,
                meter_id=meter.id,
                timezone=self._timezone,
                unit=selected_usage_type.unit,
            )

        return await self._execute(operation)
