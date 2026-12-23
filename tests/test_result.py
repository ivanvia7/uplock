from pathlib import Path

import pytest

from uplock.result import Result, ResultError, load_result, save_result


def test_result_is_the_same_after_save_and_load(tmp_path: Path) -> None:
    path = tmp_path / "result.json"
    result = Result(
        succeeded={"httpx>=0.27": "httpx>=0.28.1"},
        failed={"rich>=13": "rich>=14.1.0"},
    )

    save_result(path, result)

    assert load_result(path) == result


@pytest.mark.parametrize(
    "text",
    [
        "not json",
        '{"succeeded": {"httpx>=0.27": "@octocat"}, "failed": {}}',
        '{"succeeded": {"httpx>=0.27": "httpx @ https://e.com/\\u001b[2K"}, "failed": {}}',
    ],
)
def test_changed_file_is_refused(tmp_path: Path, text: str) -> None:
    path = tmp_path / "result.json"
    path.write_text(text)

    with pytest.raises(ResultError):
        load_result(path)
