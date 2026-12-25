import httpx

from uplock.pull_request import open_or_update, pr_body


class FakeGitHub:
    """Answers like GitHub and remembers the one pull request we open."""

    def __init__(self) -> None:
        self.pull_requests: list[dict[str, str]] = []
        self.methods: list[str] = []

    def answer(self, request: httpx.Request) -> httpx.Response:
        self.methods.append(request.method)

        if request.method == "POST":
            self.pull_requests.append({"url": "https://api.github.com/repos/me/app/pulls/1"})

        if request.method in ("POST", "PATCH"):
            return httpx.Response(200, json={"html_url": "https://github.com/me/app/pull/1"})

        if request.url.path == "/repos/me/app":
            return httpx.Response(200, json={"default_branch": "main"})

        return httpx.Response(200, json=self.pull_requests)


def test_second_run_updates_the_same_pull_request() -> None:
    github = FakeGitHub()
    web = httpx.Client(transport=httpx.MockTransport(github.answer))

    first_link = open_or_update(web, "me/app", "Upgrade dependencies", "first text")
    second_link = open_or_update(web, "me/app", "Upgrade dependencies", "second text")

    assert github.methods == ["GET", "GET", "POST", "GET", "PATCH"]
    assert first_link == "https://github.com/me/app/pull/1"
    assert second_link == first_link


def test_body_without_failures_has_no_failed_part() -> None:
    body = pr_body("httpx>=0.27 -> httpx>=0.28.1", "httpx: no changelog found", "")

    assert "httpx>=0.27 -> httpx>=0.28.1" in body
    assert "Not upgraded" not in body


def test_body_labels_latest_release_only() -> None:
    notes = "httpx: https://example.com/releases/0.28.1"
    body = pr_body("httpx>=0.27 -> httpx>=0.28.1", notes, "")

    assert body.index("## Release notes (latest release only)") < body.index(notes)
    assert "check the intervening releases for breaking changes" in body


def test_body_shows_failed_upgrades() -> None:
    body = pr_body("", "", "rich>=13 -> rich>=14.1.0")

    assert "## Not upgraded" in body
    assert "rich>=13 -> rich>=14.1.0" in body
