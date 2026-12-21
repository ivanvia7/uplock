"""Read dependencies from pyproject.toml, plan their bumps, and write them back in place."""

import tomlkit
from packaging.requirements import Requirement
from packaging.utils import canonicalize_name

from uplock.pypi import VersionSource
from uplock.specifier import bump_specifier, can_bump


def read_dependencies(text: str) -> list[str]:
    """Return every specifier in dependencies, optional deps and dependency groups."""
    document = tomlkit.parse(text)
    project = document.get("project", {})
    specifiers = [str(spec) for spec in project.get("dependencies", [])]

    for group in project.get("optional-dependencies", {}).values():
        specifiers += [str(spec) for spec in group]

    for group in document.get("dependency-groups", {}).values():
        specifiers += [str(spec) for spec in group if isinstance(spec, str)]

    return specifiers


def read_sources(text: str) -> set[str]:
    """Return the names of packages uv takes from [tool.uv.sources], in standard form."""
    document = tomlkit.parse(text)
    sources = document.get("tool", {}).get("uv", {}).get("sources", {})

    return {canonicalize_name(name) for name in sources}


def apply_bumps(text: str, bumps: dict[str, str]) -> str:
    """Return the file text with each old specifier swapped for its bumped form."""
    document = tomlkit.parse(text)
    project = document.get("project", {})
    arrays = [project.get("dependencies", [])]
    arrays += project.get("optional-dependencies", {}).values()
    arrays += document.get("dependency-groups", {}).values()

    for array in arrays:
        for index, spec in enumerate(array):
            if isinstance(spec, str) and spec in bumps:
                array[index] = bumps[spec]

    return tomlkit.dumps(document)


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


def plan_file(text: str, source: VersionSource) -> dict[str, str]:
    """Plan the bumps for one pyproject.toml, given its text."""
    specifiers = read_dependencies(text)
    sourced = read_sources(text)

    return plan_bumps(specifiers, sourced, source)


def has_workspace(text: str) -> bool:
    """Check whether this file declares a uv workspace."""
    document = tomlkit.parse(text)
    tool = document.get("tool", {})
    uv = tool.get("uv", {})

    return "workspace" in uv


def has_custom_index(text: str) -> bool:
    """Check for package indexes configured in pyproject.toml."""
    document = tomlkit.parse(text)
    tool = document.get("tool", {})
    uv = tool.get("uv", {})

    return "index" in uv or "index-url" in uv or "extra-index-url" in uv
