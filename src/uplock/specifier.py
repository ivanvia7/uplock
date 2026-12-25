"""Upgrade the version in one dependency specifier, leaving the rest untouched."""

import re

from packaging.requirements import Requirement
from packaging.utils import canonicalize_name
from packaging.version import InvalidVersion, Version

# Finds the version to upgrade, in three groups. In "httpx >= 0.27,<1.0":
#   group 1  (>=|==|~=)   the operator: >=, == or ~=           -> ">="
#   group 2  (\s*)        any spaces after it, kept as they are -> " "
#   group 3  ([^,;)\s]+)  the version: stop before a closing parenthesis too
# Keep trailing constraints and any environment marker untouched.
LOWER_BOUND = re.compile(r"(>=|==|~=)(\s*)([^,;)\s]+)")


def upgrade_specifier(specifier: str, new_version: str) -> str:
    """Raise the first >=, == or ~= version only when the other constraints allow it."""
    package, semicolon, marker = specifier.partition(";")
    match = LOWER_BOUND.search(package)
    if match is None:
        return specifier

    try:
        current = Version(match.group(3))
        candidate = Version(new_version)
        if candidate <= current:
            return specifier
    except InvalidVersion:
        return specifier

    operator, spacing, _ = match.groups()
    if operator == "~=":
        if candidate not in Requirement(specifier).specifier or candidate.local is not None:
            return specifier

        # Changing the number of version parts changes the implicit upper bound of ~=.
        if len(current.release) != len(candidate.release):
            prefix = list(current.release[:-1])
            prefix[-1] += 1
            epoch = f"{current.epoch}!" if current.epoch else ""
            upper = epoch + ".".join(map(str, prefix))
            operator = ">="
            new_version = f"{new_version},<{upper}"

    package = package[: match.start()] + operator + spacing + new_version + package[match.end() :]
    upgraded = package + semicolon + marker

    if candidate not in Requirement(upgraded).specifier:
        return specifier

    return upgraded


def can_upgrade(specifier: str, sourced: set[str]) -> bool:
    """Say if this dependency comes from PyPI, so uplock may upgrade it."""
    requirement = Requirement(specifier)

    if requirement.url is not None:
        return False

    return canonicalize_name(requirement.name) not in sourced
