"""Tests for consumption data parsers."""

import logging
from datetime import UTC, datetime
from decimal import Decimal
from zoneinfo import ZoneInfo

import pytest

from mymeter_api import DataParsingError
from mymeter_api.parsers import (
    parse_consumption_csv,
    parse_consumption_value,
    parse_consumption_xml,
    parse_timestamp,
)

from .conftest import GREEN_BUTTON_XML

TIMEZONE = ZoneInfo("America/Chicago")
METER_ID = "100"


def test_green_button_uses_utc_start_during_dst_fall_back() -> None:
    records = parse_consumption_xml(GREEN_BUTTON_XML, meter_id=METER_ID, unit="gal")

    assert [record.timestamp for record in records] == [
        datetime(2026, 11, 1, 7, tzinfo=UTC)
    ]
    assert records[0].value == Decimal(0)
    assert records[0].meter_id == METER_ID
    assert records[0].unit == "gal"


def test_green_button_scales_readings_using_reading_type() -> None:
    xml = GREEN_BUTTON_XML.replace("Multiplier>0", "Multiplier>-2").replace(
        "<espi:value>0", "<espi:value>125"
    )

    records = parse_consumption_xml(xml, meter_id=METER_ID)

    assert records[0].value == Decimal("1.25")
    assert records[0].unit == "gal"


def test_green_button_rejects_invalid_interval_reading() -> None:
    xml = GREEN_BUTTON_XML.replace("1793516400", "invalid")

    with pytest.raises(DataParsingError, match="Invalid Green Button interval reading"):
        parse_consumption_xml(xml, meter_id=METER_ID, unit="gal")


@pytest.mark.parametrize(
    "value",
    [
        "01/15/2026 12:00:00 AM",
        "01/15/2026 12:00 AM",
        "01/15/2026 00:00:00",
        "01/15/2026 00:00",
        "01/15/2026",
        "2026-01-15 00:00:00",
        "2026-01-15 00:00",
        "2026-01-15",
    ],
)
def test_timestamp_formats(value: str) -> None:
    assert parse_timestamp(value, TIMEZONE) == datetime(2026, 1, 15, 6, tzinfo=UTC)


def test_winter_timestamp() -> None:
    result = parse_timestamp(
        "01/15/2026 10:00:00 AM",
        TIMEZONE,
    )

    assert result == datetime(2026, 1, 15, 16, tzinfo=UTC)


def test_summer_timestamp() -> None:
    result = parse_timestamp(
        "07/15/2026 10:00:00 AM",
        TIMEZONE,
    )

    assert result == datetime(2026, 7, 15, 15, tzinfo=UTC)


def test_utc_timestamp() -> None:
    result = parse_timestamp(
        "2026-01-15T10:00:00+00:00",
        TIMEZONE,
    )

    assert result == datetime(2026, 1, 15, 10, tzinfo=UTC)


def test_offset_timestamp() -> None:
    result = parse_timestamp(
        "2026-01-15T10:00:00-06:00",
        TIMEZONE,
    )

    assert result == datetime(2026, 1, 15, 16, tzinfo=UTC)


def test_invalid_timestamp() -> None:
    with pytest.raises(DataParsingError):
        parse_timestamp("invalid", TIMEZONE)


def test_nonexistent_dst_timestamp() -> None:
    with pytest.raises(
        DataParsingError,
        match="Nonexistent local timestamp",
    ):
        parse_timestamp(
            "03/08/2026 02:00:00 AM",
            TIMEZONE,
        )


def test_ambiguous_dst_timestamp(
    caplog: pytest.LogCaptureFixture,
) -> None:
    with caplog.at_level(logging.WARNING):
        result = parse_timestamp(
            "11/01/2026 01:00:00 AM",
            TIMEZONE,
        )

    assert result == datetime(2026, 11, 1, 6, tzinfo=UTC)

    assert "Ambiguous local timestamp" in caplog.text


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("0", Decimal("0")),
        ("1", Decimal("1")),
        ("12.50", Decimal("12.50")),
        ("-5.25", Decimal("-5.25")),
        (" 10.00 ", Decimal("10.00")),
    ],
)
def test_consumption_value(
    value: str,
    expected: Decimal,
) -> None:
    assert parse_consumption_value(value) == expected


@pytest.mark.parametrize(
    "value",
    ["", " ", "-", "--", "n/a", "N/A", "null", "NULL"],
)
def test_missing_value(value: str) -> None:
    assert parse_consumption_value(value) is None


@pytest.mark.parametrize(
    "value",
    ["invalid", "NaN", "Infinity", "-Infinity"],
)
def test_invalid_value(value: str) -> None:
    with pytest.raises(DataParsingError):
        parse_consumption_value(value)


def test_hourly_csv() -> None:
    content = (
        'Start,gal\n"01/15/2026 12:00:00 AM","1.00"\n"01/15/2026 01:00:00 AM","2.50"\n'
    )

    records = parse_consumption_csv(
        content,
        METER_ID,
        TIMEZONE,
    )

    assert len(records) == 2
    assert records[0].value == Decimal("1.00")
    assert records[1].value == Decimal("2.50")
    assert records[0].unit == "gal"
    assert records[0].meter_id == METER_ID

    assert records[0].timestamp == datetime(2026, 1, 15, 6, tzinfo=UTC)


def test_billing_csv() -> None:
    content = 'End,gal\n"01/31/2026 12:00:00 AM","500.00"\n'

    records = parse_consumption_csv(
        content,
        METER_ID,
        TIMEZONE,
    )

    assert len(records) == 1
    assert records[0].value == Decimal("500.00")


def test_csv_with_bom() -> None:
    content = '\ufeffStart,gal\n"01/15/2026 12:00:00 AM","1.00"\n'

    records = parse_consumption_csv(
        content,
        METER_ID,
        TIMEZONE,
    )

    assert len(records) == 1


def test_csv_with_missing_value() -> None:
    content = 'Start,gal\n"01/15/2026 12:00:00 AM",""\n'

    records = parse_consumption_csv(
        content,
        METER_ID,
        TIMEZONE,
    )

    assert len(records) == 1
    assert records[0].value is None


def test_csv_with_blank_lines() -> None:
    content = 'Start,gal\n\n"01/15/2026 12:00:00 AM","1.00"\n\n'

    records = parse_consumption_csv(
        content,
        METER_ID,
        TIMEZONE,
    )

    assert len(records) == 1


def test_empty_csv() -> None:
    assert (
        parse_consumption_csv(
            "Start,gal\n",
            METER_ID,
            TIMEZONE,
        )
        == []
    )


def test_missing_csv_header() -> None:
    with pytest.raises(DataParsingError):
        parse_consumption_csv(
            "",
            METER_ID,
            TIMEZONE,
        )


def test_invalid_csv_header() -> None:
    with pytest.raises(DataParsingError):
        parse_consumption_csv(
            "Invalid,gal\n",
            METER_ID,
            TIMEZONE,
        )


def test_invalid_csv_structure() -> None:
    with pytest.raises(DataParsingError):
        parse_consumption_csv(
            "Start,gal,Extra\n",
            METER_ID,
            TIMEZONE,
        )


def test_invalid_csv_row() -> None:
    with pytest.raises(DataParsingError):
        parse_consumption_csv(
            "Start,gal\n2026-01-15,1,2\n",
            METER_ID,
            TIMEZONE,
        )


def test_missing_csv_unit() -> None:
    with pytest.raises(DataParsingError):
        parse_consumption_csv(
            "Start,\n2026-01-15,1\n",
            METER_ID,
            TIMEZONE,
        )


def test_explicit_csv_unit() -> None:
    records = parse_consumption_csv(
        "Start,Consumption\n2026-01-15,1\n",
        METER_ID,
        TIMEZONE,
        unit="gal",
    )

    assert records[0].unit == "gal"


def test_csv_records_are_sorted() -> None:
    content = "Start,gal\n2026-01-16,2\n2026-01-15,1\n"

    records = parse_consumption_csv(
        content,
        METER_ID,
        TIMEZONE,
    )

    assert records[0].value == Decimal("1")
    assert records[1].value == Decimal("2")


def test_duplicate_timestamp() -> None:
    content = "Start,gal\n2026-01-15,1\n2026-01-15,2\n"

    with pytest.raises(
        DataParsingError,
        match="Duplicate consumption timestamp",
    ):
        parse_consumption_csv(
            content,
            METER_ID,
            TIMEZONE,
        )


def test_single_ambiguous_csv_timestamp(
    caplog: pytest.LogCaptureFixture,
) -> None:
    content = 'Start,gal\n"11/01/2026 01:00:00 AM","3.00"\n'

    with caplog.at_level(logging.WARNING):
        records = parse_consumption_csv(
            content,
            METER_ID,
            TIMEZONE,
        )

    assert len(records) == 1

    assert records[0].timestamp == datetime(2026, 11, 1, 6, tzinfo=UTC)

    assert "Ambiguous local timestamp" in caplog.text


def test_double_ambiguous_csv_timestamp() -> None:
    content = (
        'Start,gal\n"11/01/2026 01:00:00 AM","3.00"\n"11/01/2026 01:00:00 AM","5.00"\n'
    )

    records = parse_consumption_csv(
        content,
        METER_ID,
        TIMEZONE,
    )

    assert len(records) == 2

    assert records[0].timestamp == datetime(2026, 11, 1, 6, tzinfo=UTC)

    assert records[1].timestamp == datetime(2026, 11, 1, 7, tzinfo=UTC)

    assert records[0].value == Decimal("3.00")
    assert records[1].value == Decimal("5.00")


def test_triple_ambiguous_csv_timestamp() -> None:
    content = (
        "Start,gal\n"
        '"11/01/2026 01:00:00 AM","1.00"\n'
        '"11/01/2026 01:00:00 AM","2.00"\n'
        '"11/01/2026 01:00:00 AM","3.00"\n'
    )

    with pytest.raises(
        DataParsingError,
        match="Too many occurrences",
    ):
        parse_consumption_csv(
            content,
            METER_ID,
            TIMEZONE,
        )
