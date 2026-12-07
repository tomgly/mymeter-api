"""Exceptions raised by the MyMeter API client."""


class MyMeterError(Exception):
    """Base exception for all MyMeter API errors."""


class AuthenticationError(MyMeterError):
    """Raised when authentication or session recovery fails."""


class ConnectionError(MyMeterError):
    """Raised when a network connection or request timeout occurs."""


class RequestError(MyMeterError):
    """Raised when the provider returns an unexpected response."""


class DiscoveryError(MyMeterError):
    """Raised when provider configuration cannot be discovered."""


class DataParsingError(MyMeterError):
    """Raised when consumption data cannot be parsed."""


class UnsupportedOperationError(MyMeterError):
    """Raised when the requested operation is not supported."""
