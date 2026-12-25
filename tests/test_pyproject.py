import pytest
import tomlkit

from uplock.pyproject import (
    apply_upgrades,
    plan_file,
    plan_upgrades,
    read_dependencies,
    read_sources,
)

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


UPGRADED = """[project]
dependencies = ["httpx>=0.28.1"]

[project.optional-dependencies]
docs = ["mkdocs>=1.6"]

[dependency-groups]
dev = ["pytest>=9.2", {include-group = "lint"}]
lint = ["ruff"]
"""


def test_apply_upgrades_changes_only_the_upgraded_specifiers() -> None:
    upgrades = {"httpx>=0.27": "httpx>=0.28.1", "pytest>=8": "pytest>=9.2"}

    assert apply_upgrades(TEXT, upgrades) == UPGRADED


class FakeSource:
    def __init__(self, versions: dict[str, str]) -> None:
        self.versions = versions

    def latest(self, name: str) -> str:
        return self.versions[name]


def test_unsupported_pins_skip_version_lookup() -> None:
    notes: list[str] = []
    pins = ["demo==1.*", "legacy===custom"]

    assert plan_upgrades(pins, set(), FakeSource({}), notes) == {}
    assert notes == [f"skipping {pin}: unsupported version pin" for pin in pins]


def test_plan_upgrades() -> None:
    source = FakeSource({"httpx": "0.28.1", "rich": "13.0", "ruff": "0.5"})
    specifiers = [
        "httpx>=0.27",
        "rich>=13.0",
        "ruff<0.4",
        "mylib @ git+https://x/mylib",
        "local>=1",
    ]

    assert plan_upgrades(specifiers, {"local"}, source) == {"httpx>=0.27": "httpx>=0.28.1"}


PROJECT = """
[project]
dependencies = ["httpx>=0.27", "mylib>=1"]

[tool.uv.sources]
mylib = { path = "../mylib" }
"""


def test_plan_file() -> None:
    source = FakeSource({"httpx": "0.28.1"})

    assert plan_file(PROJECT, source) == {"httpx>=0.27": "httpx>=0.28.1"}


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ('[tool.uv.sources]\nhttpx = { path = "../httpx" }\n', {"httpx"}),
        ("[tool.uv]\npackage = false\n", set()),
        ("", set()),
        ('[tool.uv.sources]\nMy_Lib = { git = "x" }\n', {"my-lib"}),
    ],
)
def test_read_sources(text: str, expected: set[str]) -> None:
    assert read_sources(text) == expected
