"""Attribution guard: only ezurinho may author or co-author a commit.

The public contributors list must show only the account that owns this
repository. The guard reads the history of the checked-out branch, rejects any author,
committer or co-author outside the accepted identities, and rejects a
generated-with footer or any AI co-author trailer. It runs under pytest, which
is the repository check, so CI enforces it without a second check system.
"""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

import pytest

OWNER = "ezurinho"
AUTHOR_EMAILS = {
    "300234059+ezurinho@users.noreply.github.com",
    "ezurinho@users.noreply.github.com",
}
GITHUB_MERGE = "github <noreply@github.com>"
FIELD = "\x01"
RECORD = "\x00"
LOG_FORMAT = "%H%x01%an <%ae>%x01%cn <%ce>%x01%P%x01%B%x00"


def _git(root: Path | str, *args: str) -> str:
    completed = subprocess.run(
        ["git", "-C", str(root), *args],
        check=True,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    return completed.stdout


# Los bots que abren un pull request de dependencias. GitHub los firma con
# la cuenta `[bot]` y su correo de noreply.
AUTOMATION = frozenset(
    {
        "dependabot[bot] <49699333+dependabot[bot]@users.noreply.github.com>",
        "renovate[bot] <29139614+renovate[bot]@users.noreply.github.com>",
        "github-actions[bot] <41898282+github-actions[bot]@users.noreply.github.com>",
    }
)


def _is_automation(identity: str) -> bool:
    """Un bot de dependencias, no una persona: GitHub firma sus commits asi."""
    return identity.strip().lower() in AUTOMATION


def _is_proposal() -> bool:
    """Un pull request: GitHub le pone `GITHUB_BASE_REF` al evento.

    En una propuesta un bot de dependencias puede autor o committer; una persona
    sigue sin poder. La rama por defecto mantiene la regla estricta.
    """
    return bool(os.environ.get("GITHUB_BASE_REF", "").strip())


def _is_owner(identity: str) -> bool:
    name, _, email = identity.partition(" <")
    return (
        name.strip().lower() == OWNER
        and email.rstrip(">").strip().lower() in AUTHOR_EMAILS
    )


def violations(root: Path | str) -> list[str]:
    """Return every identity or footer that must not appear in the history."""
    root = Path(root)
    if not (root / ".git").exists():
        pytest.skip("git metadata is not available")
    found: list[str] = []
    proposal = _is_proposal()
    log = _git(root, "log", f"--format={LOG_FORMAT}")
    for record in log.split(RECORD):
        if not record.strip():
            continue
        parts = record.split(FIELD)
        if len(parts) != 5:
            found.append("a commit record does not parse")
            continue
        commit, author, committer, parents, message = parts
        short = commit.strip()[:8]
        merge = len(parents.split()) >= 2
        if author.strip().lower() == GITHUB_MERGE:
            if not merge:
                found.append(f"{short}: GitHub authored a non-merge commit")
        elif not _is_owner(author) and not (proposal and _is_automation(author)):
            found.append(f"{short}: unexpected author {author.strip()}")
        if committer.strip().lower() != GITHUB_MERGE and not _is_owner(committer):
            if not (proposal and _is_automation(committer)):
                found.append(f"{short}: unexpected committer {committer.strip()}")
        for line in message.splitlines():
            text = line.strip()
            lower = text.lower()
            if lower.startswith("co-authored-by:"):
                value = text.partition(":")[2].strip()
                if not _is_owner(value):
                    found.append(f"{short}: unexpected co-author {text}")
            footer = text.lstrip("\N{ROBOT FACE} ").strip().lower()
            if footer.startswith("generated with "):
                found.append(f"{short}: generated-with footer {text}")
    return found


def _init_repo(tmp_path: Path) -> Path:
    repo = tmp_path / "repo"
    repo.mkdir()
    subprocess.run(["git", "-C", str(repo), "init", "-q"], check=True)
    return repo


def _commit(
    repo: Path,
    message: str,
    *,
    name: str = OWNER,
    email: str = "300234059+ezurinho@users.noreply.github.com",
) -> None:
    subprocess.run(
        [
            "git", "-C", str(repo),
            "-c", f"user.name={name}",
            "-c", f"user.email={email}",
            "commit", "-q", "--allow-empty", "-m", message,
        ],
        check=True,
        capture_output=True,
        text=True,
    )


def test_history_has_only_ezurinho() -> None:
    assert violations(Path(".")) == []


def test_both_historical_emails_are_accepted(tmp_path: Path) -> None:
    repo = _init_repo(tmp_path)
    _commit(repo, "first")
    _commit(
        repo,
        "second\n\nCo-Authored-By: ezurinho <ezurinho@users.noreply.github.com>",
    )
    assert violations(repo) == []


def test_a_foreign_coauthor_fails_the_guard(tmp_path: Path) -> None:
    repo = _init_repo(tmp_path)
    _commit(repo, "first")
    _commit(repo, "second\n\nCo-Authored-By: Someone <someone@example.com>")
    assert any("co-author" in violation for violation in violations(repo))


def test_a_dependency_bot_may_open_a_pull_request(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    repo = _init_repo(tmp_path)
    monkeypatch.delenv("GITHUB_BASE_REF", raising=False)
    _commit(repo, "first")
    _commit(
        repo,
        "second",
        name="dependabot[bot]",
        email="49699333+dependabot[bot]@users.noreply.github.com",
    )
    # La rama por defecto sigue estricta: el bot no es del historial publicado.
    assert any("author" in violation for violation in violations(repo))
    monkeypatch.setenv("GITHUB_BASE_REF", "master")
    assert violations(repo) == []


def test_a_pull_request_does_not_allow_a_person(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    repo = _init_repo(tmp_path)
    _commit(repo, "first", name="someone", email="someone@example.com")
    monkeypatch.setenv("GITHUB_BASE_REF", "master")
    assert any("author" in violation for violation in violations(repo))


def test_a_foreign_author_fails_the_guard(tmp_path: Path) -> None:
    repo = _init_repo(tmp_path)
    _commit(
        repo,
        "first",
        name="someone",
        email="someone@example.com",
    )
    assert any("author" in violation for violation in violations(repo))


def test_a_generated_with_footer_fails_the_guard(tmp_path: Path) -> None:
    repo = _init_repo(tmp_path)
    _commit(repo, "first\n\n\N{ROBOT FACE} Generated with Codebuff")
    assert any("generated-with" in violation for violation in violations(repo))
