from pathlib import Path

import pytest

from uplock.result import Result, ResultError, check_originals, load_result, save_result


@pytest.mark.parametrize(
    ("original", "proposed"),
    [
        ("httpx>=0.27", "httpx>=0.01"),
        ("httpx>=0.27", "httpx>=0.27"),
        ("httpx>=0.27", "httpx==0.28"),
        ("httpx>=0.27,<1", "httpx>=0.28"),
        ("httpx[http2]>=0.27", "httpx>=0.28"),
        ("httpx>=0.27; python_version >= '3.11'", "httpx>=0.28"),
        ("demo~=1.4", "demo~=2.1"),
        ("demo==1.*", "demo==2"),
    ],
)
def test_refuse_invalid_version_edit(tmp_path: Path, original: str, proposed: str) -> None:
    path = tmp_path / "result.json"
    save_result(path, Result(succeeded={original: proposed}, failed={}))

    with pytest.raises(ResultError):
        load_result(path)


def test_refuse_local_source_upgrade() -> None:
    project = (
        '[project]\ndependencies = ["demo>=1"]\n[tool.uv.sources]\ndemo = { path = "../demo" }'
    )
    with pytest.raises(ResultError):
        check_originals(Result(succeeded={"demo>=1": "demo>=2"}, failed={}), project)


def test_result_is_the_same_after_save_and_load(tmp_path: Path) -> None:
    path = tmp_path / "result.json"
    result = Result(
        succeeded={"httpx>=0.27": "httpx>=0.28.1", "demo~=1.4": "demo>=1.5.2,<2"},
        failed={"rich>=13": "rich>=14.1.0"},
    )

    save_result(path, result)

    assert load_result(path) == result


@pytest.mark.parametrize(
    "text",
    [
        "not json",
        '{"succeeded": {}, "failed": {"demo>=1": "demo>=0"}}',
        '{"succeeded": {"demo>=1": "demo>=2"}, "failed": {"demo>=1": "demo>=2"}}',
        '{"succeeded": {"httpx>=0.27": "rich>=14"}, "failed": {}}',
        '{"succeeded": {"httpx>=0.27": "httpx @ https://example.org/pkg.whl"}, "failed": {}}',
        '{"succeeded": {}, "failed": {"httpx @ https://example.org/pkg.whl": "httpx>=0.28"}}',
        '{"succeeded": {}, "failed": {"httpx>=0.27": "rich>=14"}}',
        '{"succeeded": {"httpx>=0.27": "@octocat"}, "failed": {}}',
        '{"succeeded": {"httpx>=0.27": "httpx @ https://e.com/\\u001b[2K"}, "failed": {}}',
    ],
)
def test_changed_file_is_refused(tmp_path: Path, text: str) -> None:
    path = tmp_path / "result.json"
    path.write_text(text)

    with pytest.raises(ResultError):
        load_result(path)


def test_save_does_not_replace_a_file_created_during_tests(tmp_path: Path) -> None:
    path = tmp_path / "report.json"
    path.write_text("created during tests")
    with pytest.raises(FileExistsError):
        save_result(path, Result(succeeded={}, failed={}))
    assert path.read_text() == "created during tests"
