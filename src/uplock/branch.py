"""Put the target repo on uplock's own branch before anything is written."""

from pathlib import Path

from uplock.runner import Runner

BRANCH = "uplock/upgrade"


class BranchError(Exception):
    """git could not create uplock's branch, so nothing may be written."""


def start_branch(runner: Runner, repo: Path) -> None:
    """Create BRANCH in repo and switch to it; raise BranchError if git refuses."""
    if not runner.run(["git", "switch", "-c", BRANCH], repo):
        raise BranchError(f"cannot create branch {BRANCH} in {repo}")
