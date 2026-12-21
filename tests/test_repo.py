import os
import sys
from pathlib import Path

import pytest

from uplock.repo import (
    BRANCH,
    LOCK,
    TESTS,
    BranchError,
    SubprocessRunner,
    apply_and_test,
    clean_env,
    start_branch,
)


def test_clean_env_drops_tokens_and_keys() -> None:
    environ = {
        "PATH": "/usr/bin",
        "HOME": "/home/ivan",
        "GITHUB_TOKEN": "ghp_fake",
        "ANTHROPIC_API_KEY": "sk-fake",
    }

    assert clean_env(environ) == {"PATH": "/usr/bin", "HOME": "/home/ivan"}


def test_clean_env_skips_missing_home() -> None:
    environ = {
        "PATH": "/usr/bin",
        "GITHUB_TOKEN": "ghp_fake",
        "ANTHROPIC_API_KEY": "sk-fake",
    }

    assert clean_env(environ) == {"PATH": "/usr/bin"}


def test_subprocess_runner_hides_tokens(tmp_path: Path) -> None:
    runner = SubprocessRunner({"PATH": os.environ["PATH"], "GITHUB_TOKEN": "ghp_fake"})
    check = "import os, sys; sys.exit('GITHUB_TOKEN' in os.environ)"

    assert runner.run([sys.executable, "-c", check], tmp_path)


def test_subprocess_runner_reports_failure(tmp_path: Path) -> None:
    runner = SubprocessRunner({"PATH": os.environ["PATH"]})

    assert not runner.run([sys.executable, "-c", "raise SystemExit(1)"], tmp_path)


class RecordingRunner:
    def __init__(self, passes: bool) -> None:
        self.passes = passes
        self.calls: list[tuple[list[str], Path]] = []

    def run(self, command: list[str], cwd: Path) -> bool:
        self.calls.append((command, cwd))
        return self.passes


def test_start_branch_switches_to_new_branch(tmp_path: Path) -> None:
    runner = RecordingRunner(passes=True)

    start_branch(runner, tmp_path)

    assert runner.calls == [(["git", "switch", "-c", BRANCH], tmp_path)]


def test_start_branch_raises_when_git_fails(tmp_path: Path) -> None:
    runner = RecordingRunner(passes=False)

    with pytest.raises(BranchError):
        start_branch(runner, tmp_path)


SWITCH = ["git", "switch", "-c", BRANCH]
BEFORE = '[project]\ndependencies = ["httpx>=0.27"]\n'
AFTER = '[project]\ndependencies = ["httpx>=0.28.1"]\n'


class FakeRunner:
    def __init__(self, fail_on: list[str] | None = None) -> None:
        self.fail_on = fail_on
        self.commands: list[list[str]] = []

    def run(self, command: list[str], cwd: Path) -> bool:
        self.commands.append(command)
        return command != self.fail_on


def test_apply_and_test_writes_locks_and_tests(tmp_path: Path) -> None:
    (tmp_path / "pyproject.toml").write_text(BEFORE)
    runner = FakeRunner()

    assert apply_and_test(runner, tmp_path, {"httpx>=0.27": "httpx>=0.28.1"})
    assert runner.commands == [SWITCH, LOCK, TESTS]
    assert (tmp_path / "pyproject.toml").read_text() == AFTER


def test_apply_and_test_skips_tests_when_lock_fails(tmp_path: Path) -> None:
    (tmp_path / "pyproject.toml").write_text(BEFORE)
    runner = FakeRunner(fail_on=LOCK)

    assert not apply_and_test(runner, tmp_path, {"httpx>=0.27": "httpx>=0.28.1"})
    assert runner.commands == [SWITCH, LOCK]
