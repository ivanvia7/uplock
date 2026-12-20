from uplock.plan import plan_bumps, plan_file


class FakeSource:
    def __init__(self, versions: dict[str, str]) -> None:
        self.versions = versions

    def latest(self, name: str) -> str:
        return self.versions[name]


def test_plan_bumps() -> None:
    source = FakeSource({"httpx": "0.28.1", "rich": "13.0", "ruff": "0.5"})
    specifiers = [
        "httpx>=0.27",
        "rich>=13.0",
        "ruff<0.4",
        "mylib @ git+https://x/mylib",
        "local>=1",
    ]

    assert plan_bumps(specifiers, {"local"}, source) == {"httpx>=0.27": "httpx>=0.28.1"}


PROJECT = """
[project]
dependencies = ["httpx>=0.27", "mylib>=1"]

[tool.uv.sources]
mylib = { path = "../mylib" }
"""


def test_plan_file() -> None:
    source = FakeSource({"httpx": "0.28.1"})

    assert plan_file(PROJECT, source) == {"httpx>=0.27": "httpx>=0.28.1"}
