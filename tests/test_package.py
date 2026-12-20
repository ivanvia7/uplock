from pathlib import Path

import httpx
import pytest

from uplock import main
from uplock.exit_codes import ExitCode

LOCAL_ONLY = """
[project]
dependencies = ["mylib>=1"]

[tool.uv.sources]
mylib = { path = "../mylib" }
"""


def test_needs_dry_run(capsys: pytest.CaptureFixture[str]) -> None:
    assert main([]) == ExitCode.USAGE_ERROR
    assert "only --dry-run" in capsys.readouterr().err


def test_bad_setting_exit_2(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("UPLOCK_PYPI_TIMEOUT_SECONDS", "0")

    assert main(["--dry-run"]) == ExitCode.USAGE_ERROR
    captured = capsys.readouterr()
    assert "uplock: bad setting" in captured.err


def test_dry_run_prints_bumps(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    (tmp_path / "pyproject.toml").write_text(LOCAL_ONLY)
    monkeypatch.chdir(tmp_path)

    assert main(["--dry-run"]) == ExitCode.OK
    assert capsys.readouterr().out == "Nothing to bump.\n"


class BrokenClient:
    """Looks like PyPIClient from outside, so its arguments go unused; every lookup fails."""

    def __init__(self, client: httpx.Client) -> None:
        self.client = client

    def latest(self, name: str) -> str:
        raise httpx.ConnectError("no internet")


def test_network_error_exit_3(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    (tmp_path / "pyproject.toml").write_text('[project]\ndependencies = ["httpx>=0.27"]\n')
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr("uplock.PyPIClient", BrokenClient)

    assert main(["--dry-run"]) == ExitCode.NETWORK_ERROR
    assert "cannot reach PyPI" in capsys.readouterr().err
