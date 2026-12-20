import pytest

from uplock.pyproject import read_sources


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
