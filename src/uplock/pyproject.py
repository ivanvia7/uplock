"""Read dependencies from pyproject.toml, plan their upgrades, and write them back in place."""

import tomlkit
from packaging.requirements import Requirement
from packaging.utils import canonicalize_name

from uplock.pypi import VersionSource
from uplock.specifier import can_upgrade, upgrade_specifier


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


def apply_upgrades(text: str, upgrades: dict[str, str]) -> str:
    """Return the file text with each old specifier swapped for its upgraded form."""
    document = tomlkit.parse(text)
    project = document.get("project", {})
    arrays = [project.get("dependencies", [])]
    arrays += project.get("optional-dependencies", {}).values()
    arrays += document.get("dependency-groups", {}).values()

    for array in arrays:
        for index, spec in enumerate(array):
            if isinstance(spec, str) and spec in upgrades:
                array[index] = upgrades[spec]

    return tomlkit.dumps(document)


def plan_upgrades(
    specifiers: list[str], sourced: set[str], source: VersionSource, notes: list[str] | None = None
) -> dict[str, str]:
    """Map each specifier that would change to its upgraded form."""
    upgrades: dict[str, str] = {}

    # Validate the entire manifest before sharing any names with PyPI.
    requirements = [Requirement(specifier) for specifier in specifiers]
    for specifier, requirement in zip(specifiers, requirements, strict=True):
        if not can_upgrade(specifier, sourced):
            continue

        if any(
            rule.operator == "===" or (rule.operator == "==" and rule.version.endswith(".*"))
            for rule in requirement.specifier
        ):
            if notes is not None:
                notes.append(f"skipping {specifier}: unsupported version pin")
            continue

        upgraded = upgrade_specifier(specifier, source.latest(requirement.name))
        if upgraded != specifier:
            upgrades[specifier] = upgraded

    return upgrades


def plan_file(text: str, source: VersionSource, notes: list[str] | None = None) -> dict[str, str]:
    """Plan the upgrades for one pyproject.toml, given its text."""
    specifiers = read_dependencies(text)
    sourced = read_sources(text)

    return plan_upgrades(specifiers, sourced, source, notes)


def has_workspace(text: str) -> bool:
    """Check whether this file declares a uv workspace."""
    document = tomlkit.parse(text)
    tool = document.get("tool", {})
    uv = tool.get("uv", {})

    return "workspace" in uv


def has_custom_index(text: str, *, standalone: bool = False) -> bool:
    """Read index settings at the top of uv.toml or under tool.uv in pyproject.toml."""
    document = tomlkit.parse(text)
    uv = document if standalone else document.get("tool", {}).get("uv", {})

    return "index" in uv or "index-url" in uv or "extra-index-url" in uv
