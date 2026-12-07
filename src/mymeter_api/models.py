"""Data models for the MyMeter API client."""

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal


@dataclass(frozen=True, slots=True)
class UtilityService:
    """A utility service available from a MyMeter provider."""

    id: str
    name: str


@dataclass(frozen=True, slots=True)
class Meter:
    """A utility meter associated with a utility service."""

    id: str
    name: str
    service: UtilityService


@dataclass(frozen=True, slots=True)
class Interval:
    """A supported consumption data interval."""

    id: str
    name: str


@dataclass(frozen=True, slots=True)
class UsageType:
    """A supported utility usage measurement."""

    id: str
    name: str
    unit: str | None


@dataclass(frozen=True, slots=True)
class ConsumptionRecord:
    """An individual utility consumption record."""

    timestamp: datetime
    value: Decimal | None
    unit: str
    meter_id: str
