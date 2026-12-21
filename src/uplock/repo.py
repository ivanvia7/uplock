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


FILES = ("pyproject.toml", "uv.lock")


def snapshot(repo: Path) -> dict[Path, bytes]:
    """Save the exact bytes of pyproject.toml and uv.lock, so a failed run can be undone."""
    paths = [repo / name for name in FILES]

    return {path: path.read_bytes() for path in paths if path.exists()}


def restore(repo: Path, saved: dict[Path, bytes]) -> None:
    """Put pyproject.toml and uv.lock back as they were; delete one that did not exist."""
    for path, content in saved.items():
        path.write_bytes(content)

    for name in FILES:
        path = repo / name
        if path not in saved:
            path.unlink(missing_ok=True)


LOCK = ["uv", "lock"]
TESTS = ["uv", "run", "pytest"]


class BaselineError(Exception):
    """The repo's tests fail before any bump, so uplock cannot judge a bump."""


def check_baseline(runner: Runner, repo: Path) -> None:
    """Run the tests on the untouched repo; raise BaselineError if they are not green."""
    if not runner.run(TESTS, repo):
        raise BaselineError("tests must pass before upgrading; no tests counts as not passing")


def try_bump(runner: Runner, repo: Path, old: str, new: str) -> bool:
    """Write one bump; keep it when uv lock and the tests pass, else put the files back."""
    saved = snapshot(repo)

    pyproject = repo / "pyproject.toml"
    pyproject.write_text(apply_bumps(pyproject.read_text(), {old: new}))

    if runner.run(LOCK, repo) and runner.run(TESTS, repo):
        return True

    restore(repo, saved)
    return False


def apply_and_test(runner: Runner, repo: Path, bumps: dict[str, str]) -> dict[str, str]:
    """Try each bump alone on uplock's branch; return the ones that failed and were undone."""
    start_branch(runner, repo)
    failed: dict[str, str] = {}

    for old, new in bumps.items():
        if not try_bump(runner, repo, old, new):
            failed[old] = new

    return failed
