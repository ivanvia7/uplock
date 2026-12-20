"""Work out which dependency specifiers to bump."""

from packaging.requirements import Requirement

from uplock.pypi import VersionSource
from uplock.specifier import bump_specifier, can_bump


def plan_bumps(specifiers: list[str], sourced: set[str], source: VersionSource) -> dict[str, str]:
    """Map each specifier that would change to its bumped form."""
    bumps: dict[str, str] = {}

    for specifier in specifiers:
        if not can_bump(specifier, sourced):
            continue

        name = Requirement(specifier).name
        bumped = bump_specifier(specifier, source.latest(name))
        if bumped != specifier:
            bumps[specifier] = bumped

    return bumps
