"""A zero port is invalid; it must not silently select the saved port."""

from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import typer
import pytest

from pares.commands.serve import serve


def test_port_zero_is_rejected():
    config = SimpleNamespace(settings=SimpleNamespace(app_port=8787))
    with patch("pares.commands.serve._load", return_value=config), \
            patch("pares.api.app.create_app"), \
            patch("uvicorn.run") as run:
        with pytest.raises(typer.BadParameter):
            serve(host="127.0.0.1", port=0, config_dir=Path("config"),
                  allow_remote=False, public_host=None)
    run.assert_not_called()


def test_a_missing_port_still_uses_the_saved_value():
    config = SimpleNamespace(settings=SimpleNamespace(app_port=8787))
    with patch("pares.commands.serve._load", return_value=config), \
            patch("pares.api.app.create_app"), \
            patch("uvicorn.run") as run:
        serve(host="127.0.0.1", port=None, config_dir=Path("config"),
              allow_remote=False, public_host=None)
    assert run.call_args.kwargs["port"] == 8787
