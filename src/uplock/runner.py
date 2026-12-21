"""Run commands in the target repo with no secrets in their environment."""

import subprocess
from collections.abc import Mapping
from pathlib import Path
from typing import Protocol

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
