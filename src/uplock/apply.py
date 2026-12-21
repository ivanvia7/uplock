"""Apply planned bumps on uplock's own branch, relock, and run the repo's tests."""

from pathlib import Path

from uplock.branch import start_branch
from uplock.pyproject import apply_bumps
from uplock.runner import Runner

LOCK = ["uv", "lock"]
TESTS = ["uv", "run", "pytest"]


def apply_and_test(runner: Runner, repo: Path, bumps: dict[str, str]) -> bool:
    """Write the bumps on uplock's branch; return True when uv lock and the tests pass."""
    start_branch(runner, repo)

    pyproject = repo / "pyproject.toml"
    pyproject.write_text(apply_bumps(pyproject.read_text(), bumps))

    return runner.run(LOCK, repo) and runner.run(TESTS, repo)
