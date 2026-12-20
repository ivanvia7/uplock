"""Ask a package index for the newest version of a package."""

import time
from typing import Protocol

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
        """Ask pypi.org; on a network error wait 1 s, then 2 s, then give up."""
        url = f"https://pypi.org/pypi/{name}/json"

        for attempt in range(self.retries - 1):
            try:
                return self.fetch(url)
            except httpx.TransportError:
                time.sleep(self.backoff * 2**attempt)

        return self.fetch(url)

    def fetch(self, url: str) -> str:
        """Make one request and pull the version out of the JSON."""
        response = self.client.get(url)
        response.raise_for_status()

        return str(response.json()["info"]["version"])
