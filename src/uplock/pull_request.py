"""Open or update the pull request that shows what uplock did."""

import httpx

from uplock.repo import BRANCH


def pr_body(upgraded: str, changelogs: str, failed: str) -> str:
    """Write the text of the pull request; failed is empty when every upgrade worked."""
    parts = [
        "## Upgraded",
        f"```text\n{upgraded}\n```",
        "## Release notes (latest release only)",
        "If you skipped versions, check the intervening releases for breaking changes.",
        changelogs,
    ]

    if failed:
        parts.append("## Not upgraded: uv lock or the tests failed")
        parts.append(f"```text\n{failed}\n```")

    return "\n\n".join(parts)


def find_open(web: httpx.Client, repo: str) -> str | None:
    """Return the API address of uplock's open pull request, or None."""
    owner = repo.split("/")[0]
    response = web.get(
        f"https://api.github.com/repos/{repo}/pulls",
        params={"state": "open", "head": f"{owner}:{BRANCH}"},
    )
    response.raise_for_status()

    found = response.json()
    if not found:
        return None

    return str(found[0]["url"])


def open_or_update(web: httpx.Client, repo: str, title: str, body: str) -> str:
    """Update the open pull request, or open a new one; return its link."""
    open_pull_request = find_open(web, repo)

    if open_pull_request is None:
        about = web.get(f"https://api.github.com/repos/{repo}")
        about.raise_for_status()

        response = web.post(
            f"https://api.github.com/repos/{repo}/pulls",
            json={
                "title": title,
                "body": body,
                "head": BRANCH,
                "base": about.json()["default_branch"],
            },
        )
    else:
        response = web.patch(open_pull_request, json={"title": title, "body": body})

    response.raise_for_status()
    return str(response.json()["html_url"])
