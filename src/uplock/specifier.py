"""Bump the version in one dependency specifier, leaving the rest untouched."""

import re

# Finds the version to bump, in three groups. In "httpx >= 0.27,<1.0":
#   group 1  (>=|==|~=)   the operator: >=, == or ~=           -> ">="
#   group 2  (\s*)        any spaces after it, kept as they are -> " "
#   group 3  ([^,;\s]+)   the version: runs until , ; or space  -> "0.27"
# Only group 3 gets replaced, so ",<1.0" and any "; marker" stay untouched.
LOWER_BOUND = re.compile(r"(>=|==|~=)(\s*)([^,;\s]+)")


def bump_specifier(specifier: str, new_version: str) -> str:
    """Replace the first >=, == or ~= version with new_version."""
    return LOWER_BOUND.sub(
        lambda match: match.group(1) + match.group(2) + new_version, specifier, count=1
    )
