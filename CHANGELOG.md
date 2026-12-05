# Changelog

## 0.2.0 - 2026-12-05

- A timezone-naive levels index is localized to UTC before the window slice,
  so a CSV/parquet index no longer crashes `slice_window`.
- The CLI median is the true median for an even count, not the upper middle.
- The adjacent Jaccard line comes from one tested helper.
