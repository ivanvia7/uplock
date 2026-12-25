"""Branch, write, relock and test inside the target repository."""

import os
import subprocess
from collections.abc import Mapping
from pathlib import Path
from typing import Protocol

from uplock.pyproject import apply_upgrades

KEEP = ("PATH", "HOME")


def clean_env(environ: Mapping[str, str]) -> dict[str, str]:
    """Limit inherited variables to PATH and HOME. Commands still run as the same user."""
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


def committed_project(repo: Path) -> str:
    """Read the committed manifest even when the test job replaced the working copy."""
    result = subprocess.run(
        ["git", "cat-file", "blob", "HEAD:./pyproject.toml"],  # noqa: S607
        cwd=repo,
        env=clean_env(os.environ),
        capture_output=True,
        check=False,
    )
    if result.returncode:
        raise OSError("cannot read pyproject.toml from Git HEAD")

    return result.stdout.decode("utf-8")


class BranchError(Exception):
    """git could not create uplock's branch, so nothing may be written."""


def start_branch(runner: Runner, repo: Path) -> None:
    """Create BRANCH in repo and switch to it; raise BranchError if git refuses."""
    if not runner.run(["git", "switch", "-c", BRANCH], repo):
        raise BranchError(
            f"cannot create branch {BRANCH}; if it is left from an old run, "
            f"delete it with: git branch -D {BRANCH}"
        )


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


class DirtyFilesError(Exception):
    """The user's own changes in FILES are not committed, so uplock must not touch them."""


def check_clean(runner: Runner, repo: Path) -> None:
    """Raise DirtyFilesError when pyproject.toml or uv.lock differs from the last commit."""
    # A working copy can match HEAD while the index contains a different edit.
    checks = [
        ["git", "diff", "--cached", "--quiet", "HEAD", "--", *FILES],
        ["git", "diff", "--quiet", "--", *FILES],
    ]
    existing = [name for name in FILES if (repo / name).exists()]
    if existing:
        checks.append(["git", "ls-files", "--error-unmatch", "--", *existing])
    if not all(runner.run(command, repo) for command in checks):
        raise DirtyFilesError("commit or stash your changes in pyproject.toml and uv.lock first")


class BaselineError(Exception):
    """The repo's tests fail before any upgrade, so uplock cannot judge a upgrade."""


def check_baseline(runner: Runner, repo: Path) -> None:
    """Run the original tests and undo any changes to the dependency files."""
    saved = snapshot(repo)

    try:
        if not runner.run(TESTS, repo):
            raise BaselineError("tests must pass before upgrading; no tests counts as not passing")
    finally:
        restore(repo, saved)


def try_upgrade(runner: Runner, repo: Path, old_requirement: str, new_requirement: str) -> bool:
    """Write one upgrade; keep it when uv lock and the tests pass, else put the files back."""
    saved = snapshot(repo)

    try:
        pyproject = repo / "pyproject.toml"
        pyproject.write_text(
            apply_upgrades(pyproject.read_text(), {old_requirement: new_requirement})
        )

        if runner.run(LOCK, repo) and runner.run(TESTS, repo):
            return True
    except BaseException:
        restore(repo, saved)
        raise

    restore(repo, saved)
    return False


def apply_and_test(runner: Runner, repo: Path, upgrades: dict[str, str]) -> dict[str, str]:
    """Try each upgrade alone on uplock's branch; return the ones that failed and were undone."""
    start_branch(runner, repo)
    failed: dict[str, str] = {}

    for old_requirement, new_requirement in upgrades.items():
        if not try_upgrade(runner, repo, old_requirement, new_requirement):
            failed[old_requirement] = new_requirement

    return failed


class PushError(Exception):
    """git could not save the changes or send them to GitHub."""


def save_and_push(runner: Runner, repo: Path) -> None:
    """Commit the two changed files and push BRANCH, replacing its old version."""
    commands = [
        ["git", "add", *FILES],
        ["git", "commit", "-m", "Upgrade dependencies", "--", *FILES],
        ["git", "push", "--force-with-lease", "origin", BRANCH],
    ]

    for command in commands:
        if not runner.run(command, repo):
            raise PushError(f"this command failed: {' '.join(command)}")
