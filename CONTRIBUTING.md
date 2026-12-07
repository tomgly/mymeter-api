# Contributing

Thank you for your interest in contributing to MyMeter API!

Contributions of all kinds are welcome, including bug reports, feature requests, documentation improvements, and support for additional utility providers.

## Development Setup

Python 3.12 or later is required. Python 3.14 is recommended for development.

### Clone the Repository

Fork the repository and clone your fork.

### Create a Virtual Environment

```sh
python -m venv .venv
```

### Activate the Virtual Environment

Windows (PowerShell):

```powershell
.\.venv\Scripts\Activate.ps1
```

Linux and macOS:

```sh
source .venv/bin/activate
```

### Install Dependencies

```sh
python -m pip install --upgrade pip
python -m pip install -e ".[dev]"
```

## Code Quality

Run the following checks before submitting a pull request:

```sh
ruff check .
ruff format --check .
mypy src
pytest
```

## Utility Provider Compatibility

When reporting compatibility with a MyMeter utility provider, please include:

- Utility provider name
- MyMeter portal URL
- Service types
- Available consumption intervals
- Observed behavior
- Relevant error messages

Do not include authentication cookies, account numbers, personal information, or private consumption data.

## Pull Requests

- Keep changes focused and reasonably small.
- Include tests for new functionality.
- Update documentation when necessary.
- Add notable changes to [CHANGELOG.md](CHANGELOG.md).
- Ensure all automated checks pass.

## Security

Please follow the guidelines in [SECURITY.md](SECURITY.md) when reporting security vulnerabilities.

## License

By contributing, you agree that your contributions will be licensed under the project's [MIT License](LICENSE).
