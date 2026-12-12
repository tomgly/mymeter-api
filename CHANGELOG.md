# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

## [0.1.2] - 2026-12-11

### Fixed

- Prevent `XMLParsedAsHTMLWarning` when checking Green Button XML downloads
  for a login page.

## [0.1.1] - 2026-12-10

### Fixed

- Prefer Green Button XML when offered by the provider so interval starts retain
  their original UTC timestamps across daylight saving transitions.

### Documentation

- Link to [MyMeter for Home Assistant](https://github.com/tomgly/ha-mymeter),
  the separate integration for importing hourly consumption into the Energy Dashboard.

## [0.1.0] - 2026-12-06

### Added

- Initial implementation of the asynchronous MyMeter API client.
- Support for Python 3.12 and later.
- RememberMe cookie authentication without requiring account passwords.
- Automatic session establishment and session cookie management.
- Automatic authentication recovery with a single operation retry.
- CSRF token extraction and refresh during session recovery.
- Recognition of HTTP authentication failures, HTML login pages, and AJAX login redirects.
- Dynamic utility service discovery.
- Dynamic meter discovery.
- Dynamic consumption interval discovery.
- Dynamic usage type discovery.
- Support for multiple utility services and meters.
- Historical consumption retrieval through CSV downloads.
- Dynamic provider download configuration.
- Automatic usage type selection when exactly one usage type is available.
- Explicit usage type selection for configurations with multiple usage types.
- Decimal-based consumption values.
- Timezone-aware UTC timestamps.
- Daylight saving time handling for ambiguous and nonexistent local timestamps.
- Missing consumption value handling.
- Duplicate timestamp detection.
- Chronological sorting of consumption records.
- Immutable and typed public data models.
- Structured library-specific exception hierarchy.
- Asynchronous context manager support.
- Optional external HTTP connector reuse.
- Isolated HTTP cookie management.
- Standard Python logging support.
- Public API reference and technical specification.
- Example scripts for provider discovery, consumption retrieval, and live verification.
- Automated test suite using pytest and Python's standard mocking facilities.
- GitHub Actions workflows for continuous integration, security analysis, and package publishing.
- Contribution guidelines, security policy, and MIT licensing.

### Security

- Restrict provider communication to HTTPS origins.
- Reject cross-origin requests.
- Disable automatic HTTP redirects.
- Isolate authentication cookies from externally supplied HTTP sessions.
- Avoid persistent storage of authentication credentials.
- Refresh download configuration and CSRF tokens when recovering an expired session.
- Keep live provider credentials out of automated tests.

### Compatibility

- Verified live compatibility with the City of Lawrence water utility portal.
- Verified Hourly, Daily, Weekly, and Billing consumption intervals.
- Verified authentication recovery, cookie isolation, and external HTTP session lifecycle.
- Other MyMeter providers and utility types remain unverified through live testing.

### Testing

- 185 automated tests passing on Windows with Python 3.14.8.
- 97% combined statement and branch coverage.
- 100% coverage for public data models, exceptions, and consumption parsers.
- 96% coverage for authentication and client modules.
- Synthetic HTTP responses used for automated provider compatibility and error handling tests.

[Unreleased]: https://github.com/tomgly/mymeter-api/compare/v0.1.2...HEAD
[0.1.2]: https://github.com/tomgly/mymeter-api/compare/v0.1.1...v0.1.2
[0.1.1]: https://github.com/tomgly/mymeter-api/compare/v0.1.0...v0.1.1
[0.1.0]: https://github.com/tomgly/mymeter-api/releases/tag/v0.1.0
