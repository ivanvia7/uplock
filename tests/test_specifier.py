import pytest

from uplock.specifier import can_upgrade, upgrade_specifier


@pytest.mark.parametrize(
    ("specifier", "expected"),
    [
        ("httpx>=0.27", "httpx>=0.28.1"),
        ("httpx==0.27.0", "httpx==0.28.1"),
        ("httpx~=0.27", "httpx~=0.28.1"),
        ("httpx >= 0.27", "httpx >= 0.28.1"),
        ("httpx[http2]>=0.27", "httpx[http2]>=0.28.1"),
        ("httpx>=0.27; python_version >= '3.11'", "httpx>=0.28.1; python_version >= '3.11'"),
        ("httpx>=0.27,<1.0", "httpx>=0.28.1,<1.0"),
        ("httpx!=0.27.1,>=0.27", "httpx!=0.27.1,>=0.28.1"),
        ("httpx<1.0", "httpx<1.0"),
        ("httpx", "httpx"),
        ("colorama; platform_system == 'Windows'", "colorama; platform_system == 'Windows'"),
    ],
)
def test_upgrade_specifier(specifier: str, expected: str) -> None:
    assert upgrade_specifier(specifier, "0.28.1") == expected


def test_upgrade_specifier_keeps_line_when_upper_bound_forbids_version() -> None:
    assert upgrade_specifier("httpx>=0.27,<1", "1.2") == "httpx>=0.27,<1"
    assert upgrade_specifier("httpx>=0.27,<2", "2.0b1") == "httpx>=0.27,<2"


@pytest.mark.parametrize(
    ("specifier", "sourced", "expected"),
    [
        ("httpx>=0.27", set(), True),
        ("httpx>=0.27", {"httpx"}, False),
        ("rich", {"httpx"}, True),
        ("mylib @ git+https://github.com/me/mylib@v1", set(), False),
        ("mylib @ file:///home/me/mylib", set(), False),
        ("mylib @ https://example.com/mylib-1.0.tar.gz", set(), False),
        ("httpx[http2]>=0.27; python_version >= '3.11'", set(), True),
        ("HTTPX>=0.27", {"httpx"}, False),
    ],
)
def test_can_upgrade(specifier: str, sourced: set[str], expected: bool) -> None:
    assert can_upgrade(specifier, sourced) == expected
