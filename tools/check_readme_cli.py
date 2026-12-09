"""Compare the README with the installed pares command.

The check runs the real console script, reads its help, and fails when the
README names a flag or command that does not exist, or omits one that does.
Flags shown for commands with a README example must all be named there.
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
README = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "README.md"
ANSI = re.compile(r"\x1b\[[0-9;]*[A-Za-z]")
FLAG = re.compile(r"--[a-z][a-z0-9-]*")
COMMANDS_ROW = re.compile(r"^\s*[│|]\s+([a-z][a-z0-9-]*)\s{2,}")
COMMAND_EXAMPLE = re.compile(r"(?:uv run )?pares(?:\.exe)? ([a-z][a-z0-9-]+)")
EXTERNAL_LINE = re.compile(r"^\s*(?:uv sync|pip|git|docker|cmake|npm|npx|node|python)\b")


def command_path() -> str:
    override = os.environ.get("PARES_BIN")
    if override:
        return override
    beside_python = Path(sys.executable).with_name("pares")
    if beside_python.exists():
        return str(beside_python)
    found = shutil.which("pares")
    if found:
        return found
    raise SystemExit("readme-cli: cannot find the pares command")


def help_text(command: str, *args: str) -> str:
    result = subprocess.run(
        [command, *args, "--help"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode != 0:
        raise SystemExit(
            "readme-cli: %s %s --help exited %d\n%s"
            % (command, " ".join(args), result.returncode, result.stderr)
        )
    return ANSI.sub("", result.stdout)


def version_text(command: str) -> str:
    result = subprocess.run(
        [command, "--version"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode != 0:
        raise SystemExit("readme-cli: pares --version failed")
    return ANSI.sub("", result.stdout).strip()


def root_commands(text: str) -> set[str]:
    commands: set[str] = set()
    in_commands = False
    for line in text.splitlines():
        if "Commands" in line:
            in_commands = True
            continue
        if not in_commands:
            continue
        match = COMMANDS_ROW.match(line)
        if match:
            commands.add(match.group(1))
    return commands


def flags(text: str) -> set[str]:
    found = set(FLAG.findall(text))
    found.discard("--help")
    return found


def readme_flags(lines: list[str]) -> set[str]:
    found: set[str] = set()
    for line in lines:
        if EXTERNAL_LINE.match(line):
            continue
        found |= flags(line)
    return found


def main() -> int:
    command = command_path()
    readme = README.read_text(encoding="utf-8")
    lines = readme.splitlines()
    root = help_text(command)
    accepted_commands = root_commands(root)
    example_commands = {
        name for name in COMMAND_EXAMPLE.findall(readme) if name != "--help"
    }
    documented_commands = set(example_commands)
    documented_commands |= set(re.findall(r"`([a-z][a-z0-9-]+)`", readme)) & accepted_commands

    problems: list[str] = []
    if not accepted_commands:
        problems.append("the root help lists no commands; refusing to pass")
    missing_commands = sorted(accepted_commands - documented_commands)
    extra_commands = sorted(documented_commands - accepted_commands)
    if missing_commands:
        problems.append("README misses commands: " + ", ".join(missing_commands))
    if extra_commands:
        problems.append("README names unknown commands: " + ", ".join(extra_commands))

    accepted_flags = flags(root)
    names = sorted(accepted_commands)
    with ThreadPoolExecutor(max_workers=6) as pool:
        helps = {name: pool.submit(help_text, command, name) for name in names}
        for name in names:
            accepted_flags |= flags(helps[name].result())

    named_flags = readme_flags(lines)
    missing_flags = sorted(accepted_flags - named_flags)
    extra_flags = sorted(named_flags - accepted_flags)
    if missing_flags:
        problems.append("README misses flags: " + ", ".join(missing_flags))
    if extra_flags:
        problems.append("README names unknown flags: " + ", ".join(extra_flags))
    if not accepted_flags:
        problems.append("the command help lists no flags; refusing to pass")

    real_version = version_text(command)
    match = re.search(r"Release \[?(\d+\.\d+\.\d+)", readme)
    if match is None:
        problems.append("README has no release version")
    elif real_version != "pares " + match.group(1):
        problems.append(
            "README version %s does not match %s"
            % (match.group(1), real_version)
        )

    if problems:
        for problem in problems:
            print("readme-cli: " + problem)
        return 1
    print(
        "readme-cli: %d commands, %d flags and %s match"
        % (len(accepted_commands), len(accepted_flags), real_version)
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
