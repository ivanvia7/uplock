"""Carry the result of the test job to the publish job in one file."""

from pathlib import Path

from packaging.requirements import Requirement
from pydantic import BaseModel


class Result(BaseModel):
    """Which upgrades worked and which were undone."""

    succeeded: dict[str, str]
    failed: dict[str, str]


class ResultError(Exception):
    """The result file is broken or somebody changed it."""


def save_result(path: Path, result: Result) -> None:
    """Write the result as JSON."""
    path.write_text(result.model_dump_json(indent=2))


def check_requirement(requirement: str) -> None:
    """Raise ValueError when the text is not one clean line like httpx>=0.28."""
    if not requirement.isprintable():
        raise ValueError("hidden character")

    Requirement(requirement)


def load_result(path: Path) -> Result:
    """Read the file and check every line, since the target's tests could change it."""
    try:
        result = Result.model_validate_json(path.read_text())

        for upgrades in (result.succeeded, result.failed):
            for old_requirement, new_requirement in upgrades.items():
                check_requirement(old_requirement)
                check_requirement(new_requirement)
    except ValueError as error:
        raise ResultError(f"cannot trust {path.name}") from error

    return result
