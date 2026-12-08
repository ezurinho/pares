"""The README may only name command-line flags the CLI actually declares.

The README is the first thing a user copies from. A flag that exists only in
prose sends them into a Typer usage error, so this test compares every
``--flag`` in the README against the option strings declared under
``src/pares``.
"""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FLAG = re.compile(r"(?<![\w-])--[a-z][a-z0-9-]*")
# A declared option is a quoted string made only of flag characters, the way
# Typer passes it. A help sentence that mentions a flag has spaces and words,
# so it is not counted.
QUOTED = re.compile(r'["\']([^"\']*--[^"\']*)["\']')
DECLARED = re.compile(r"--[a-z][a-z0-9-]*")
# Typer adds --help to every command; it never appears as a literal option.
BUILT_INS = {"--help"}


def _flags(text: str) -> set[str]:
    return {match.group(0) for match in FLAG.finditer(text)}


def _readme_cli_lines(text: str) -> str:
    """Only the lines that invoke pares itself.

    ``uv sync --extra dev`` names a uv flag; counting it as a pares flag would
    make the check fail on a correct README.
    """
    return "\n".join(
        line for line in text.splitlines() if re.search(r"\bpares(\.exe)?\s+\w", line)
    )


def test_readme_flags_are_declared_by_the_cli() -> None:
    readme = _flags(_readme_cli_lines((ROOT / "README.md").read_text(encoding="utf-8")))
    declared: set[str] = set()
    for path in (ROOT / "src" / "pares").rglob("*.py"):
        for content in QUOTED.findall(path.read_text(encoding="utf-8")):
            if re.fullmatch(r"[-a-z0-9_/]+", content):
                declared |= set(DECLARED.findall(content))
    missing = sorted(readme - declared - BUILT_INS)
    assert not missing, f"README names flags the CLI does not accept: {missing}"
