# Technical Specification

| Property | Value |
| --- | --- |
| Project | MyMeter API |
| PyPI package | `mymeter-utility` |
| Python import | `mymeter_api` |
| Version | 0.1.0 |
| Minimum Python version | 3.12 |
| License | MIT |
| Development status | Alpha |

## 1. Overview

MyMeter API is an asynchronous Python library for accessing historical utility consumption data from MyMeter-powered utility portals.

The library provides a reusable interface for authentication, utility service discovery, meter discovery, consumption configuration, and historical data retrieval.

The library is independent of Home Assistant and other application-specific platforms.

## 2. Design Principles

- Asynchronous network operations.
- Provider-independent public API.
- Dynamic discovery of provider-specific identifiers.
- Read-only utility data access.
- Secure authentication credential handling.
- Automatic session recovery.
- Explicit error reporting.
- Accurate consumption data representation.
- Timezone-aware timestamps.
- Minimal runtime dependencies.
- Compatibility with Python 3.12 and later.
- Automated testing without live provider credentials.

## 3. Scope

### 3.1 Supported Functionality

- RememberMe cookie authentication.
- Session cookie management.
- CSRF token extraction and refresh.
- Automatic session recovery.
- Utility service discovery.
- Meter discovery.
- Consumption interval discovery.
- Usage type discovery.
- Historical consumption retrieval.
- CSV parsing and validation.
- UTC timestamp normalization.
- Daylight saving time handling.
- Multiple utility service and meter discovery.
- External HTTP connector reuse.

### 3.2 Out of Scope

The following functionality is outside the scope of version 0.1.0:

- Automated username and password login.
- CAPTCHA handling.
- Green Button data downloads.
- Dashboard chart data retrieval.
- Account management.
- Bill retrieval and payment processing.
- Utility account modifications.
- Persistent local data storage.
- Automatic consumption polling.
- Home Assistant-specific functionality.
- Automatic detection of the provider's timezone.

The Billing consumption interval is supported when available from the provider. This does not include access to invoices or payment information.

## 4. Architecture

The library is organized into independent modules.

```text
src/
└── mymeter_api/
    ├── __init__.py
    ├── auth.py
    ├── client.py
    ├── exceptions.py
    ├── models.py
    ├── parsers.py
    └── py.typed
```

### 4.1 Public Interface

`__init__.py` exports the public client, data models, and exception classes.

### 4.2 Client Layer

`client.py` implements the public `MyMeterClient` interface.

Responsibilities include:

- Public asynchronous operations.
- Utility service and meter discovery.
- Download configuration parsing.
- Dynamic form serialization.
- Consumption download requests.
- Operation-level authentication recovery.
- Operation serialization.
- Client lifecycle management.

### 4.3 Authentication Layer

`auth.py` implements authentication and HTTP session management.

Responsibilities include:

- Provider URL validation.
- RememberMe credential initialization.
- HTTP session creation.
- Cookie isolation.
- Authentication state management.
- CSRF token extraction.
- Authentication failure detection.
- HTTP request execution.
- HTTP response decoding.
- Resource cleanup.

### 4.4 Parsing Layer

`parsers.py` implements consumption data parsing and validation.

Responsibilities include:

- CSV structure validation.
- Timestamp parsing.
- Timezone conversion.
- Daylight saving time handling.
- Decimal conversion.
- Missing value handling.
- Duplicate timestamp detection.
- Chronological sorting.

### 4.5 Data Models

`models.py` defines immutable, slotted dataclasses used by the public API.

### 4.6 Exceptions

`exceptions.py` defines the library-specific exception hierarchy.

## 5. Dependencies

### 5.1 Runtime Dependencies

| Dependency | Minimum Version | Purpose |
| --- | --- | --- |
| `aiohttp` | 3.10 | Asynchronous HTTP communication. |
| `beautifulsoup4` | 4.12 | HTML and form parsing. |
| `tzdata` | 2024.1 | IANA timezone database availability. |

The library also uses the Python standard library and `yarl`, which is provided as a dependency of `aiohttp`.

### 5.2 Development Dependencies

Development dependencies include:

- `pytest`
- `pytest-asyncio`
- `pytest-cov`
- `ruff`
- `mypy`
- `python-dotenv`
- `build`
- `twine`

HTTP test responses are implemented using Python's standard `unittest.mock` module and pytest fixtures.

No third-party HTTP mocking library is required.

## 6. Authentication

### 6.1 Authentication Credential

The library requires the value of the `MM_RememberMe` cookie issued by the utility provider.

The library does not require or store the user's account password.

The RememberMe credential is treated as sensitive authentication information.

### 6.2 Session Establishment

The authentication manager performs the following operations:

1. Create or reuse the client's internal HTTP session.
2. Clear existing internal session cookies.
3. Add the configured RememberMe cookie.
4. Request the provider's dashboard.
5. Check the HTTP response for recognized authentication failures.
6. Check the response content for a login page or AJAX login redirect.
7. Verify that the provider issued an `MM_SID` session cookie.
8. Verify that a CSRF form token is available.
9. Mark the session as authenticated.

### 6.3 Cookies

The following cookies are relevant to authentication:

| Cookie | Purpose |
| --- | --- |
| `MM_RememberMe` | Persistent authentication credential. |
| `MM_SID` | Provider-issued session identifier. |
| `__RequestVerificationToken` | Provider-issued CSRF cookie, when present. |

The RememberMe cookie is initialized with a secure attribute and root path.

Provider-issued cookies are managed by the internal `aiohttp.CookieJar`.

The library does not assume a fixed expiration period for the RememberMe credential or session cookies.

### 6.4 Authentication Failure Detection

The following responses are treated as authentication failures:

- HTTP 401.
- HTTP 403.
- HTTP 301, 302, 303, 307, or 308.
- HTML containing the recognized MyMeter login fields.
- AJAX responses containing a recognized redirect to the login page.

A recognized AJAX login redirect has the following structure:

```json
{
  "AjaxResults": [
    {
      "Identifier": null,
      "Action": "Redirect",
      "Value": "/"
    }
  ],
  "Data": null
}
```

The current implementation treats all supported HTTP redirect statuses as authentication failures rather than following redirects automatically.

### 6.5 Session Recovery

When a public data operation encounters an authentication failure:

1. Invalidate the current authentication state.
2. Clear existing internal session cookies.
3. Restore the configured RememberMe cookie.
4. Establish a new authenticated session.
5. Retry the complete original operation once.

The retry must repeat discovery and configuration requests when required.

Previously serialized POST data must not be reused as a substitute for retrieving a fresh download configuration.

If the retried operation encounters another authentication failure, the authentication state is invalidated and the exception is propagated.

### 6.6 Concurrency

Authentication state changes are protected by an asynchronous lock.

Public client operations are serialized using an operation-level asynchronous lock.

This prevents concurrent operations on the same client instance from interfering with authentication recovery or provider download configuration.

## 7. HTTP Communication

### 7.1 Provider Origin

The configured provider URL must:

- Use HTTPS.
- Contain a valid hostname.
- Exclude embedded credentials.
- Exclude non-root paths.
- Exclude query parameters.
- Exclude fragments.

Requests are restricted to the configured provider origin.

Cross-origin requests are rejected.

Automatic HTTP redirects are disabled.

### 7.2 Endpoints

The following provider endpoints are used by version 0.1.0:

| Method | Endpoint | Purpose |
| --- | --- | --- |
| GET | `/Dashboard` | Establish and validate authentication. |
| GET | `/Usage/InitializeDownloadSettings` | Retrieve the initial download configuration. |
| POST | `/Usage/UpdateDownloadSettings` | Update the download configuration. |
| POST | `/Usage/Download` | Retrieve consumption data. |

### 7.3 Request Configuration

The default request timeout is 60 seconds.

The timeout is configurable when constructing the client.

AJAX configuration requests include an `X-Requested-With: XMLHttpRequest` header.

The library uses a dedicated User-Agent and a provider-relative dashboard Referer.

### 7.4 External Session Support

When an external `aiohttp.ClientSession` is supplied, the client creates a separate internal session that reuses the external connector.

The internal session has its own cookie jar and timeout configuration.

The external session's cookies and other session settings are not automatically inherited.

The internal session does not own the external connector.

The external session and connector must remain open during client operations.

### 7.5 Resource Management

The client supports asynchronous context management.

Closing the client releases its internal HTTP session.

Closing the client does not close a caller-owned external session or connector.

Closing an already closed client is safe.

## 8. Provider Discovery

### 8.1 Download Configuration

Provider discovery is performed using the download configuration form returned by the utility portal.

The library supports both direct HTML responses and AJAX responses containing HTML.

The expected form identifier is `downloadOptions`.

### 8.2 Utility Services

Utility services are discovered from the `SelectedServiceType` field.

Service identifiers and display names are extracted from available options.

Disabled options and options without a usable identifier are excluded.

### 8.3 Meters

Meter identifiers are discovered from indexed form fields matching:

```text
Meters[index].Value
```

Meter selection is controlled using:

```text
Meters[index].Selected
```

The display name is obtained from the associated checkbox label when available.

If no usable display label exists, a fallback name is generated using the internal meter identifier.

### 8.4 Consumption Intervals

Consumption intervals are discovered from the `SelectedInterval` field.

The available intervals are determined by the provider's meter configuration.

Interval identifiers are not hardcoded.

### 8.5 Usage Types

Usage types are discovered from the `SelectedUsageType` field.

The measurement unit is extracted from a trailing parenthesized value in the display name when available.

For example:

```text
Consumption (gal)
```

The resulting usage type contains the provider identifier, display name, and measurement unit.

Usage types are validated again after the requested interval is selected.

### 8.6 Provider-Specific Identifiers

Service identifiers, meter identifiers, interval identifiers, usage type identifiers, and CSV format identifiers are discovered dynamically.

The library must not assume that these identifiers are identical across all MyMeter providers.

## 9. Download Configuration

### 9.1 Form Serialization

The library serializes the provider's download configuration form.

Supported form elements include:

- Hidden inputs.
- Text inputs.
- Selected options.
- Checked checkboxes.
- Checked radio buttons.
- Text areas.

Disabled elements and non-data submission controls are excluded.

The current form serializer is intended for the MyMeter download configuration rather than arbitrary HTML forms.

### 9.2 Configuration Updates

The client updates the provider configuration as required to select:

1. Utility service.
2. Meter.
3. Consumption interval.
4. Usage type.
5. CSV download format.

Each configuration response provides the form state used by subsequent operations.

### 9.3 Meter Selection

Only the requested meter is selected for an individual consumption download.

Other discovered meter selection fields are set to false.

### 9.4 Usage Type Selection

When exactly one usage type is available, it may be selected automatically.

When multiple usage types are available, the caller must explicitly select the desired usage type.

The selected usage type must be available in the provider's current configuration.

### 9.5 CSV Format Selection

The CSV format identifier is discovered from the `SelectedFormat` options.

The final download request uses the MyMeter CSV file format value:

```text
download-usage-csv
```

Optional column selection fields present in the serialized form are disabled to obtain the expected consumption data structure.

## 10. Consumption Retrieval

### 10.1 Date Range

The public API accepts `datetime.date` values for the requested start and end dates.

The start date must not be later than the end date.

Dates are submitted using ISO 8601 date formatting.

The provider determines the available historical range, interval boundaries, and date inclusion behavior.

The library does not guarantee that the provider will return the entire requested date range.

### 10.2 CSV Structure

Version 0.1.0 expects consumption CSV responses containing exactly two columns:

1. Timestamp.
2. Consumption value.

Example:

```csv
Start,gal
"01/01/2026 12:00:00 AM","1.00"
"01/01/2026 01:00:00 AM","2.50"
"01/01/2026 02:00:00 AM","0.00"
```

The parser supports quoted CSV fields and UTF-8 byte order marks.

Empty rows are ignored.

A valid header without consumption rows produces an empty result.

Unexpected column counts or malformed data raise `DataParsingError`.

### 10.3 Timestamp Headers

Recognized timestamp column names include:

- `Start`
- `End`
- `Date`
- `Read Date`
- `ReadDate`
- `Timestamp`

Header matching is case-insensitive.

### 10.4 Consumption Values

Consumption values are represented using `decimal.Decimal`.

Negative values are preserved.

Non-finite values, including NaN and infinity, are rejected.

### 10.5 Missing Values

The following values are interpreted as missing consumption measurements:

- Empty values.
- `-`
- `--`
- `N/A`
- `NULL`

Matching is case-insensitive.

Missing measurements are represented as `None`.

The library does not interpolate missing measurements, create missing timestamp records, or replace missing measurements with zero.

### 10.6 Measurement Units

The measurement unit is obtained from the selected usage type when available.

Otherwise, the second CSV column header is used.

An unavailable measurement unit raises `DataParsingError`.

The library preserves the provider's measurement unit without performing unit conversion.

### 10.7 Timestamp Normalization

Naive provider timestamps are interpreted using the configured IANA timezone.

Timezone-aware timestamps retain their represented instant and are converted to UTC.

All returned consumption records contain timezone-aware UTC timestamps.

### 10.8 Daylight Saving Time

Ambiguous and nonexistent local timestamps are identified through timezone conversion and round-trip validation.

The following policies apply:

| Condition | Behavior |
| --- | --- |
| Unambiguous timestamp | Convert to UTC. |
| Single ambiguous timestamp | Select the earlier UTC occurrence and log a warning. |
| Two identical ambiguous timestamps | Assign earlier and later UTC occurrences in input order. |
| More than two identical ambiguous timestamps | Raise `DataParsingError`. |
| Nonexistent local timestamp | Raise `DataParsingError`. |
| Duplicate resolved UTC timestamp | Raise `DataParsingError`. |

The earlier-occurrence policy for a single ambiguous timestamp is a deterministic fallback. It does not establish which occurrence the provider originally intended.

### 10.9 Ordering

Consumption records are sorted by their resolved UTC timestamps before being returned.

## 11. Public API

The public API consists of the following asynchronous methods:

```python
async def authenticate(self) -> None

async def get_services(self) -> list[UtilityService]

async def get_meters(
    self,
    service: UtilityService | None = None,
) -> list[Meter]

async def get_intervals(
    self,
    meter: Meter,
) -> list[Interval]

async def get_usage_types(
    self,
    meter: Meter,
) -> list[UsageType]

async def get_consumption(
    self,
    meter: Meter,
    interval: Interval,
    start: date,
    end: date,
    usage_type: UsageType | None = None,
) -> list[ConsumptionRecord]

async def close(self) -> None
```

Complete method descriptions and usage examples are provided in the [API Reference](API.md).

## 12. Data Models

### 12.1 UtilityService

```python
@dataclass(frozen=True, slots=True)
class UtilityService:
    id: str
    name: str
```

### 12.2 Meter

```python
@dataclass(frozen=True, slots=True)
class Meter:
    id: str
    name: str
    service: UtilityService
```

### 12.3 Interval

```python
@dataclass(frozen=True, slots=True)
class Interval:
    id: str
    name: str
```

### 12.4 UsageType

```python
@dataclass(frozen=True, slots=True)
class UsageType:
    id: str
    name: str
    unit: str | None
```

### 12.5 ConsumptionRecord

```python
@dataclass(frozen=True, slots=True)
class ConsumptionRecord:
    timestamp: datetime
    value: Decimal | None
    unit: str
    meter_id: str
```

## 13. Error Handling

The library defines the following exception hierarchy:

```text
MyMeterError
├── AuthenticationError
├── ConnectionError
├── RequestError
├── DiscoveryError
├── DataParsingError
└── UnsupportedOperationError
```

Library-specific errors provide descriptive messages without intentionally including authentication credentials or private consumption data.

Network failures are converted to the library's `ConnectionError`.

Unexpected HTTP responses are converted to `RequestError`, except for recognized authentication failures.

Invalid provider configuration responses raise `DiscoveryError`.

Invalid consumption data raises `DataParsingError`.

Unavailable provider capabilities raise `UnsupportedOperationError`.

Standard Python exceptions are used for invalid arguments and incorrect client lifecycle usage.

## 14. Security

The library follows these security principles:

- HTTPS-only provider communication.
- Origin-restricted requests.
- Automatic redirects disabled.
- No account password requirement.
- No persistent credential storage.
- Isolated authentication cookies.
- Provider-issued CSRF token handling.
- No account modification or payment operations.
- No live credentials in automated tests.

TLS certificate verification uses the HTTP connector's configuration. The library does not explicitly disable certificate verification.

Authentication cookies must be securely managed by the calling application.

## 15. Logging

The library uses Python's standard logging facilities.

The library does not configure the root logger.

Ambiguous local timestamps may generate warning messages.

Authentication credentials and private utility data must not be intentionally included in library log messages.

## 16. Testing

### 16.1 Automated Tests

The automated test suite covers:

- Public data models.
- Model immutability.
- Exception inheritance.
- Provider URL validation.
- Authentication establishment.
- Authentication failure detection.
- Session invalidation and recovery.
- Cookie isolation.
- External HTTP session lifecycle.
- HTTP request error handling.
- Utility service discovery.
- Multiple service and meter discovery.
- Consumption interval discovery.
- Usage type discovery.
- Download configuration.
- CSV consumption retrieval.
- CSRF token refresh during session recovery.
- Timestamp parsing.
- Daylight saving time handling.
- Missing consumption values.
- Duplicate timestamp detection.

HTTP requests are mocked using Python's standard mocking facilities and pytest fixtures.

Automated tests do not communicate with live utility providers.

### 16.2 Local Validation Results

The following results were obtained on Windows using Python 3.14.8:

| Test Module | Passing Tests |
| --- | ---: |
| `test_auth.py` | 64 |
| `test_client.py` | 46 |
| `test_exceptions.py` | 16 |
| `test_models.py` | 10 |
| `test_parsers.py` | 49 |
| Total | 185 |

Combined statement and branch coverage:

| Module | Coverage |
| --- | ---: |
| `__init__.py` | 100% |
| `auth.py` | 96% |
| `client.py` | 96% |
| `exceptions.py` | 100% |
| `models.py` | 100% |
| `parsers.py` | 100% |
| Total | 97% |

### 16.3 Live Provider Verification

Live testing has been completed with the City of Lawrence water utility portal.

Verified functionality includes:

- RememberMe authentication.
- Utility service discovery.
- Meter discovery.
- Consumption interval discovery.
- Usage type discovery.
- Hourly consumption retrieval.
- Daily consumption retrieval.
- Weekly consumption retrieval.
- Billing interval consumption retrieval.
- Session recovery after simulated session loss.
- Cookie isolation.
- External HTTP session lifecycle.

Live testing is performed separately from the automated test suite.

### 16.4 Continuous Integration

The configured continuous integration matrix is:

| Operating System | Python Versions |
| --- | --- |
| Linux | 3.12, 3.13, 3.14 |
| Windows | 3.12, 3.13, 3.14 |
| macOS | 3.12, 3.13, 3.14 |

Continuous integration includes formatting checks, linting, static type checking, automated tests, dependency security auditing, and package build validation.

Successful local testing does not establish successful execution across the complete CI matrix.

## 17. Known Limitations

- Live compatibility has been verified with one water utility provider.
- Other utility providers and utility types require additional live verification.
- Multiple services and meters have been tested using synthetic provider responses.
- The implementation depends on the provider's existing HTML forms and endpoints.
- Provider-side changes may require library updates.
- Historical data availability is controlled by the utility provider.
- The caller must supply the correct provider timezone.
- Ambiguous local timestamps cannot always be resolved to the provider's original intended instant.
- Only the expected two-column consumption CSV structure is supported.
- Automatic session recovery requires a valid RememberMe credential.
- General network failures are not automatically retried.
- The library does not provide persistent caching or historical data storage.

## 18. Distribution

The library is distributed under the MIT License.

The intended distribution channels are:

- GitHub source repository.
- GitHub Releases.
- Python Package Index (PyPI).

Versioning follows Semantic Versioning.

The initial public release is version 0.1.0.

## 19. Home Assistant Integration

Home Assistant support is implemented separately from this library.

The planned integration uses MyMeter API for authentication, provider discovery, and historical consumption retrieval.

Home Assistant-specific configuration flows, statistics management, polling, and Energy dashboard integration are outside the scope of this library.
