"""CLI version introspection tests for willset."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest

from willset import __version__
from willset.cli import main

OPS_ROOT = Path(__file__).resolve().parents[1]


@pytest.mark.parametrize("flag", ["--version", "-V"])
def test_cli_version_flag(capsys: pytest.CaptureFixture[str], flag: str) -> None:
    """`willset --version` / `-V` exits 0 and prints the package version."""
    with pytest.raises(SystemExit) as exc_info:
        main([flag])
    assert exc_info.value.code == 0
    captured = capsys.readouterr()
    assert captured.out.strip() == f"willset {__version__}"


def test_cli_version_subprocess() -> None:
    """Running `python -m willset.cli --version` exits 0 and prints the version."""
    env = {
        **os.environ,
        "PYTHONDONTWRITEBYTECODE": "1",
        "PYTHONPATH": str(OPS_ROOT),
    }
    proc = subprocess.run(
        [sys.executable, "-B", "-m", "willset.cli", "--version"],
        capture_output=True,
        text=True,
        env=env,
        check=False,
    )
    assert proc.returncode == 0
    assert proc.stdout.strip() == f"willset {__version__}"
