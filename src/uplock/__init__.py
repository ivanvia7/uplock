"""Upgrade uv project dependencies and explain the changes."""

import argparse
import os
import sys
from enum import IntEnum
from pathlib import Path

import httpx
from pydantic import ValidationError

from uplock.pypi import PyPIClient
from uplock.pyproject import plan_file
from uplock.repo import BRANCH, BranchError, SubprocessRunner, apply_and_test
from uplock.settings import Settings


class ExitCode(IntEnum):
    """Process exit status; scripts and CI read this number."""

    OK = 0
    TESTS_FAILED = 1
    USAGE_ERROR = 2
    NETWORK_ERROR = 3


def format_bumps(bumps: dict[str, str]) -> str:
    """One line per bump: the old specifier, an arrow, the new one."""
    if not bumps:
        return "Nothing to bump."

    lines: list[str] = []
    for old, new in bumps.items():
        lines.append(f"{old} -> {new}")

    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    """Console entry point; its return value becomes the process exit code"""
    parser = argparse.ArgumentParser(prog="uplock")
    parser.add_argument("--dry-run", action="store_true", help="print the bumps, change nothing")
    args = parser.parse_args(argv)

    try:
        settings = Settings()
    except ValidationError as error:
        sys.stderr.write(f"uplock: bad setting\n{error}\n")
        return ExitCode.USAGE_ERROR

    text = Path("pyproject.toml").read_text()

    try:
        with httpx.Client(timeout=settings.pypi_timeout_seconds) as client:
            bumps = plan_file(text, PyPIClient(client))
    except httpx.HTTPError as error:
        sys.stderr.write(f"uplock: cannot reach PyPI: {error}\n")
        return ExitCode.NETWORK_ERROR

    sys.stdout.write(format_bumps(bumps) + "\n")
    if args.dry_run or not bumps:
        return ExitCode.OK

    try:
        passed = apply_and_test(SubprocessRunner(os.environ), Path.cwd(), bumps)
    except BranchError as error:
        sys.stderr.write(f"uplock: {error}\n")
        return ExitCode.USAGE_ERROR

    if not passed:
        sys.stderr.write(f"uplock: uv lock or the tests failed on branch {BRANCH}\n")
        return ExitCode.TESTS_FAILED

    return ExitCode.OK
