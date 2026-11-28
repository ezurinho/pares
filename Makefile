UV := ./.tools/uv

.PHONY: install test backfill verify clean

install:
	$(UV) sync --extra dev

test:
	$(UV) run pytest

backfill:
	$(UV) run pares backfill --from 2023-01-01

verify:
	$(UV) run pares verify-data

clean:
	rm -rf .pytest_cache src/pares/__pycache__ tests/__pycache__
