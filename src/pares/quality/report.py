"""Quality report assembly and console rendering."""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

from rich.console import Console
from rich.table import Table

from pares.quality.checks import CheckResult

console = Console()


@dataclass(slots=True)
class QualityReport:
    run_id: str
    generated_at: str
    results: list[CheckResult]

    @property
    def passed(self) -> bool:
        return all(r.passed for r in self.results)

    @property
    def failed(self) -> list[CheckResult]:
        return [r for r in self.results if not r.passed]

    def as_dict(self) -> dict[str, object]:
        return {
            "run_id": self.run_id,
            "generated_at": self.generated_at,
            "passed": self.passed,
            "checks": [r.as_dict() for r in self.results],
        }


def build_report(results: list[CheckResult]) -> QualityReport:
    now = datetime.now(timezone.utc)
    return QualityReport(
        run_id=now.strftime("%Y%m%dT%H%M%SZ"),
        generated_at=now.isoformat(),
        results=results,
    )


def write_report(report: QualityReport, directory: Path) -> Path:
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / f"{report.run_id}.json"
    path.write_text(json.dumps(report.as_dict(), indent=2), encoding="utf-8")
    return path


def print_report(report: QualityReport) -> None:
    table = Table(title=f"Data quality · run {report.run_id}", show_lines=False)
    table.add_column("Serie", overflow="fold")
    table.add_column("Filas", justify="right")
    table.add_column("Cobertura", justify="right")
    table.add_column("Gaps", justify="right")
    table.add_column("Dupl.", justify="right")
    table.add_column("Planas", justify="right")
    table.add_column("Estado", justify="center")

    for result in report.results:
        status = "[green]PASS[/green]" if result.passed else "[red]FAIL[/red]"
        # A cross-venue comparison is not a coverage measurement: show "-"
        # rather than a misleading 0.00%.
        coverage = f"{result.coverage:.2%}" if result.expected_bars else "-"
        table.add_row(
            result.name,
            f"{result.rows:,}",
            coverage,
            f"{result.max_gap_bars}",
            f"{result.duplicates}",
            f"{result.flat_ratio:.2%}",
            status,
        )
    console.print(table)

    if report.failed:
        console.print("\n[red]Fallos detectados:[/red]")
        for result in report.failed:
            for reason in result.failures:
                console.print(f"  · [bold]{result.name}[/bold]: {reason}")
    else:
        console.print("\n[green]Todas las series superan el gate de admisión.[/green]")
