"""Upgrade uv project dependencies and explain the changes."""

import argparse
import os
import sys
from enum import IntEnum
from pathlib import Path

import httpx
from packaging.requirements import Requirement
from pydantic import SecretStr, ValidationError

from uplock.changelog import GitHubClient, RateLimitError, find_changelog
from uplock.pypi import PyPIClient
from uplock.pyproject import has_custom_index, has_workspace, plan_file
from uplock.repo import (
    BRANCH,
    BaselineError,
    BranchError,
    SubprocessRunner,
    apply_and_test,
    check_baseline,
)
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


def format_changelogs(bumps: dict[str, str], pypi: PyPIClient, github: GitHubClient) -> str:
    """One line per bump: the package and the page that says what changed."""
    lines: list[str] = []

    for new in bumps.values():
        name = Requirement(new).name

        try:
            page = find_changelog(pypi.links(name), pypi.latest(name), github)
        except (RateLimitError, httpx.HTTPError) as error:
            page = f"skipped: {error}"

        if page is None:
            page = "no changelog found"

        lines.append(f"{name}: {page}")

    return "\n".join(lines)


def github_headers(token: SecretStr | None) -> dict[str, str]:
    """Headers that log us in to GitHub; empty when there is no token."""
    if not token:
        return {}

    return {"Authorization": f"Bearer {token.get_secret_value()}"}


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

    if has_workspace(text):
        sys.stderr.write("uplock: uv workspaces are not supported\n")
        return ExitCode.USAGE_ERROR

    if has_custom_index(text):
        sys.stderr.write("uplock: custom uv indexes are not supported\n")
        return ExitCode.USAGE_ERROR

    try:
        with httpx.Client(timeout=settings.pypi_timeout_seconds) as client:
            bumps = plan_file(text, PyPIClient(client))
    except httpx.HTTPError as error:
        sys.stderr.write(f"uplock: cannot reach PyPI: {error}\n")
        return ExitCode.NETWORK_ERROR

    sys.stdout.write(format_bumps(bumps) + "\n")

    if bumps:
        timeout = settings.pypi_timeout_seconds
        headers = github_headers(settings.github_token)

        with (
            httpx.Client(timeout=timeout) as pypi_web,
            httpx.Client(timeout=timeout, headers=headers) as github_web,
        ):
            changelogs = format_changelogs(bumps, PyPIClient(pypi_web), GitHubClient(github_web))

        sys.stdout.write("\nWhat changed:\n" + changelogs + "\n")

    if args.dry_run or not bumps:
        return ExitCode.OK

    runner = SubprocessRunner(os.environ)
    repo = Path.cwd()

    try:
        check_baseline(runner, repo)
        failed = apply_and_test(runner, repo, bumps)
    except (BaselineError, BranchError) as error:
        sys.stderr.write(f"uplock: {error}\n")
        return ExitCode.USAGE_ERROR

    if failed:
        sys.stderr.write(f"uplock: uv lock or the tests failed on branch {BRANCH}, undid:\n")
        sys.stderr.write(format_bumps(failed) + "\n")
        return ExitCode.TESTS_FAILED

    return ExitCode.OK
