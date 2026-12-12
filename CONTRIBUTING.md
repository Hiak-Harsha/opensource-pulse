# Contributing to OSS Community Sentinel

Thank you for contributing!

## Development Workflow

1. Create a virtual environment in `backend/.venv` and install dev dependencies:
   ```powershell
   cd backend
   python -m venv .venv
   .\.venv\Scripts\pip.exe install -e ".[dev]"
   ```
2. Run backend tests and linter before submitting changes:
   ```powershell
   .\.venv\Scripts\pytest.exe -v
   .\.venv\Scripts\ruff.exe check app tests
   ```
3. Run frontend tests and TypeScript build:
   ```powershell
   cd frontend
   npm test
   npm run build
   ```

## Adding a New Connector

1. Subclass `BaseConnector` in `backend/app/connectors/`.
2. Implement `get_connector_metadata`, `validate_config`, `fetch_items`, `normalize`, and `health_check`.
3. Only integrate with official, legitimate public APIs or explicitly configured feeds—never scrape restricted pages or bypass rate limits.
4. Register the connector in `backend/app/connectors/__init__.py` and add unit + mocked integration tests.
