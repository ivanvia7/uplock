import tomlkit

from uplock.pyproject import apply_bumps, read_dependencies

TEXT = """[project]
dependencies = ["httpx>=0.27"]

[project.optional-dependencies]
docs = ["mkdocs>=1.6"]

[dependency-groups]
dev = ["pytest>=8", {include-group = "lint"}]
lint = ["ruff"]
"""

EDGE = """[project]
dependencies = ["httpx[http2]>=0.27", "tomli>=2; python_version < '3.11'"]

[tool.uv.sources]
# local copy while we patch it
rich = { path = "../rich" }

[dependency-groups]
git = ["mylib @ git+https://github.com/me/mylib@v1"]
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


def test_round_trip_keeps_sources_markers_and_extras() -> None:
    assert tomlkit.dumps(tomlkit.parse(EDGE)) == EDGE


BUMPED = """[project]
dependencies = ["httpx>=0.28.1"]

[project.optional-dependencies]
docs = ["mkdocs>=1.6"]

[dependency-groups]
dev = ["pytest>=9.2", {include-group = "lint"}]
lint = ["ruff"]
"""


def test_apply_bumps_changes_only_the_bumped_specifiers() -> None:
    bumps = {"httpx>=0.27": "httpx>=0.28.1", "pytest>=8": "pytest>=9.2"}

    assert apply_bumps(TEXT, bumps) == BUMPED
