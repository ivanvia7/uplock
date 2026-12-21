from pathlib import Path

import pytest

from uplock.branch import BRANCH, BranchError, start_branch


class FakeRunner:
    def __init__(self, passes: bool) -> None:
        self.passes = passes
        self.calls: list[tuple[list[str], Path]] = []

    def run(self, command: list[str], cwd: Path) -> bool:
        self.calls.append((command, cwd))
        return self.passes


def test_start_branch_switches_to_new_branch(tmp_path: Path) -> None:
    runner = FakeRunner(passes=True)

    start_branch(runner, tmp_path)

    assert runner.calls == [(["git", "switch", "-c", BRANCH], tmp_path)]


def test_start_branch_raises_when_git_fails(tmp_path: Path) -> None:
    runner = FakeRunner(passes=False)

    with pytest.raises(BranchError):
        start_branch(runner, tmp_path)
