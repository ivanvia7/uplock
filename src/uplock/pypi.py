"""Ask a package index for the newest version of a package."""

import time
from typing import Any, Protocol

import httpx


class VersionSource(Protocol):
    """Anything that can tell the newest version of a package."""

    def latest(self, name: str) -> str: ...


class PyPIClient:
    """Read the newest version of a package from pypi.org."""

    def __init__(self, client: httpx.Client, retries: int = 3, backoff: float = 1.0) -> None:
        self.client = client
        self.retries = retries
        self.backoff = backoff

    def latest(self, name: str) -> str:
        """Return the newest version of a package."""
        info = self.info(name)

        return str(info["version"])

    def links(self, name: str) -> dict[str, str]:
        """Return the links a package lists on PyPI."""
        info = self.info(name)
        links: dict[str, str] | None = info["project_urls"]

        if links is None:
            return {}

        return links

    def info(self, name: str) -> dict[str, Any]:
        """Ask pypi.org; on a network error wait 1 s, then 2 s, then give up."""
        url = f"https://pypi.org/pypi/{name}/json"

        for attempt in range(self.retries - 1):
            try:
                return self.fetch(url)
            except httpx.TransportError:
                time.sleep(self.backoff * 2**attempt)

        return self.fetch(url)

    def fetch(self, url: str) -> dict[str, Any]:
        """Make one request and return the info part of the JSON."""
        response = self.client.get(url)
        response.raise_for_status()

        info: dict[str, Any] = response.json()["info"]
        return info
