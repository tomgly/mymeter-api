"""Tests for MyMeter data models."""

from dataclasses import FrozenInstanceError
from datetime import UTC, datetime
from decimal import Decimal

import pytest

from mymeter_api import (
    ConsumptionRecord,
    Interval,
    Meter,
    UsageType,
    UtilityService,
)


def test_utility_service() -> None:
    service = UtilityService(id="2", name="Water")

    assert service.id == "2"
    assert service.name == "Water"


def test_meter() -> None:
    service = UtilityService(id="2", name="Water")
    meter = Meter(id="100", name="Test Meter", service=service)

    assert meter.id == "100"
    assert meter.name == "Test Meter"
    assert meter.service == service


def test_interval() -> None:
    interval = Interval(id="5", name="Hourly")

    assert interval.id == "5"
    assert interval.name == "Hourly"


def test_usage_type() -> None:
    usage_type = UsageType(
        id="1",
        name="Consumption (gal)",
        unit="gal",
    )

    assert usage_type.id == "1"
    assert usage_type.name == "Consumption (gal)"
    assert usage_type.unit == "gal"


def test_usage_type_without_unit() -> None:
    usage_type = UsageType(
        id="1",
        name="Consumption",
        unit=None,
    )

    assert usage_type.unit is None


def test_consumption_record() -> None:
    timestamp = datetime(2026, 1, 1, tzinfo=UTC)

    record = ConsumptionRecord(
        timestamp=timestamp,
        value=Decimal("12.50"),
        unit="gal",
        meter_id="100",
    )

    assert record.timestamp == timestamp
    assert record.value == Decimal("12.50")
    assert record.unit == "gal"
    assert record.meter_id == "100"


def test_missing_consumption_value() -> None:
    record = ConsumptionRecord(
        timestamp=datetime(2026, 1, 1, tzinfo=UTC),
        value=None,
        unit="gal",
        meter_id="100",
    )

    assert record.value is None


def test_model_equality() -> None:
    first = UtilityService(id="2", name="Water")
    second = UtilityService(id="2", name="Water")

    assert first == second
    assert hash(first) == hash(second)


def test_model_immutability() -> None:
    service = UtilityService(id="2", name="Water")

    with pytest.raises(FrozenInstanceError):
        service.name = "Electricity"


def test_model_slots() -> None:
    service = UtilityService(id="2", name="Water")

    assert not hasattr(service, "__dict__")
