"""Find the page that says what changed in a package version."""

from typing import Protocol
from urllib.parse import urlsplit

import httpx


def find_repo(links: dict[str, str]) -> str | None:
    """Return owner/repo from the first GitHub link, or None when there is none."""
    for link in links.values():
        url = urlsplit(link)
        parts = url.path.strip("/").split("/")

        if url.hostname != "github.com" or len(parts) < 2:
            continue

        if parts[0] == "sponsors":
            continue

        return f"{parts[0]}/{parts[1]}"

    return None


class RateLimitError(Exception):
    """GitHub takes no more requests from us for now."""


class GitHubClient:
    """Find release pages on GitHub."""

    def __init__(self, client: httpx.Client) -> None:
        self.client = client

    def release(self, repo: str, version: str) -> str | None:
        """Return the link to a version's release page, or None when there is none."""
        for tag in [f"v{version}", version]:
            url = f"https://api.github.com/repos/{repo}/releases/tags/{tag}"
            response = self.client.get(url, follow_redirects=True)

            if response.status_code in (403, 429):
                raise RateLimitError("GitHub takes no more requests for now")

            if response.status_code == 404:
                continue

            response.raise_for_status()
            return str(response.json()["html_url"])

        return None


class ReleaseSource(Protocol):
    """Anything that can find the release page of a version."""

    def release(self, repo: str, version: str) -> str | None: ...


LABELS = ("changelog", "changes", "release notes", "history")


def changelog_link(links: dict[str, str]) -> str | None:
    """Return the changelog link a package lists on PyPI, or None."""
    for label, link in links.items():
        if label.lower() in LABELS:
            return link

    return None


def find_changelog(links: dict[str, str], version: str, source: ReleaseSource) -> str | None:
    """Return the release page, else the package's own changelog link, else None."""
    repo = find_repo(links)

    if repo is not None:
        page = source.release(repo, version)
        if page is not None:
            return page

    return changelog_link(links)
