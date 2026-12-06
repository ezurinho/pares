# Prefer a uv already on PATH; fall back to the local copy used during development.
UV ?= $(shell command -v uv 2>/dev/null || echo ./.tools/uv)

.PHONY: install lint webcheck test coverage backfill verify instruments screen serve screenshot clean

install:
	$(UV) sync --extra dev

lint:
	$(UV) run ruff check .

# The browser modules are plain scripts outside the Python test run.
webcheck:
	node --check web/*.js

test:
	$(UV) run pytest

coverage:
	$(UV) run pytest --cov=pares --cov-branch --cov-report=term --cov-report=json:coverage.json
	$(UV) run python tools/coverage_gate.py

backfill:
	$(UV) run pares backfill --from 2023-01-01

verify:
	$(UV) run pares verify-data

instruments:
	$(UV) run pares instruments

screen:
	@ls data/universe/okx_instruments_*.json >/dev/null 2>&1 || $(UV) run pares instruments
	$(UV) run pares screen --from 2023-01-01

serve:
	$(UV) run pares serve

# Regenerate the README screenshot; the dashboard must be running.
screenshot:
	$(UV) run --with playwright python tools/screenshot.py

clean:
	rm -rf .pytest_cache src/pares/__pycache__ tests/__pycache__
