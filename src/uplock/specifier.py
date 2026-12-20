"""Bump the version in one dependency specifier, leaving the rest untouched."""

import re

from packaging.requirements import Requirement
from packaging.utils import canonicalize_name

# Finds the version to bump, in three groups. In "httpx >= 0.27,<1.0":
#   group 1  (>=|==|~=)   the operator: >=, == or ~=           -> ">="
#   group 2  (\s*)        any spaces after it, kept as they are -> " "
#   group 3  ([^,;\s]+)   the version: runs until , ; or space  -> "0.27"
# Only group 3 gets replaced, so ",<1.0" and any "; marker" stay untouched.
LOWER_BOUND = re.compile(r"(>=|==|~=)(\s*)([^,;\s]+)")


def bump_specifier(specifier: str, new_version: str) -> str:
    """Replace the first >=, == or ~= version with new_version, unless an upper bound forbids it."""
    bumped = LOWER_BOUND.sub(
        lambda match: match.group(1) + match.group(2) + new_version, specifier, count=1
    )

    if new_version not in Requirement(bumped).specifier:
        return specifier

    return bumped


def can_bump(specifier: str, sourced: set[str]) -> bool:
    """Say if this dependency comes from PyPI, so uplock may bump it."""
    requirement = Requirement(specifier)

    if requirement.url is not None:
        return False

    return canonicalize_name(requirement.name) not in sourced
