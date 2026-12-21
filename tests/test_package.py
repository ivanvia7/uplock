from collections.abc import Mapping
from pathlib import Path

import httpx
import pytest

from uplock import ExitCode, format_bumps, main
from uplock.repo import TESTS

LOCAL_ONLY = """
[project]
dependencies = ["mylib>=1"]

[tool.uv.sources]
mylib = { path = "../mylib" }
"""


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


def test_nothing_to_bump_skips_the_branch(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    (tmp_path / "pyproject.toml").write_text(LOCAL_ONLY)
    monkeypatch.chdir(tmp_path)

    assert main([]) == ExitCode.OK
    assert capsys.readouterr().out == "Nothing to bump.\n"


class FixedClient:
    """Looks like PyPIClient; every package's newest version is 0.28.1."""

    def __init__(self, client: httpx.Client) -> None:
        self.client = client

    def latest(self, name: str) -> str:
        return "0.28.1"


class FailingTestsRunner:
    """Looks like SubprocessRunner; git and uv lock pass, the repo's tests fail."""

    def __init__(self, environ: Mapping[str, str]) -> None:
        self.environ = environ

    def run(self, command: list[str], cwd: Path) -> bool:
        return command != TESTS


def test_failed_tests_exit_1(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    (tmp_path / "pyproject.toml").write_text('[project]\ndependencies = ["httpx>=0.27"]\n')
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr("uplock.PyPIClient", FixedClient)
    monkeypatch.setattr("uplock.SubprocessRunner", FailingTestsRunner)

    assert main([]) == ExitCode.TESTS_FAILED
    assert "tests failed on branch uplock/upgrade" in capsys.readouterr().err


def test_format_bumps() -> None:
    bumps = {"httpx>=0.27": "httpx>=0.29.0", "rich>=13": "rich>=14.1.0"}

    assert format_bumps(bumps) == "httpx>=0.27 -> httpx>=0.29.0\nrich>=13 -> rich>=14.1.0"


def test_format_no_bumps() -> None:
    assert format_bumps({}) == "Nothing to bump."
