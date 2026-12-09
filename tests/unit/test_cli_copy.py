"""User-facing CLI copy must be English.

Comments and docstrings may keep their history; the strings that reach the
terminal may not. The test reads every ``console.print`` argument in the
command modules and fails on a Spanish word, so a label cannot slip back in
next to an English line.
"""

from __future__ import annotations

import ast
import re
from pathlib import Path

COMMANDS = sorted((Path(__file__).resolve().parents[2] / "src" / "pares" / "commands").glob("*.py"))
WORDS = re.compile(r"[A-Za-zÁÉÍÓÚÜÑáéíóúüñ]+")
SPANISH = {
    "nuevas", "nuevos", "rechazadas", "rechazados", "datos", "faltan",
    "archivo", "archivos", "ventana", "ventanas", "desde", "cuando",
    "puede", "pueden", "para", "serie", "universo", "grupo",
    "sobre", "sin", "el", "los", "las", "una", "del", "al",
    "paso", "horario", "siguiente", "incluidos", "listado",
}


def spanish_words(text: str) -> list[str]:
    """Return the Spanish words in the given copy, lowercased and sorted."""
    hits = {word.lower() for word in WORDS.findall(text)}
    return sorted(hits & SPANISH)


def printed_strings(source: str) -> list[tuple[int, str]]:
    """Return every string constant passed to a ``console.print`` call."""
    found = []
    for node in ast.walk(ast.parse(source)):
        if not isinstance(node, ast.Call):
            continue
        if not (isinstance(node.func, ast.Attribute) and node.func.attr == "print"):
            continue
        for argument in node.args:
            for child in ast.walk(argument):
                if isinstance(child, ast.Constant) and isinstance(child.value, str):
                    found.append((child.lineno, child.value))
    return found


def test_spanish_one_word_is_caught() -> None:
    assert spanish_words("+1 nuevas · 2 total") == ["nuevas"]
    assert spanish_words("+1 new · 2 total") == []


def test_every_command_prints_english() -> None:
    problems = []
    for path in COMMANDS:
        for line, text in printed_strings(path.read_text(encoding="utf-8")):
            hits = spanish_words(text)
            if hits:
                problems.append(f"{path.name}:{line}: {', '.join(hits)}: {text[:80]}")
    assert problems == []
