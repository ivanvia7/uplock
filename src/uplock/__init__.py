"""Upgrade uv project dependencies and explain the changes."""

import argparse
import os
import sys
import time
from enum import IntEnum
from pathlib import Path

import httpx
from anthropic import Anthropic
from packaging.requirements import InvalidRequirement, Requirement
from pydantic import SecretStr, ValidationError
from tomlkit.exceptions import TOMLKitError

from uplock.changelog import GitHubClient, RateLimitError, find_changelog
from uplock.pull_request import open_or_update, pr_body
from uplock.pypi import PyPIClient
from uplock.pyproject import apply_upgrades, has_custom_index, has_workspace, plan_file
from uplock.repo import (
    BRANCH,
    FILES,
    BaselineError,
    BranchError,
    DirtyFilesError,
    PushError,
    Runner,
    SubprocessRunner,
    apply_and_test,
    check_baseline,
    check_clean,
    committed_project,
    save_and_push,
)
from uplock.result import Result, ResultError, check_originals, load_result, save_result
from uplock.settings import Settings
from uplock.summary import SummaryError, summarize

UV_SOURCE_OVERRIDES = (
    "UV_INDEX",
    "UV_DEFAULT_INDEX",
    "UV_INDEX_URL",
    "UV_EXTRA_INDEX_URL",
    "UV_FIND_LINKS",
    "UV_CONFIG_FILE",
)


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


def read_changelogs(upgrades: dict[str, str], settings: Settings) -> str:
    """Connect to PyPI, GitHub and Claude, and return the text about every upgrade."""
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

    return changelogs


def open_pull_request(runner: Runner, settings: Settings, result: Result, changelogs: str) -> int:
    """Push the branch, open the pull request and print its link."""
    failed_text = format_upgrades(result.failed) if result.failed else ""
    body = pr_body(format_upgrades(result.succeeded), changelogs, failed_text)

    try:
        link = publish(runner, settings, body)
    except PushError as error:
        sys.stderr.write(f"uplock: {error}\n")
        return ExitCode.USAGE_ERROR
    except httpx.HTTPError as error:
        sys.stderr.write(f"uplock: cannot open the pull request: {error}\n")
        return ExitCode.NETWORK_ERROR

    sys.stdout.write(f"\nPull request: {link}\n")
    return ExitCode.OK


def publish_saved(path: Path) -> int:
    """Validate the handoff but refuse to publish without independent lock verification."""
    try:
        result = load_result(path)
        original = committed_project(Path.cwd())
        check_originals(result, original)
        project = Path("pyproject.toml")
        rebuilt = apply_upgrades(original, result.succeeded).encode()
        if project.is_symlink() or project.read_bytes() not in (original.encode(), rebuilt):
            raise ResultError("pyproject.toml contains unrelated changes")
    except (OSError, ResultError, TOMLKitError, UnicodeError) as error:
        sys.stderr.write(f"uplock: {error}\n")
        return ExitCode.USAGE_ERROR

    if not result.succeeded:
        sys.stdout.write("Nothing to publish.\n")
        return ExitCode.TESTS_FAILED if result.failed else ExitCode.OK

    sys.stderr.write("uplock: publishing paused because uv.lock cannot be independently verified\n")
    return ExitCode.USAGE_ERROR


def write_report(path: Path, result: Result) -> ExitCode:
    try:
        save_result(path, result)
    except OSError as error:
        sys.stderr.write(f"uplock: cannot save report: {error}\n")
        return ExitCode.USAGE_ERROR
    return ExitCode.OK


def main(argv: list[str] | None = None) -> int:
    """Console entry point; its return value becomes the process exit code"""
    parser = argparse.ArgumentParser(prog="uplock")
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--dry-run", action="store_true", help="print the upgrades, change nothing")
    modes.add_argument("--pr", action="store_true", help="open or update a pull request")
    modes.add_argument(
        "--save", type=Path, metavar="FILE", help="test, then save the result to a new file"
    )
    modes.add_argument(
        "--publish", type=Path, metavar="FILE", help="validate a saved result (publishing paused)"
    )
    args = parser.parse_args(argv)

    try:
        settings = Settings()
    except ValidationError as error:
        sys.stderr.write(f"uplock: bad setting\n{error}\n")
        return ExitCode.USAGE_ERROR

    if args.pr and not (settings.github_token and settings.github_repository):
        sys.stderr.write("uplock: a PR needs UPLOCK_GITHUB_TOKEN and UPLOCK_GITHUB_REPOSITORY\n")
        return ExitCode.USAGE_ERROR

    for variable in UV_SOURCE_OVERRIDES:
        if os.environ.get(variable):
            sys.stderr.write(f"uplock: cannot verify package sources while {variable} is set\n")
            return ExitCode.USAGE_ERROR

    if args.save:
        try:
            if (
                args.save.name in FILES
                or args.save.exists()
                or args.save.is_symlink()
                or not args.save.parent.is_dir()
            ):
                sys.stderr.write(
                    "uplock: --save requires a new report file in an existing directory, "
                    "separate from pyproject.toml and uv.lock\n"
                )
                return ExitCode.USAGE_ERROR
        except OSError as error:
            sys.stderr.write(f"uplock: cannot check report path: {error}\n")
            return ExitCode.USAGE_ERROR

    if args.publish:
        return publish_saved(args.publish)

    try:
        text = Path("pyproject.toml").read_text(encoding="utf-8")
        workspace = has_workspace(text)
    except (OSError, UnicodeError):
        sys.stderr.write("uplock: cannot read pyproject.toml in the current directory\n")
        return ExitCode.USAGE_ERROR
    except TOMLKitError:
        sys.stderr.write("uplock: invalid TOML in pyproject.toml\n")
        return ExitCode.USAGE_ERROR

    if workspace:
        sys.stderr.write("uplock: uv workspaces are not supported\n")
        return ExitCode.USAGE_ERROR

    try:
        uv_config = Path("uv.toml").read_text(encoding="utf-8")
    except FileNotFoundError:
        uv_config = ""
    except (OSError, UnicodeError):
        sys.stderr.write("uplock: cannot read uv.toml\n")
        return ExitCode.USAGE_ERROR

    try:
        private_index = has_custom_index(uv_config, standalone=True)
    except TOMLKitError:
        sys.stderr.write("uplock: invalid uv.toml\n")
        return ExitCode.USAGE_ERROR

    if private_index or has_custom_index(text):
        sys.stderr.write("uplock: custom uv indexes are not supported\n")
        return ExitCode.USAGE_ERROR

    started = time.perf_counter()

    try:
        with httpx.Client(timeout=settings.pypi_timeout_seconds) as client:
            notes: list[str] = []
            upgrades = plan_file(text, PyPIClient(client), notes)
            for note in notes:
                sys.stderr.write(f"uplock: {note}\n")
    except InvalidRequirement:
        sys.stderr.write("uplock: invalid dependency requirement in pyproject.toml\n")
        return ExitCode.USAGE_ERROR
    except httpx.HTTPError as error:
        sys.stderr.write(f"uplock: cannot reach PyPI: {error}\n")
        return ExitCode.NETWORK_ERROR

    print_time("finding new versions", started)

    sys.stdout.write(format_upgrades(upgrades) + "\n")

    if upgrades and not args.save:
        changelogs = read_changelogs(upgrades, settings)
        sys.stdout.write("\nWhat changed:\n" + changelogs + "\n")

    if args.save and not upgrades:
        return write_report(args.save, Result(succeeded={}, failed={}))

    if args.dry_run or not upgrades:
        return ExitCode.OK

    runner = SubprocessRunner(os.environ)
    repo = Path.cwd()

    started = time.perf_counter()

    try:
        check_clean(runner, repo)
        check_baseline(runner, repo)
        print_time("testing before the upgrade", started)

        started = time.perf_counter()
        failed = apply_and_test(runner, repo, upgrades)
    except (BaselineError, BranchError, DirtyFilesError) as error:
        sys.stderr.write(f"uplock: {error}\n")
        return ExitCode.USAGE_ERROR

    print_time("upgrading and testing", started)

    succeeded: dict[str, str] = {}

    for old_requirement, new_requirement in upgrades.items():
        if old_requirement not in failed:
            succeeded[old_requirement] = new_requirement

    result = Result(succeeded=succeeded, failed=failed)

    if args.save:
        return write_report(args.save, result)

    if args.pr and succeeded:
        exit_code = open_pull_request(runner, settings, result, changelogs)

        if exit_code != ExitCode.OK:
            return exit_code

    if failed:
        sys.stderr.write(f"uplock: uv lock or the tests failed on branch {BRANCH}, undid:\n")
        sys.stderr.write(format_upgrades(failed) + "\n")
        return ExitCode.TESTS_FAILED

    return ExitCode.OK
