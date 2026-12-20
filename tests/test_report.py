from uplock.report import format_bumps


def test_format_bumps() -> None:
    bumps = {"httpx>=0.27": "httpx>=0.29.0", "rich>=13": "rich>=14.1.0"}

    assert format_bumps(bumps) == "httpx>=0.27 -> httpx>=0.29.0\nrich>=13 -> rich>=14.1.0"


def test_format_no_bumps() -> None:
    assert format_bumps({}) == "Nothing to bump."
