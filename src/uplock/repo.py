"""Everything uplock does inside the target repo: branch, write, relock, test, with no secrets."""

import subprocess
from collections.abc import Mapping
from pathlib import Path
from typing import Protocol

from uplock.pyproject import apply_bumps

KEEP = ("PATH", "HOME")


def clean_env(environ: Mapping[str, str]) -> dict[str, str]:
    """Copy only PATH and HOME, so the target's tests never see a token or key."""
    return {name: environ[name] for name in KEEP if name in environ}


class Runner(Protocol):
    """Anything that can run one command in a folder and say if it passed."""

    def run(self, command: list[str], cwd: Path) -> bool: ...


class SubprocessRunner:
    """Run a real command with only PATH and HOME in its environment."""

    def __init__(self, environ: Mapping[str, str]) -> None:
        self.env = clean_env(environ)

    def run(self, command: list[str], cwd: Path) -> bool:
        """Return True when the command exits 0."""
        result = subprocess.run(command, cwd=cwd, env=self.env, check=False)  # noqa: S603

        return result.returncode == 0


BRANCH = "uplock/upgrade"


class BranchError(Exception):
    """git could not create uplock's branch, so nothing may be written."""


def start_branch(runner: Runner, repo: Path) -> None:
    """Create BRANCH in repo and switch to it; raise BranchError if git refuses."""
    if not runner.run(["git", "switch", "-c", BRANCH], repo):
        raise BranchError(f"cannot create branch {BRANCH} in {repo}")


LOCK = ["uv", "lock"]
TESTS = ["uv", "run", "pytest"]


def apply_and_test(runner: Runner, repo: Path, bumps: dict[str, str]) -> bool:
    """Write the bumps on uplock's branch; return True when uv lock and the tests pass."""
    start_branch(runner, repo)

    pyproject = repo / "pyproject.toml"
    pyproject.write_text(apply_bumps(pyproject.read_text(), bumps))

    return runner.run(LOCK, repo) and runner.run(TESTS, repo)
