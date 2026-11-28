# Prefer a uv already on PATH; fall back to the local copy used during development.
UV ?= $(shell command -v uv 2>/dev/null || echo ./.tools/uv)

.PHONY: install test backfill verify screen serve screenshot clean

install:
	$(UV) sync --extra dev

test:
	$(UV) run pytest

backfill:
	$(UV) run pares backfill --from 2023-01-01

verify:
	$(UV) run pares verify-data

screen:
	$(UV) run pares screen --from 2023-01-01

serve:
	$(UV) run pares serve

# Regenera la captura del README; necesita el tablero corriendo.
screenshot:
	$(UV) run --with playwright python tools/screenshot.py

clean:
	rm -rf .pytest_cache src/pares/__pycache__ tests/__pycache__
