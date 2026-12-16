import tomlkit

from uplock.pyproject import read_dependencies

TEXT = """[project]
dependencies = ["httpx>=0.27"]

[project.optional-dependencies]
docs = ["mkdocs>=1.6"]

[dependency-groups]
dev = ["pytest>=8", {include-group = "lint"}]
lint = ["ruff"]
"""


def test_pyproject_text() -> None:
    assert read_dependencies(TEXT) == ["httpx>=0.27", "mkdocs>=1.6", "pytest>=8", "ruff"]


def test_empty_file() -> None:
    assert read_dependencies("") == []


MESSY = """# Kept by uplock: comments, spacing and quotes stay as they are.
[project]
name    = "demo"   # aligned on purpose
dependencies = [
    "httpx>=0.27",  # http client
    'rich',
]
"""


def test_round_trip_keeps_every_byte() -> None:
    assert tomlkit.dumps(tomlkit.parse(MESSY)) == MESSY
