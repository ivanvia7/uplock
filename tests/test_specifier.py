import pytest

from uplock.specifier import bump_specifier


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
    ],
)
def test_bump_specifier(specifier: str, expected: str) -> None:
    assert bump_specifier(specifier, "0.28.1") == expected
