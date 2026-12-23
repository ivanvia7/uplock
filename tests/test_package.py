from collections.abc import Mapping
from pathlib import Path

import httpx
import pytest

from uplock import ExitCode, format_upgrades, main
from uplock.repo import TESTS
from uplock.result import Result, load_result, save_result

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


def test_dry_run_prints_upgrades(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    (tmp_path / "pyproject.toml").write_text(LOCAL_ONLY)
    monkeypatch.chdir(tmp_path)

    assert main(["--dry-run"]) == ExitCode.OK
    assert capsys.readouterr().out == "Nothing to upgrade.\n"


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


def test_nothing_to_upgrade_skips_the_branch(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    (tmp_path / "pyproject.toml").write_text(LOCAL_ONLY)
    monkeypatch.chdir(tmp_path)

    assert main([]) == ExitCode.OK
    assert capsys.readouterr().out == "Nothing to upgrade.\n"


class FixedClient:
    """Looks like PyPIClient; every package's newest version is 0.28.1."""

    def __init__(self, client: httpx.Client) -> None:
        self.client = client

    def latest(self, name: str) -> str:
        return "0.28.1"

    def links(self, name: str) -> dict[str, str]:
        return {}


class FailingTestsRunner:
    """Tests fail only after upgrading httpx."""

    def __init__(self, environ: Mapping[str, str]) -> None:
        self.environ = environ

    def run(self, command: list[str], cwd: Path) -> bool:
        if command == TESTS:
            file_path = cwd / "pyproject.toml"
            content = file_path.read_text()
            upgraded = "httpx>=0.28.1" in content

            return not upgraded

        return True


def test_failed_tests_exit_1(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    (tmp_path / "pyproject.toml").write_text('[project]\ndependencies = ["httpx>=0.27"]\n')
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr("uplock.PyPIClient", FixedClient)
    monkeypatch.setattr("uplock.SubprocessRunner", FailingTestsRunner)

    assert main([]) == ExitCode.TESTS_FAILED
    assert "tests failed on branch uplock/upgrade" in capsys.readouterr().err


def test_format_upgrades() -> None:
    upgrades = {"httpx>=0.27": "httpx>=0.29.0", "rich>=13": "rich>=14.1.0"}

    assert format_upgrades(upgrades) == "httpx>=0.27 -> httpx>=0.29.0\nrich>=13 -> rich>=14.1.0"


def test_format_no_upgrades() -> None:
    assert format_upgrades({}) == "Nothing to upgrade."


class BrokenBaselineRunner(FailingTestsRunner):
    def run(self, command: list[str], cwd: Path) -> bool:
        assert command == TESTS
        return False


def test_broken_baseline_exit_2(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    file_path = tmp_path / "pyproject.toml"
    file_path.write_text('[project]\ndependencies = ["httpx>=0.27"]\n')
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr("uplock.PyPIClient", FixedClient)
    monkeypatch.setattr("uplock.SubprocessRunner", BrokenBaselineRunner)

    assert main([]) == ExitCode.USAGE_ERROR
    assert "tests must pass before upgrading" in capsys.readouterr().err


@pytest.mark.parametrize(
    "index_config",
    [
        '[[tool.uv.index]]\nurl = "https://packages.example/simple"',
        '[tool.uv]\nindex-url = "https://packages.example/simple"',
        '[tool.uv]\nextra-index-url = ["https://packages.example/simple"]',
    ],
)
@pytest.mark.parametrize("argv", [[], ["--dry-run"]])
def test_custom_index_exit_2_before_lookup(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    index_config: str,
    argv: list[str],
) -> None:
    project = '[project]\ndependencies = ["internal-package>=1"]\n'
    (tmp_path / "pyproject.toml").write_text(project + index_config)
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr("uplock.PyPIClient", BrokenClient)

    assert main(argv) == ExitCode.USAGE_ERROR
    assert "custom uv indexes are not supported" in capsys.readouterr().err


def test_pr_without_settings_exit_2(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.delenv("UPLOCK_GITHUB_TOKEN", raising=False)
    monkeypatch.delenv("UPLOCK_GITHUB_REPOSITORY", raising=False)

    assert main(["--pr"]) == ExitCode.USAGE_ERROR
    assert "a PR needs UPLOCK_GITHUB_TOKEN" in capsys.readouterr().err


class PassingRunner(FailingTestsRunner):
    def run(self, command: list[str], cwd: Path) -> bool:
        return True


def fake_open_or_update(web: httpx.Client, repo: str, title: str, body: str) -> str:
    assert web.headers["Authorization"] == "Bearer fake-token"
    assert "httpx>=0.27 -> httpx>=0.28.1" in body

    return f"https://github.com/{repo}/pull/1"


def prepare_pr_run(folder: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    (folder / "pyproject.toml").write_text('[project]\ndependencies = ["httpx>=0.27"]\n')
    monkeypatch.chdir(folder)
    monkeypatch.setenv("UPLOCK_GITHUB_TOKEN", "fake-token")
    monkeypatch.setenv("UPLOCK_GITHUB_REPOSITORY", "me/app")
    monkeypatch.setattr("uplock.PyPIClient", FixedClient)
    monkeypatch.setattr("uplock.open_or_update", fake_open_or_update)


def test_pr_prints_the_link(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    prepare_pr_run(tmp_path, monkeypatch)
    monkeypatch.setattr("uplock.SubprocessRunner", PassingRunner)

    assert main(["--pr"]) == ExitCode.OK
    assert "Pull request: https://github.com/me/app/pull/1" in capsys.readouterr().out


class FailingPushRunner(FailingTestsRunner):
    def run(self, command: list[str], cwd: Path) -> bool:
        return "push" not in command


def test_failed_push_exit_2(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    prepare_pr_run(tmp_path, monkeypatch)
    monkeypatch.setattr("uplock.SubprocessRunner", FailingPushRunner)

    assert main(["--pr"]) == ExitCode.USAGE_ERROR
    assert "this command failed: git push" in capsys.readouterr().err


def test_save_writes_the_result_and_reads_no_changelogs(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    (tmp_path / "pyproject.toml").write_text('[project]\ndependencies = ["httpx>=0.27"]\n')
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr("uplock.PyPIClient", FixedClient)
    monkeypatch.setattr("uplock.SubprocessRunner", FailingTestsRunner)

    assert main(["--save", "result.json"]) == ExitCode.OK

    saved = load_result(tmp_path / "result.json")
    assert saved == Result(succeeded={}, failed={"httpx>=0.27": "httpx>=0.28.1"})
    assert "What changed" not in capsys.readouterr().out


def test_save_with_nothing_to_upgrade(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    (tmp_path / "pyproject.toml").write_text(LOCAL_ONLY)
    monkeypatch.chdir(tmp_path)

    assert main(["--save", "result.json"]) == ExitCode.OK
    assert load_result(tmp_path / "result.json") == Result(succeeded={}, failed={})


class GitOnlyRunner(FailingTestsRunner):
    def run(self, command: list[str], cwd: Path) -> bool:
        assert command[0] == "git"
        return True


@pytest.mark.parametrize(
    ("failed", "exit_code"),
    [
        ({}, ExitCode.OK),
        ({"rich>=13": "rich>=14.1.0"}, ExitCode.TESTS_FAILED),
    ],
)
def test_publish_opens_the_pr_and_runs_only_git(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    failed: dict[str, str],
    exit_code: ExitCode,
) -> None:
    prepare_pr_run(tmp_path, monkeypatch)
    monkeypatch.setattr("uplock.SubprocessRunner", GitOnlyRunner)
    result = Result(succeeded={"httpx>=0.27": "httpx>=0.28.1"}, failed=failed)
    save_result(tmp_path / "result.json", result)

    assert main(["--publish", "result.json"]) == exit_code
    assert "Pull request: https://github.com/me/app/pull/1" in capsys.readouterr().out


def test_publish_without_a_file_exit_2(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    prepare_pr_run(tmp_path, monkeypatch)

    assert main(["--publish", "result.json"]) == ExitCode.USAGE_ERROR
