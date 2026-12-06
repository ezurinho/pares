# Changelog

## Unreleased

- The coverage gate checks line (71%) and branch (52%) coverage separately.

## 0.2.1 - 2026-12-05

- Move past two audited advisories: pytest 9.0.3 and pyarrow 23.0.1.
- Add a mypy check for the clean domain/manifest subset and a pip-audit step.

## 0.2.0 - 2026-12-05

- A timezone-naive levels index is localized to UTC before the window slice,
  so a CSV/parquet index no longer crashes `slice_window`.
- The CLI median is the true median for an even count, not the upper middle.
- The adjacent Jaccard line comes from one tested helper.
