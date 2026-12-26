"""Carry the result of the test job to the publish job in one file."""

from pathlib import Path

from packaging.requirements import Requirement
from pydantic import BaseModel

from uplock.pyproject import read_dependencies, read_sources
from uplock.specifier import LOWER_BOUND, can_upgrade, upgrade_specifier


class Result(BaseModel):
    """Which upgrades worked and which were undone."""

    succeeded: dict[str, str]
    failed: dict[str, str]


class ResultError(Exception):
    """The result file is broken or somebody changed it."""


def save_result(path: Path, result: Result) -> None:
    """Write the result as JSON."""
    # Tests may create the destination after the CLI checks it.
    with path.open("x", encoding="utf-8") as report:
        report.write(result.model_dump_json(indent=2))


def check_requirement(requirement: str) -> Requirement:
    """Parse one printable requirement and refuse direct package URLs."""
    if not requirement.isprintable():
        raise ValueError("hidden character")

    parsed = Requirement(requirement)
    if parsed.url is not None:
        raise ValueError("direct package URLs cannot be upgraded")

    return parsed


def check_originals(result: Result, project: str) -> None:
    """Require every reported starting requirement to exist in the committed project."""
    dependencies = set(read_dependencies(project))
    sourced = read_sources(project)
    for upgrades in (result.succeeded, result.failed):
        for original in upgrades:
            if original not in dependencies:
                raise ResultError("result.json does not match pyproject.toml in Git HEAD")
            if not can_upgrade(original, sourced):
                raise ResultError("result.json changes a dependency with a custom source")


def load_result(path: Path) -> Result:
    """Read the file and check every line, since the target's tests could change it."""
    try:
        result = Result.model_validate_json(path.read_text())
        if result.succeeded.keys() & result.failed.keys():
            raise ValueError("conflicting results for the same dependency")

        for upgrades in (result.succeeded, result.failed):
            for old_requirement, new_requirement in upgrades.items():
                original = check_requirement(old_requirement)
                proposed = check_requirement(new_requirement)
                if original.name != proposed.name:
                    raise ValueError("package name changed")

                match = LOWER_BOUND.search(new_requirement.partition(";")[0])
                if match is None or old_requirement == new_requirement:
                    raise ValueError("missing version upgrade")
                expected = upgrade_specifier(old_requirement, match.group(3))
                if new_requirement != expected:
                    raise ValueError("invalid version edit")
    except ValueError as error:
        raise ResultError(f"cannot trust {path.name}") from error

    return result
