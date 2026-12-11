"""Consumption data parsing utilities."""

import csv
import logging
from collections import Counter
from datetime import UTC, datetime
from decimal import Decimal, InvalidOperation
from io import StringIO
from xml.etree import ElementTree as ET
from zoneinfo import ZoneInfo

from .exceptions import DataParsingError
from .models import ConsumptionRecord

_LOGGER = logging.getLogger(__name__)
_GREEN_BUTTON_NAMESPACES = {
    "atom": "http://www.w3.org/2005/Atom",
    "espi": "http://naesb.org/espi",
}

_DATE_FORMATS = (
    "%m/%d/%Y %I:%M:%S %p",
    "%m/%d/%Y %I:%M %p",
    "%m/%d/%Y %H:%M:%S",
    "%m/%d/%Y %H:%M",
    "%m/%d/%Y",
    "%Y-%m-%d %H:%M:%S",
    "%Y-%m-%d %H:%M",
    "%Y-%m-%d",
)

_MISSING_VALUES = frozenset(("", "-", "--", "n/a", "null"))

_TIMESTAMP_HEADERS = frozenset(
    ("start", "end", "date", "read date", "readdate", "timestamp")
)


def _parse_datetime(value: str) -> datetime:
    """Parse a provider timestamp."""
    value = value.strip()

    try:
        return datetime.fromisoformat(value)
    except ValueError:
        pass

    for date_format in _DATE_FORMATS:
        try:
            return datetime.strptime(value, date_format)
        except ValueError:
            continue

    raise DataParsingError("Unsupported consumption timestamp format.")


def _utc_candidates(
    parsed: datetime,
    timezone: ZoneInfo,
) -> list[datetime]:
    """Return valid UTC candidates for a timestamp."""
    if parsed.tzinfo is not None:
        return [parsed.astimezone(UTC)]

    candidates: set[datetime] = set()

    for fold in (0, 1):
        local = parsed.replace(tzinfo=timezone, fold=fold)
        utc = local.astimezone(UTC)

        if utc.astimezone(timezone).replace(tzinfo=None) == parsed:
            candidates.add(utc)

    if not candidates:
        raise DataParsingError("Nonexistent local timestamp.")

    return sorted(candidates)


def parse_timestamp(value: str, timezone: ZoneInfo) -> datetime:
    """Parse a timestamp and convert it to UTC."""
    parsed = _parse_datetime(value)
    candidates = _utc_candidates(parsed, timezone)

    if len(candidates) > 1:
        _LOGGER.warning("Ambiguous local timestamp; using the earlier UTC occurrence.")

    return candidates[0]


def parse_consumption_value(value: str) -> Decimal | None:
    """Parse a consumption measurement."""
    value = value.strip()

    if value.lower() in _MISSING_VALUES:
        return None

    try:
        result = Decimal(value)
    except InvalidOperation:
        raise DataParsingError("Invalid consumption value.") from None

    if not result.is_finite():
        raise DataParsingError("Non-finite consumption value.")

    return result


def parse_consumption_csv(
    content: str,
    meter_id: str,
    timezone: ZoneInfo,
    unit: str | None = None,
) -> list[ConsumptionRecord]:
    """Parse consumption CSV data into UTC-based records."""
    reader = csv.reader(StringIO(content.lstrip("\ufeff")))
    headers = next(reader, None)

    if headers is None:
        raise DataParsingError("CSV header was not found.")

    if len(headers) != 2:
        raise DataParsingError("Unexpected consumption CSV structure.")

    if headers[0].strip().lower() not in _TIMESTAMP_HEADERS:
        raise DataParsingError("Consumption timestamp column was not found.")

    measurement_unit = unit or headers[1].strip()

    if not measurement_unit:
        raise DataParsingError("Consumption measurement unit was not found.")

    rows: list[tuple[datetime, Decimal | None]] = []

    for row in reader:
        if not row or not any(field.strip() for field in row):
            continue

        if len(row) != 2:
            raise DataParsingError("Unexpected consumption CSV row structure.")

        rows.append(
            (
                _parse_datetime(row[0]),
                parse_consumption_value(row[1]),
            )
        )

    counts = Counter(timestamp for timestamp, _ in rows if timestamp.tzinfo is None)

    occurrences: Counter[datetime] = Counter()
    records: list[ConsumptionRecord] = []
    seen: set[datetime] = set()

    for parsed, value in rows:
        candidates = _utc_candidates(parsed, timezone)

        if len(candidates) == 1:
            timestamp = candidates[0]
        else:
            count = counts[parsed]

            if count == 1:
                _LOGGER.warning(
                    "Ambiguous local timestamp; using the earlier UTC occurrence."
                )
                timestamp = candidates[0]

            elif count == 2:
                timestamp = candidates[occurrences[parsed]]
                occurrences[parsed] += 1

            else:
                raise DataParsingError(
                    "Too many occurrences of an ambiguous timestamp."
                )

        if timestamp in seen:
            raise DataParsingError("Duplicate consumption timestamp.")

        seen.add(timestamp)

        records.append(
            ConsumptionRecord(
                timestamp=timestamp,
                value=value,
                unit=measurement_unit,
                meter_id=meter_id,
            )
        )

    return sorted(records, key=lambda record: record.timestamp)


def parse_consumption_xml(
    content: str,
    meter_id: str,
    unit: str | None = None,
) -> list[ConsumptionRecord]:
    """Parse Green Button interval starts as Unix timestamps in UTC."""
    ns = _GREEN_BUTTON_NAMESPACES
    try:
        feed = ET.fromstring(content)
    except (ET.ParseError, ValueError):
        raise DataParsingError("Invalid Green Button XML.") from None

    blocks = feed.findall("atom:entry/atom:content/espi:IntervalBlock", ns)
    if feed.tag != f"{{{ns['atom']}}}feed" or not blocks:
        raise DataParsingError("Green Button interval blocks were not found.")

    reading_types = feed.findall("atom:entry/atom:content/espi:ReadingType", ns)
    if len(reading_types) > 1:
        raise DataParsingError("Multiple Green Button reading types were returned.")

    multiplier = "0"
    if reading_types:
        reading_type = reading_types[0]
        multiplier = reading_type.findtext("espi:powerOfTenMultiplier", "0", ns)
        if unit is None and reading_type.findtext("espi:uom", namespaces=ns) == "128":
            unit = "gal"

    records: list[ConsumptionRecord] = []
    seen: set[datetime] = set()
    for block in blocks:
        for reading in block.findall("espi:IntervalReading", ns):
            if not unit:
                raise DataParsingError("Green Button measurement unit was not found.")

            start = reading.findtext("espi:timePeriod/espi:start", "", ns)
            duration = reading.findtext("espi:timePeriod/espi:duration", "", ns)
            value = reading.findtext("espi:value", "", ns)
            try:
                timestamp = datetime.fromtimestamp(int(start), UTC)
                if int(duration) <= 0:
                    raise ValueError
                measurement = Decimal(f"{int(value)}e{int(multiplier)}")
            except (InvalidOperation, OSError, OverflowError, ValueError):
                raise DataParsingError(
                    "Invalid Green Button interval reading."
                ) from None

            if timestamp in seen:
                raise DataParsingError("Duplicate Green Button interval start.")

            seen.add(timestamp)
            records.append(ConsumptionRecord(timestamp, measurement, unit, meter_id))

    return sorted(records, key=lambda record: record.timestamp)
