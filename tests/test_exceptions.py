"""Tests for MyMeter exception classes."""

import pytest

from mymeter_api import (
    AuthenticationError,
    ConnectionError,
    DataParsingError,
    DiscoveryError,
    MyMeterError,
    RequestError,
    UnsupportedOperationError,
)


@pytest.mark.parametrize(
    "exception_type",
    [
        AuthenticationError,
        ConnectionError,
        DataParsingError,
        DiscoveryError,
        RequestError,
        UnsupportedOperationError,
    ],
)
def test_exception_inheritance(
    exception_type: type[MyMeterError],
) -> None:
    assert issubclass(exception_type, MyMeterError)


@pytest.mark.parametrize(
    "exception_type",
    [
        MyMeterError,
        AuthenticationError,
        ConnectionError,
        DataParsingError,
        DiscoveryError,
        RequestError,
        UnsupportedOperationError,
    ],
)
def test_exception_message(
    exception_type: type[MyMeterError],
) -> None:
    error = exception_type("Test error")

    assert str(error) == "Test error"


def test_base_exception() -> None:
    assert issubclass(MyMeterError, Exception)


def test_catch_specific_exception() -> None:
    with pytest.raises(AuthenticationError):
        raise AuthenticationError("Authentication failed.")


def test_catch_base_exception() -> None:
    with pytest.raises(MyMeterError):
        raise AuthenticationError("Authentication failed.")
