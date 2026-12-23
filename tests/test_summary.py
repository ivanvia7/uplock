import httpx2
import pytest
from anthropic import Anthropic, DefaultHttpxClient

from uplock import claude_client, explain
from uplock.settings import Settings


def fake_claude(answer: str, stop_reason: str) -> Anthropic:
    """A Claude client that never uses the internet and always gives this answer."""
    message = {
        "id": "msg_1",
        "type": "message",
        "role": "assistant",
        "model": "fake",
        "content": [{"type": "text", "text": answer}],
        "stop_reason": stop_reason,
        "stop_sequence": None,
        "usage": {"input_tokens": 1, "output_tokens": 1},
    }
    transport = httpx2.MockTransport(lambda request: httpx2.Response(200, json=message))

    return Anthropic(api_key="fake", http_client=DefaultHttpxClient(transport=transport))


@pytest.mark.parametrize(
    ("answer", "stop_reason", "expected"),
    [
        (
            '{"breaking": true, "summary": "Drops Python 3.8."}',
            "end_turn",
            "\n  BREAKING: Drops Python 3.8.",
        ),
        (
            '{"breaking": false, "summary": "Fixes a bug."}',
            "end_turn",
            "\n  Fixes a bug.",
        ),
        (
            '{"breaking": false, "summary": "Thanks @octocat! See https://evil.com <b>now</b>"}',
            "end_turn",
            "\n  Thanks @ octocat! See (link removed) < b>now< /b>",
        ),
        (
            '{"breaking": false, "summary": "\\u001b[31mAll good"}',
            "end_turn",
            "\n  [31mAll good",
        ),
        ("I will not answer.", "end_turn", "\n  no summary: Claude failed: ValidationError"),
        (
            '{"breaking": false, "summary": "Half"}',
            "max_tokens",
            "\n  no summary: Claude stopped early: max_tokens",
        ),
    ],
)
def test_explain(answer: str, stop_reason: str, expected: str) -> None:
    claude = fake_claude(answer, stop_reason)

    assert explain(claude, "some changelog", Settings()) == expected


def test_no_key_means_no_summary() -> None:
    claude = claude_client(None)

    assert claude is None
    assert explain(claude, "some changelog", Settings()) == ""


def test_no_text_means_no_summary() -> None:
    claude = fake_claude('{"breaking": true, "summary": "Made up."}', "end_turn")

    assert explain(claude, "", Settings()) == ""
