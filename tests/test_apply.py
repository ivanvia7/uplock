from pathlib import Path

from uplock.apply import LOCK, TESTS, apply_and_test
from uplock.branch import BRANCH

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
