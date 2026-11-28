# Prefer a uv already on PATH; fall back to the local copy used during development.
UV ?= $(shell command -v uv 2>/dev/null || echo ./.tools/uv)

.PHONY: install test backfill verify serve clean

install:
	$(UV) sync --extra dev

test:
	$(UV) run pytest

backfill:
	$(UV) run pares backfill --from 2023-01-01

verify:
	$(UV) run pares verify-data

serve:
	$(UV) run pares serve

clean:
	rm -rf .pytest_cache src/pares/__pycache__ tests/__pycache__
