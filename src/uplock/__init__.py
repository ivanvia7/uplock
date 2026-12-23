"""Upgrade uv project dependencies and explain the changes."""

import argparse
import os
import sys
import time
from enum import IntEnum
from pathlib import Path

import httpx
from anthropic import Anthropic
from packaging.requirements import Requirement
from pydantic import SecretStr, ValidationError

from uplock.changelog import GitHubClient, RateLimitError, find_changelog
from uplock.pull_request import open_or_update, pr_body
from uplock.pypi import PyPIClient
from uplock.pyproject import has_custom_index, has_workspace, plan_file
from uplock.repo import (
    BRANCH,
    BaselineError,
    BranchError,
    PushError,
    Runner,
    SubprocessRunner,
    apply_and_test,
    check_baseline,
    save_and_push,
)
from uplock.settings import Settings
from uplock.summary import SummaryError, summarize


class ExitCode(IntEnum):
    """Process exit status; scripts and CI read this number."""

    OK = 0
    TESTS_FAILED = 1
    USAGE_ERROR = 2
    NETWORK_ERROR = 3


def format_upgrades(upgrades: dict[str, str]) -> str:
    """One line per upgrade: the old requirement, an arrow, the new one."""
    if not upgrades:
        return "Nothing to upgrade."

    lines: list[str] = []
    for old_requirement, new_requirement in upgrades.items():
        lines.append(f"{old_requirement} -> {new_requirement}")

    return "\n".join(lines)


def claude_client(key: SecretStr | None) -> Anthropic | None:
    """Return a client for Claude, or None when the user gave no key."""
    if not key:
        return None

    return Anthropic(api_key=key.get_secret_value())


def explain(claude: Anthropic | None, text: str, settings: Settings) -> str:
    """Return Claude's line about a changelog, or nothing without a key or a text."""
    if claude is None or not text:
        return ""

    try:
        answer = summarize(claude, text, settings)
    except SummaryError as error:
        return f"\n  no summary: {error}"

    if answer.breaking:
        return f"\n  BREAKING: {answer.summary}"

    return f"\n  {answer.summary}"


def format_changelogs(
    upgrades: dict[str, str],
    pypi: PyPIClient,
    github: GitHubClient,
    claude: Anthropic | None,
    settings: Settings,
) -> str:
    """One line per upgrade: the package and the page that says what changed."""
    lines: list[str] = []

    for new_requirement in upgrades.values():
        name = Requirement(new_requirement).name

        try:
            changelog = find_changelog(pypi.links(name), pypi.latest(name), github)
        except (RateLimitError, httpx.HTTPError) as error:
            lines.append(f"{name}: skipped: {error}")
            continue

        if changelog is None:
            lines.append(f"{name}: no changelog found")
            continue

        summary = explain(claude, changelog.text, settings)
        lines.append(f"{name}: {changelog.url}{summary}")

    return "\n".join(lines)


def github_headers(token: SecretStr | None) -> dict[str, str]:
    """Headers that log us in to GitHub; empty when there is no token."""
    if not token:
        return {}

    return {"Authorization": f"Bearer {token.get_secret_value()}"}


def publish(runner: Runner, settings: Settings, body: str) -> str:
    """Push the branch, open or update its pull request, and return the link."""
    save_and_push(runner, Path.cwd())

    timeout = settings.pypi_timeout_seconds
    headers = github_headers(settings.github_token)

    with httpx.Client(timeout=timeout, headers=headers) as web:
        return open_or_update(web, settings.github_repository, "Upgrade dependencies", body)


def print_time(part: str, started: float) -> None:
    """Show how many seconds one part of the run took."""
    seconds = time.perf_counter() - started
    sys.stderr.write(f"uplock: {part} took {seconds:.1f} s\n")


def main(argv: list[str] | None = None) -> int:
    """Console entry point; its return value becomes the process exit code"""
    parser = argparse.ArgumentParser(prog="uplock")
    parser.add_argument("--dry-run", action="store_true", help="print the upgrades, change nothing")
    parser.add_argument("--pr", action="store_true", help="open or update a pull request")
    args = parser.parse_args(argv)

    try:
        settings = Settings()
    except ValidationError as error:
        sys.stderr.write(f"uplock: bad setting\n{error}\n")
        return ExitCode.USAGE_ERROR

    if args.pr and not (settings.github_token and settings.github_repository):
        sys.stderr.write("uplock: --pr needs UPLOCK_GITHUB_TOKEN and UPLOCK_GITHUB_REPOSITORY\n")
        return ExitCode.USAGE_ERROR

    text = Path("pyproject.toml").read_text()

    if has_workspace(text):
        sys.stderr.write("uplock: uv workspaces are not supported\n")
        return ExitCode.USAGE_ERROR

    if has_custom_index(text):
        sys.stderr.write("uplock: custom uv indexes are not supported\n")
        return ExitCode.USAGE_ERROR

    started = time.perf_counter()

    try:
        with httpx.Client(timeout=settings.pypi_timeout_seconds) as client:
            upgrades = plan_file(text, PyPIClient(client))
    except httpx.HTTPError as error:
        sys.stderr.write(f"uplock: cannot reach PyPI: {error}\n")
        return ExitCode.NETWORK_ERROR

    print_time("finding new versions", started)

    sys.stdout.write(format_upgrades(upgrades) + "\n")

    if upgrades:
        timeout = settings.pypi_timeout_seconds
        headers = github_headers(settings.github_token)

        started = time.perf_counter()

        with (
            httpx.Client(timeout=timeout) as pypi_web,
            httpx.Client(timeout=timeout, headers=headers) as github_web,
        ):
            changelogs = format_changelogs(
                upgrades,
                PyPIClient(pypi_web),
                GitHubClient(github_web),
                claude_client(settings.anthropic_api_key),
                settings,
            )

        print_time("reading changelogs", started)

        sys.stdout.write("\nWhat changed:\n" + changelogs + "\n")

    if args.dry_run or not upgrades:
        return ExitCode.OK

    runner = SubprocessRunner(os.environ)
    repo = Path.cwd()

    started = time.perf_counter()

    try:
        check_baseline(runner, repo)
        print_time("testing before the upgrade", started)

        started = time.perf_counter()
        failed = apply_and_test(runner, repo, upgrades)
    except (BaselineError, BranchError) as error:
        sys.stderr.write(f"uplock: {error}\n")
        return ExitCode.USAGE_ERROR

    print_time("upgrading and testing", started)

    succeeded: dict[str, str] = {}

    for old_requirement, new_requirement in upgrades.items():
        if old_requirement not in failed:
            succeeded[old_requirement] = new_requirement

    if args.pr and succeeded:
        failed_text = format_upgrades(failed) if failed else ""
        body = pr_body(format_upgrades(succeeded), changelogs, failed_text)

        try:
            link = publish(runner, settings, body)
        except PushError as error:
            sys.stderr.write(f"uplock: {error}\n")
            return ExitCode.USAGE_ERROR
        except httpx.HTTPError as error:
            sys.stderr.write(f"uplock: cannot open the pull request: {error}\n")
            return ExitCode.NETWORK_ERROR

        sys.stdout.write(f"\nPull request: {link}\n")

    if failed:
        sys.stderr.write(f"uplock: uv lock or the tests failed on branch {BRANCH}, undid:\n")
        sys.stderr.write(format_upgrades(failed) + "\n")
        return ExitCode.TESTS_FAILED

    return ExitCode.OK
