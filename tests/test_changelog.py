import httpx
import pytest

from uplock import format_changelogs
from uplock.changelog import GitHubClient, find_changelog
from uplock.pypi import PyPIClient
from uplock.settings import Settings

RICH = "https://github.com/Textualize/rich"
HTTPX = "https://github.com/encode/httpx"
SETTINGS = "https://github.com/pydantic/pydantic-settings"
SQLALCHEMY = "https://docs.sqlalchemy.org/latest/changelog/index.html"

RELEASES = {
    "/repos/Textualize/rich/releases/tags/v15.0.0": f"{RICH}/releases/tag/v15.0.0",
    "/repos/encode/httpx/releases/tags/0.29.0": f"{HTTPX}/releases/tag/0.29.0",
    "/repos/pydantic/pydantic-settings/releases/tags/v2.16.4": f"{SETTINGS}/releases/tag/v2.16.4",
}


def fake_github(request: httpx.Request) -> httpx.Response:
    page = RELEASES.get(request.url.path)
    if page is None:
        return httpx.Response(404)

    return httpx.Response(200, json={"html_url": page, "body": "Fixed a bug"})


@pytest.mark.parametrize(
    ("links", "version", "expected"),
    [
        ({"Homepage": RICH}, "15.0.0", f"{RICH}/releases/tag/v15.0.0"),
        ({"Source": HTTPX}, "0.29.0", f"{HTTPX}/releases/tag/0.29.0"),
        (
            {"Funding": "https://github.com/sponsors/samuelcolvin", "Source": SETTINGS},
            "2.16.4",
            f"{SETTINGS}/releases/tag/v2.16.4",
        ),
        (
            {"Changelog": SQLALCHEMY, "Source": "https://github.com/sqlalchemy/sqlalchemy"},
            "2.1.10",
            SQLALCHEMY,
        ),
        ({"Source": "https://github.com/boto/boto3"}, "1.45.6", None),
        ({"Changelog": "https://evil.com\n@octocat"}, "1.0", None),
        ({"Changelog": "http://evil.com/changes"}, "1.0", None),
    ],
)
def test_find_changelog(links: dict[str, str], version: str, expected: str | None) -> None:
    client = httpx.Client(transport=httpx.MockTransport(fake_github))

    changelog = find_changelog(links, version, GitHubClient(client))
    url = changelog.url if changelog else None

    assert url == expected


def fake_limit(request: httpx.Request) -> httpx.Response:
    if request.url.host == "api.github.com":
        return httpx.Response(403)

    info = {"version": "15.0.0", "project_urls": {"Homepage": RICH}}
    return httpx.Response(200, json={"info": info})


def test_rate_limit_becomes_a_note() -> None:
    client = httpx.Client(transport=httpx.MockTransport(fake_limit))
    upgrades = {"rich>=14": "rich>=15.0.0"}

    result = format_changelogs(upgrades, PyPIClient(client), GitHubClient(client), None, Settings())

    assert result == "rich: skipped: GitHub takes no more requests for now"
