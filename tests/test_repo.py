import os
import sys
from pathlib import Path

import pytest

from uplock.repo import (
    BRANCH,
    FILES,
    LOCK,
    TESTS,
    BranchError,
    DirtyFilesError,
    PushError,
    SubprocessRunner,
    apply_and_test,
    check_clean,
    clean_env,
    save_and_push,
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


def test_target_code_that_prints_its_env_shows_no_secret(
    tmp_path: Path, capfd: pytest.CaptureFixture[str]
) -> None:
    (tmp_path / "print_env.py").write_text("import os\nprint(dict(os.environ))\n")
    environ = {
        "PATH": os.environ["PATH"],
        "UPLOCK_GITHUB_TOKEN": "fake-github-token",
        "UPLOCK_ANTHROPIC_API_KEY": "fake-claude-key",
    }

    assert SubprocessRunner(environ).run([sys.executable, "print_env.py"], tmp_path)

    output = capfd.readouterr().out
    assert "PATH" in output
    assert "fake-" not in output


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

    with pytest.raises(BranchError, match="git branch -D uplock/upgrade"):
        start_branch(runner, tmp_path)


SWITCH = ["git", "switch", "-c", BRANCH]
BEFORE = '[project]\ndependencies = ["httpx>=0.27"]\n'
AFTER = '[project]\ndependencies = ["httpx>=0.28.1"]\n'
UPGRADE = {"httpx>=0.27": "httpx>=0.28.1"}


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

    assert apply_and_test(runner, tmp_path, {"httpx>=0.27": "httpx>=0.28.1"}) == {}
    assert runner.commands == [SWITCH, LOCK, TESTS]
    assert (tmp_path / "pyproject.toml").read_text() == AFTER


def test_apply_and_test_skips_tests_when_lock_fails(tmp_path: Path) -> None:
    (tmp_path / "pyproject.toml").write_text(BEFORE)
    runner = FakeRunner(fail_on=LOCK)

    assert apply_and_test(runner, tmp_path, UPGRADE) == UPGRADE
    assert runner.commands == [SWITCH, LOCK]


def test_apply_and_test_restores_files_when_tests_fail(tmp_path: Path) -> None:
    (tmp_path / "pyproject.toml").write_text(BEFORE)
    (tmp_path / "uv.lock").write_text("old lock\n")
    runner = FakeRunner(fail_on=TESTS)

    assert apply_and_test(runner, tmp_path, UPGRADE) == UPGRADE
    assert (tmp_path / "pyproject.toml").read_text() == BEFORE
    assert (tmp_path / "uv.lock").read_text() == "old lock\n"


class LockMakingRunner(FakeRunner):
    def run(self, command: list[str], cwd: Path) -> bool:
        if command == LOCK:
            (cwd / "uv.lock").write_text("new lock\n")
        return command != TESTS


def test_apply_and_test_removes_new_lock_when_tests_fail(tmp_path: Path) -> None:
    (tmp_path / "pyproject.toml").write_text(BEFORE)
    runner = LockMakingRunner()

    assert apply_and_test(runner, tmp_path, UPGRADE) == UPGRADE
    assert not (tmp_path / "uv.lock").exists()


TWO_DEPS = '[project]\ndependencies = ["httpx>=0.27", "rich>=13"]\n'


class BadHttpxRunner:
    """Tests fail whenever pyproject.toml asks for the new httpx."""

    def run(self, command: list[str], cwd: Path) -> bool:
        if command == LOCK:
            (cwd / "uv.lock").write_bytes((cwd / "pyproject.toml").read_bytes())

        if command == TESTS:
            return "httpx>=0.28.1" not in (cwd / "pyproject.toml").read_text()

        return True


def test_apply_and_test_undoes_only_the_bad_upgrade(tmp_path: Path) -> None:
    (tmp_path / "pyproject.toml").write_text(TWO_DEPS)
    upgrades = {"httpx>=0.27": "httpx>=0.28.1", "rich>=13": "rich>=14.1.0"}

    assert apply_and_test(BadHttpxRunner(), tmp_path, upgrades) == {"httpx>=0.27": "httpx>=0.28.1"}
    assert (tmp_path / "pyproject.toml").read_text() == TWO_DEPS.replace("rich>=13", "rich>=14.1.0")


def test_failed_upgrade_keeps_previous_upgrade(tmp_path: Path) -> None:
    (tmp_path / "pyproject.toml").write_text(TWO_DEPS)
    upgrades = {"rich>=13": "rich>=14.1.0", "httpx>=0.27": "httpx>=0.28.1"}

    failed = apply_and_test(BadHttpxRunner(), tmp_path, upgrades)

    expected = TWO_DEPS.replace("rich>=13", "rich>=14.1.0").encode()
    assert failed == {"httpx>=0.27": "httpx>=0.28.1"}
    assert (tmp_path / "pyproject.toml").read_bytes() == expected
    assert (tmp_path / "uv.lock").read_bytes() == expected


@pytest.mark.integration
def test_real_upgrade(tmp_path: Path) -> None:
    runner = SubprocessRunner(os.environ)

    project = """
[project]
name = "demo"
version = "0.1.0"
requires-python = ">=3.11"
dependencies = ["pytest>=8"]
"""
    (tmp_path / "pyproject.toml").write_text(project)

    test_code = """
from pathlib import Path


def test_demo():
    Path("ran.txt").touch()
"""
    (tmp_path / "test_demo.py").write_text(test_code)

    assert runner.run(["git", "init"], tmp_path)
    failed = apply_and_test(runner, tmp_path, {"pytest>=8": "pytest>=9"})

    assert failed == {}
    assert "pytest>=9" in (tmp_path / "pyproject.toml").read_text()
    assert (tmp_path / "uv.lock").exists()
    assert (tmp_path / "ran.txt").exists()


def test_save_and_push_runs_three_git_commands(tmp_path: Path) -> None:
    runner = RecordingRunner(passes=True)

    save_and_push(runner, tmp_path)

    assert runner.calls == [
        (["git", "add", "pyproject.toml", "uv.lock"], tmp_path),
        (["git", "commit", "-m", "Upgrade dependencies", "--", *FILES], tmp_path),
        (["git", "push", "--force-with-lease", "origin", "uplock/upgrade"], tmp_path),
    ]


def test_save_and_push_stops_at_the_first_failure(tmp_path: Path) -> None:
    runner = RecordingRunner(passes=False)

    with pytest.raises(PushError, match="git add"):
        save_and_push(runner, tmp_path)

    assert len(runner.calls) == 1


def configure_test_author(runner: SubprocessRunner, repo: Path) -> None:
    assert runner.run(["git", "config", "--local", "user.name", "Test"], repo)
    assert runner.run(["git", "config", "--local", "user.email", "test@example.com"], repo)


@pytest.mark.integration
def test_save_and_push_leaves_staged_notes_alone(tmp_path: Path) -> None:
    runner = SubprocessRunner(os.environ)
    repo = tmp_path / "repo"

    assert runner.run(["git", "init", "--bare", "remote.git"], tmp_path)
    assert runner.run(["git", "clone", "remote.git", "repo"], tmp_path)
    configure_test_author(runner, repo)
    start_branch(runner, repo)

    (repo / "pyproject.toml").write_text(BEFORE)
    (repo / "uv.lock").write_text("new lock\n")
    (repo / "notes.txt").write_text("my private notes\n")
    assert runner.run(["git", "add", "notes.txt"], repo)

    save_and_push(runner, repo)

    assert not runner.run(["git", "cat-file", "-e", "HEAD:notes.txt"], repo)


def test_check_clean_raises_on_uncommitted_changes(tmp_path: Path) -> None:
    runner = RecordingRunner(passes=False)

    with pytest.raises(DirtyFilesError, match="commit or stash"):
        check_clean(runner, tmp_path)


@pytest.mark.integration
def test_push_protects_other_writer(tmp_path: Path) -> None:
    runner = SubprocessRunner(os.environ)
    repo = tmp_path / "repo"
    other = tmp_path / "other"

    assert runner.run(["git", "init", "--bare", "remote.git"], tmp_path)

    for folder in (repo, other):
        assert runner.run(["git", "clone", "remote.git", folder.name], tmp_path)
        configure_test_author(runner, folder)
        start_branch(runner, folder)
        (folder / "pyproject.toml").write_text("[project]\n")
        (folder / "uv.lock").write_text(folder.name)

    save_and_push(runner, repo)

    with pytest.raises(PushError, match="git push"):
        save_and_push(runner, other)


class InterruptedRunner(FakeRunner):
    def run(self, command: list[str], cwd: Path) -> bool:
        if command == LOCK:
            raise KeyboardInterrupt

        return True


def test_interrupt_restores_files(tmp_path: Path) -> None:
    (tmp_path / "pyproject.toml").write_text(BEFORE)

    with pytest.raises(KeyboardInterrupt):
        apply_and_test(InterruptedRunner(), tmp_path, UPGRADE)

    assert (tmp_path / "pyproject.toml").read_text() == BEFORE


@pytest.mark.integration
def test_check_clean_protects_local_dependency_files(tmp_path: Path) -> None:
    runner = SubprocessRunner(os.environ)
    assert runner.run(["git", "init"], tmp_path)
    configure_test_author(runner, tmp_path)
    project = tmp_path / "pyproject.toml"
    project.write_text(BEFORE)
    assert runner.run(["git", "add", "pyproject.toml"], tmp_path)
    assert runner.run(["git", "commit", "-m", "baseline"], tmp_path)
    check_clean(runner, tmp_path)

    project.write_text("staged change")
    assert runner.run(["git", "add", "pyproject.toml"], tmp_path)
    project.write_text(BEFORE)
    with pytest.raises(DirtyFilesError):
        check_clean(runner, tmp_path)

    assert runner.run(["git", "add", "pyproject.toml"], tmp_path)
    (tmp_path / "uv.lock").write_text("local only")
    with pytest.raises(DirtyFilesError):
        check_clean(runner, tmp_path)
