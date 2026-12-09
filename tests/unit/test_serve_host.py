"""A bind address is an address, not a URL and not a host:port pair."""

from pathlib import Path

import pytest
import typer

from pares.commands.serve import serve


def test_a_url_is_rejected_before_the_remote_advice():
    # A pasted dashboard URL used to be read as a remote bind: the message
    # offered --allow-remote, and that exposed the dashboard and then failed
    # with "Name or service not known".
    with pytest.raises(typer.BadParameter) as error:
        serve(
            host="http://127.0.0.1",
            port=None,
            config_dir=Path("config"),
            allow_remote=False,
            public_host=None,
        )
    message = str(error.value)
    assert "bare address" in message
    assert "--allow-remote" not in message


def test_a_host_with_a_port_points_to_the_port_flag():
    with pytest.raises(typer.BadParameter) as error:
        serve(
            host="127.0.0.1:8787",
            port=None,
            config_dir=Path("config"),
            allow_remote=False,
            public_host=None,
        )
    assert "--port" in str(error.value)
