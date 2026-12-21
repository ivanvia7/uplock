"""Read dependency specifiers from pyproject.toml, keeping its exact layout."""

import tomlkit
from packaging.utils import canonicalize_name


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
