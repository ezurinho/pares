"""Check the line and branch coverage floors separately.

pytest-cov's --cov-fail-under applies one combined number, so a drop in line
coverage can hide behind branch coverage (or the other way around). This reads
the JSON report and enforces one floor per metric.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

FLOORS = {"lines": 71.0, "branches": 52.0}


def main() -> int:
    path = Path(sys.argv[1] if len(sys.argv) > 1 else "coverage.json")
    totals = json.loads(path.read_text(encoding="utf-8"))["totals"]
    metrics = {
        "lines": 100 * totals["covered_lines"] / totals["num_statements"],
        "branches": 100 * totals["covered_branches"] / totals["num_branches"],
    }
    failed = False
    for name, pct in metrics.items():
        floor = FLOORS[name]
        state = "ok" if pct + 1e-9 >= floor else "under"
        print(f"coverage {name}: {pct:.2f}% (floor {floor:.0f}%) {state}")
        failed = failed or pct + 1e-9 < floor
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
