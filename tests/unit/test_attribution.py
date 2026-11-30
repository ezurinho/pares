import subprocess
from pathlib import Path

import pytest

AUTHOR = "co-authored-by: ezurinho <300234059+ezurinho@users.noreply.github.com>"
IDENTITIES = {
    "ezurinho <300234059+ezurinho@users.noreply.github.com>",
}
GITHUB_MERGE = "github <noreply@github.com>"


def test_history_has_no_external_attribution() -> None:
    if not Path(".git").exists():
        pytest.skip("git metadata is not available")
    log = subprocess.run(
        ["git", "log", "--all", "--format=%B%x00"],
        check=True,
        capture_output=True,
        text=True,
    ).stdout
    records = subprocess.run(
        ["git", "log", "--all", "--format=%H%x01%an <%ae>%x01%cn <%ce>%x01%P%x00"],
        check=True,
        capture_output=True,
        text=True,
    ).stdout
    for record in records.split("\x00"):
        if not record.strip():
            continue
        _, author, committer, parents = record.split("\x01")
        is_merge = len(parents.split()) >= 2
        for is_author, identity in ((True, author), (False, committer)):
            text = identity.strip().lower()
            # GitHub is a legitimate committer for web commits, and the author
            # of a synthetic pull-request merge only.
            if text == GITHUB_MERGE and (not is_author or is_merge):
                continue
            if text not in IDENTITIES:
                pytest.fail(f"unexpected commit identity: {identity.strip()}")

    for message in log.split("\x00"):
        for line in message.splitlines():
            text = line.strip().lower()
            if text.startswith("co-authored-by:") and text != AUTHOR:
                pytest.fail(f"unexpected co-author trailer: {line.strip()}")
            if text.startswith("generated with "):
                pytest.fail(f"unexpected generated-with footer: {line.strip()}")
