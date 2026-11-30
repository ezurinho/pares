import subprocess
from pathlib import Path

import pytest

AUTHOR = "co-authored-by: ezurinho <300234059+ezurinho@users.noreply.github.com>"
IDENTITIES = {
    "ezurinho <300234059+ezurinho@users.noreply.github.com>",
    # GitHub's synthetic pull-request merge commit.
    "github <noreply@github.com>",
}


def test_history_has_no_external_attribution() -> None:
    if not Path(".git").exists():
        pytest.skip("git metadata is not available")
    log = subprocess.run(
        ["git", "log", "--all", "--format=%B%x00"],
        check=True,
        capture_output=True,
        text=True,
    ).stdout
    identities = subprocess.run(
        ["git", "log", "--all", "--format=%an <%ae>%n%cn <%ce>"],
        check=True,
        capture_output=True,
        text=True,
    ).stdout
    for identity in identities.splitlines():
        if identity.strip() and identity.strip().lower() not in IDENTITIES:
            pytest.fail(f"unexpected commit identity: {identity.strip()}")

    for message in log.split("\x00"):
        for line in message.splitlines():
            text = line.strip().lower()
            if text.startswith("co-authored-by:") and text != AUTHOR:
                pytest.fail(f"unexpected co-author trailer: {line.strip()}")
            if text.startswith("generated with "):
                pytest.fail(f"unexpected generated-with footer: {line.strip()}")
