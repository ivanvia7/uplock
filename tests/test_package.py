from collections.abc import Mapping
from pathlib import Path

import httpx
import pytest

from uplock import UV_SOURCE_OVERRIDES, ExitCode, format_upgrades, main
from uplock.repo import TESTS, SubprocessRunner
from uplock.result import Result, load_result, save_result

LOCAL_ONLY = """
[project]
dependencies = ["mylib>=1"]

[tool.uv.sources]
mylib = { path = "../mylib" }
"""


@pytest.fixture(autouse=True)
def clear_source_overrides(monkeypatch: pytest.MonkeyPatch) -> None:
    for variable in UV_SOURCE_OVERRIDES:
        monkeypatch.delenv(variable, raising=False)


def test_bad_setting_exit_2(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("UPLOCK_PYPI_TIMEOUT_SECONDS", "0")

    assert main(["--dry-run"]) == ExitCode.USAGE_ERROR
    captured = capsys.readouterr()
    assert "uplock: bad setting" in captured.err


def test_dry_run_prints_upgrades(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    (tmp_path / "pyproject.toml").write_text(LOCAL_ONLY)
    monkeypatch.chdir(tmp_path)

    assert main(["--dry-run"]) == ExitCode.OK
    assert capsys.readouterr().out == "Nothing to upgrade.\n"


class BrokenClient:
    """Looks like PyPIClient from outside, so its arguments go unused; every lookup fails."""

    def __init__(self, client: httpx.Client) -> None:
        self.client = client

    def latest(self, name: str) -> str:
        raise httpx.ConnectError("no internet")


def test_network_error_exit_3(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    (tmp_path / "pyproject.toml").write_text('[project]\ndependencies = ["httpx>=0.27"]\n')
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr("uplock.PyPIClient", BrokenClient)

    assert main(["--dry-run"]) == ExitCode.NETWORK_ERROR
    assert "cannot reach PyPI" in capsys.readouterr().err


def test_nothing_to_upgrade_skips_the_branch(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    (tmp_path / "pyproject.toml").write_text(LOCAL_ONLY)
    monkeypatch.chdir(tmp_path)

    assert main([]) == ExitCode.OK
    assert capsys.readouterr().out == "Nothing to upgrade.\n"


class FixedClient:
    """Looks like PyPIClient; every package's newest version is 0.28.1."""

    def __init__(self, client: httpx.Client) -> None:
        self.client = client

    def latest(self, name: str) -> str:
        return "0.28.1"

    def links(self, name: str) -> dict[str, str]:
        return {}


def test_dry_run_explains_skipped_pin_and_upgrades_parenthesized_version(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    project = '[project]\ndependencies = ["httpx (>=0.27)", "demo==0.27.*"]\n'
    (tmp_path / "pyproject.toml").write_text(project)
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr("uplock.PyPIClient", FixedClient)

    assert main(["--dry-run"]) == ExitCode.OK
    captured = capsys.readouterr()
    assert "httpx (>=0.27) -> httpx (>=0.28.1)" in captured.out
    assert "skipping demo==0.27.*: unsupported version pin" in captured.err
    assert (tmp_path / "pyproject.toml").read_text() == project


class FailingTestsRunner:
    """Tests fail only after upgrading httpx."""

    def __init__(self, environ: Mapping[str, str]) -> None:
        self.environ = environ

    def run(self, command: list[str], cwd: Path) -> bool:
        if command == TESTS:
            file_path = cwd / "pyproject.toml"
            content = file_path.read_text()
            upgraded = "httpx>=0.28.1" in content

            return not upgraded

        return True


def test_failed_tests_exit_1(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    (tmp_path / "pyproject.toml").write_text('[project]\ndependencies = ["httpx>=0.27"]\n')
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr("uplock.PyPIClient", FixedClient)
    monkeypatch.setattr("uplock.SubprocessRunner", FailingTestsRunner)

    assert main([]) == ExitCode.TESTS_FAILED
    assert "tests failed on branch uplock/upgrade" in capsys.readouterr().err


def test_format_upgrades() -> None:
    upgrades = {"httpx>=0.27": "httpx>=0.29.0", "rich>=13": "rich>=14.1.0"}

    assert format_upgrades(upgrades) == "httpx>=0.27 -> httpx>=0.29.0\nrich>=13 -> rich>=14.1.0"


def test_format_no_upgrades() -> None:
    assert format_upgrades({}) == "Nothing to upgrade."


class BrokenBaselineRunner(FailingTestsRunner):
    def run(self, command: list[str], cwd: Path) -> bool:
        if command == TESTS:
            (cwd / "uv.lock").write_text("new lock\n")

        return command != TESTS


def test_broken_baseline_exit_2(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    file_path = tmp_path / "pyproject.toml"
    file_path.write_text('[project]\ndependencies = ["httpx>=0.27"]\n')
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr("uplock.PyPIClient", FixedClient)
    monkeypatch.setattr("uplock.SubprocessRunner", BrokenBaselineRunner)

    assert main([]) == ExitCode.USAGE_ERROR
    assert "tests must pass before upgrading" in capsys.readouterr().err
    assert not (tmp_path / "uv.lock").exists()


@pytest.fixture
def index_calls(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    calls: list[str] = []

    class RecordingClient(FixedClient):
        def latest(self, name: str) -> str:
            calls.append(name)
            return super().latest(name)

    monkeypatch.setattr("uplock.PyPIClient", RecordingClient)
    return calls


def test_dry_run_records_public_lookup(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, index_calls: list[str]
) -> None:
    (tmp_path / "pyproject.toml").write_text('[project]\ndependencies = ["httpx>=0.28.1"]\n')
    monkeypatch.chdir(tmp_path)

    assert main(["--dry-run"]) == ExitCode.OK
    assert index_calls == ["httpx"]


@pytest.mark.parametrize(
    "index_config",
    [
        '[[tool.uv.index]]\nurl = "https://packages.example/simple"',
        '[tool.uv]\nindex-url = "https://packages.example/simple"',
        '[tool.uv]\nextra-index-url = ["https://packages.example/simple"]',
    ],
)
@pytest.mark.parametrize("argv", [[], ["--dry-run"]])
def test_custom_index_exit_2_before_lookup(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    index_config: str,
    argv: list[str],
    index_calls: list[str],
) -> None:
    project = '[project]\ndependencies = ["internal-package>=1"]\n'
    (tmp_path / "pyproject.toml").write_text(project + index_config)
    monkeypatch.chdir(tmp_path)

    assert main(argv) == ExitCode.USAGE_ERROR
    assert index_calls == []
    assert "custom uv indexes are not supported" in capsys.readouterr().err


@pytest.mark.parametrize("argv", [[], ["--dry-run"]])
@pytest.mark.parametrize(
    "config",
    [
        '[[index]]\nurl = "https://packages.example/simple"\n',
        'index-url = "https://packages.example/simple"\n',
        'extra-index-url = ["https://packages.example/simple"]\n',
        "[[index",
    ],
)
def test_uv_toml_blocks_private_lookup(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    index_calls: list[str],
    argv: list[str],
    config: str,
) -> None:
    project = '[project]\ndependencies = ["internal-package>=1"]\n'
    (tmp_path / "pyproject.toml").write_text(project)
    (tmp_path / "uv.toml").write_text(config)
    monkeypatch.chdir(tmp_path)

    exit_code = main(argv)

    assert index_calls == []
    assert exit_code == ExitCode.USAGE_ERROR


@pytest.mark.parametrize("argv", [[], ["--dry-run"]])
@pytest.mark.parametrize(
    "variable",
    [
        "UV_INDEX",
        "UV_DEFAULT_INDEX",
        "UV_INDEX_URL",
        "UV_EXTRA_INDEX_URL",
        "UV_FIND_LINKS",
        "UV_CONFIG_FILE",
    ],
)
def test_index_environment_blocks_lookup(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    index_calls: list[str],
    capsys: pytest.CaptureFixture[str],
    variable: str,
    argv: list[str],
) -> None:
    (tmp_path / "pyproject.toml").write_text('[project]\ndependencies = ["internal-package>=1"]\n')
    monkeypatch.chdir(tmp_path)
    value = "private.toml" if variable == "UV_CONFIG_FILE" else "https://packages.example/simple"
    monkeypatch.setenv(variable, value)

    exit_code = main(argv)

    assert index_calls == []
    assert exit_code == ExitCode.USAGE_ERROR
    error = capsys.readouterr().err
    assert variable in error
    assert value not in error


def test_uv_toml_without_index_allows_lookup(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, index_calls: list[str]
) -> None:
    (tmp_path / "pyproject.toml").write_text('[project]\ndependencies = ["httpx>=0.28.1"]\n')
    (tmp_path / "uv.toml").write_text("offline = false\n")
    monkeypatch.chdir(tmp_path)

    assert main(["--dry-run"]) == ExitCode.OK
    assert index_calls == ["httpx"]


def test_pr_without_settings_exit_2(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.delenv("UPLOCK_GITHUB_TOKEN", raising=False)
    monkeypatch.delenv("UPLOCK_GITHUB_REPOSITORY", raising=False)

    assert main(["--pr"]) == ExitCode.USAGE_ERROR
    assert "a PR needs UPLOCK_GITHUB_TOKEN" in capsys.readouterr().err


class PassingRunner(FailingTestsRunner):
    def run(self, command: list[str], cwd: Path) -> bool:
        return True


def fake_open_or_update(web: httpx.Client, repo: str, title: str, body: str) -> str:
    assert web.headers["Authorization"] == "Bearer fake-token"
    assert "httpx>=0.27 -> httpx>=0.28.1" in body

    return f"https://github.com/{repo}/pull/1"


def prepare_pr_run(folder: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    (folder / "pyproject.toml").write_text('[project]\ndependencies = ["httpx>=0.27"]\n')
    monkeypatch.chdir(folder)
    monkeypatch.setenv("UPLOCK_GITHUB_TOKEN", "fake-token")
    monkeypatch.setenv("UPLOCK_GITHUB_REPOSITORY", "me/app")
    monkeypatch.setattr("uplock.PyPIClient", FixedClient)
    monkeypatch.setattr("uplock.open_or_update", fake_open_or_update)


def test_pr_prints_the_link(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    prepare_pr_run(tmp_path, monkeypatch)
    monkeypatch.setattr("uplock.SubprocessRunner", PassingRunner)

    assert main(["--pr"]) == ExitCode.OK
    assert "Pull request: https://github.com/me/app/pull/1" in capsys.readouterr().out


class FailingPushRunner(FailingTestsRunner):
    def run(self, command: list[str], cwd: Path) -> bool:
        return "push" not in command


def test_failed_push_exit_2(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    prepare_pr_run(tmp_path, monkeypatch)
    monkeypatch.setattr("uplock.SubprocessRunner", FailingPushRunner)

    assert main(["--pr"]) == ExitCode.USAGE_ERROR
    assert "this command failed: git push" in capsys.readouterr().err


def test_save_writes_the_result_and_reads_no_changelogs(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    (tmp_path / "pyproject.toml").write_text('[project]\ndependencies = ["httpx>=0.27"]\n')
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr("uplock.PyPIClient", FixedClient)
    monkeypatch.setattr("uplock.SubprocessRunner", FailingTestsRunner)

    assert main(["--save", "result.json"]) == ExitCode.OK

    saved = load_result(tmp_path / "result.json")
    assert saved == Result(succeeded={}, failed={"httpx>=0.27": "httpx>=0.28.1"})
    assert "What changed" not in capsys.readouterr().out


def test_save_with_nothing_to_upgrade(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    (tmp_path / "pyproject.toml").write_text(LOCAL_ONLY)
    monkeypatch.chdir(tmp_path)

    assert main(["--save", "result.json"]) == ExitCode.OK
    assert load_result(tmp_path / "result.json") == Result(succeeded={}, failed={})


@pytest.mark.parametrize("lock_contents", [None, "unchanged lock", "updated lock"])
def test_publish_holds_unverified_upgrades(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    lock_contents: str | None,
) -> None:
    prepare_pr_run(tmp_path, monkeypatch)
    monkeypatch.setattr("uplock.SubprocessRunner", lambda *_: pytest.fail("unexpected Git write"))
    monkeypatch.setattr("uplock.read_changelogs", lambda *_: pytest.fail("unexpected lookup"))
    original = '[project]\ndependencies = ["httpx>=0.27", "rich>=13"]\n'
    project = tmp_path / "pyproject.toml"
    project.write_text(original)
    monkeypatch.setattr("uplock.committed_project", lambda repo: original)
    if lock_contents is not None:
        (tmp_path / "uv.lock").write_text(lock_contents)
    result = Result(succeeded={"httpx>=0.27": "httpx>=0.28.1"}, failed={"rich>=13": "rich>=14"})
    save_result(tmp_path / "result.json", result)

    assert main(["--publish", "result.json"]) == ExitCode.USAGE_ERROR
    assert "uv.lock cannot be independently verified" in capsys.readouterr().err
    assert project.read_text() == original


def commit_project(tmp_path: Path) -> None:
    runner = SubprocessRunner({})
    assert runner.run(["git", "init"], tmp_path)
    assert runner.run(["git", "add", "pyproject.toml", "uv.lock"], tmp_path)
    assert runner.run(
        [
            "git",
            "-c",
            "user.name=Test",
            "-c",
            "user.email=test@example.com",
            "commit",
            "-m",
            "original",
        ],
        tmp_path,
    )


@pytest.mark.integration
def test_publish_refuses_unrelated_lock_change(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    prepare_pr_run(tmp_path, monkeypatch)
    project = '[project]\ndependencies = ["httpx>=0.27", "rich>=13"]\n'
    (tmp_path / "pyproject.toml").write_text(project)
    lock = tmp_path / "uv.lock"
    original = (
        'version = 1\n[[package]]\nname = "httpx"\nversion = "0.27.0"\n'
        '[[package]]\nname = "rich"\nversion = "13.9.4"\n'
    )
    lock.write_text(original)
    commit_project(tmp_path)

    expected = original.replace("0.27.0", "0.28.1")
    lock.write_text(expected.replace("13.9.4", "14.1.0"))
    result = Result(succeeded={"httpx>=0.27": "httpx>=0.28.1"}, failed={})
    save_result(tmp_path / "result.json", result)
    monkeypatch.setattr("uplock.SubprocessRunner", lambda *_: pytest.fail("unexpected Git write"))
    monkeypatch.setattr("uplock.read_changelogs", lambda *_: pytest.fail("unexpected lookup"))
    monkeypatch.setattr(
        "uplock.save_and_push", lambda *_: pytest.fail("unverified lock reached push")
    )

    assert main(["--publish", "result.json"]) == ExitCode.USAGE_ERROR


@pytest.mark.integration
@pytest.mark.parametrize("section", ["succeeded", "failed"])
@pytest.mark.parametrize("original", ["rich>=13", "httpx>=0.26"])
def test_publish_checks_git_before_changelogs(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    section: str,
    original: str,
) -> None:
    prepare_pr_run(tmp_path, monkeypatch)
    (tmp_path / "uv.lock").touch()
    commit_project(tmp_path)
    (tmp_path / "pyproject.toml").write_text(f'[project]\ndependencies = ["{original}"]\n')
    result = Result(succeeded={}, failed={})
    upgrades = result.succeeded if section == "succeeded" else result.failed
    upgrades[original] = "rich>=14" if original.startswith("rich") else "httpx>=0.28"
    save_result(tmp_path / "result.json", result)
    monkeypatch.setattr("uplock.read_changelogs", lambda *_: pytest.fail("unexpected lookup"))
    monkeypatch.setattr("uplock.SubprocessRunner", lambda *_: pytest.fail("unexpected Git write"))

    assert main(["--publish", "result.json"]) == ExitCode.USAGE_ERROR
    assert "does not match pyproject.toml in Git HEAD" in capsys.readouterr().err


def test_publish_refuses_unrelated_manifest_edit(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    prepare_pr_run(tmp_path, monkeypatch)
    project = tmp_path / "pyproject.toml"
    original = project.read_text()
    monkeypatch.setattr("uplock.committed_project", lambda repo: original)
    monkeypatch.setattr("uplock.read_changelogs", lambda *_: pytest.fail("unexpected lookup"))
    monkeypatch.setattr("uplock.SubprocessRunner", lambda *_: pytest.fail("unexpected Git write"))
    edited = original + 'description = "local edit"\n'
    project.write_text(edited)
    save_result(
        tmp_path / "result.json", Result(succeeded={"httpx>=0.27": "httpx>=0.28"}, failed={})
    )

    assert main(["--publish", "result.json"]) == ExitCode.USAGE_ERROR
    assert project.read_text() == edited


def test_publish_without_a_file_exit_2(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    prepare_pr_run(tmp_path, monkeypatch)

    assert main(["--publish", "result.json"]) == ExitCode.USAGE_ERROR


@pytest.mark.parametrize("data", [None, b"[project", b"\xff"])
def test_bad_manifest_exits_cleanly(
    data: bytes | None,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.chdir(tmp_path)
    if data is not None:
        (tmp_path / "pyproject.toml").write_bytes(data)
    assert main(["--dry-run"]) == ExitCode.USAGE_ERROR
    assert "pyproject.toml" in capsys.readouterr().err


@pytest.mark.parametrize("filename", ["pyproject.toml", "uv.lock", "result.json", "link.json"])
def test_save_protects_files_before_lookup(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, index_calls: list[str], filename: str
) -> None:
    monkeypatch.chdir(tmp_path)
    project = '[project]\ndependencies = ["httpx>=0.27"]\n'
    Path("pyproject.toml").write_text(project)
    Path("result.json").write_text("previous report")
    Path("link.json").symlink_to("missing")

    assert main(["--save", filename]) == ExitCode.USAGE_ERROR
    assert index_calls == []
    assert Path("pyproject.toml").read_text() == project
    assert Path("result.json").read_text() == "previous report"
    assert not Path("missing").exists()
    assert not Path("uv.lock").exists()


def test_save_refuses_manifest_even_without_upgrades(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    Path("pyproject.toml").write_text(LOCAL_ONLY)
    assert main(["--save", "pyproject.toml"]) == ExitCode.USAGE_ERROR
    assert Path("pyproject.toml").read_text() == LOCAL_ONLY


def test_invalid_requirement_stops_before_lookup(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    index_calls: list[str],
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.chdir(tmp_path)
    Path("pyproject.toml").write_text('[project]\ndependencies = ["httpx>=0.27", "rich>="]\n')
    assert main(["--dry-run"]) == ExitCode.USAGE_ERROR
    assert index_calls == []
    assert "invalid dependency" in capsys.readouterr().err


def test_report_created_after_preflight_is_preserved(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.chdir(tmp_path)
    Path("pyproject.toml").write_text('[project]\ndependencies = ["httpx>=0.28.1"]\n')

    class ReportCreator(FixedClient):
        def latest(self, name: str) -> str:
            Path("result.json").write_text("keep this")
            return super().latest(name)

    monkeypatch.setattr("uplock.PyPIClient", ReportCreator)
    assert main(["--save", "result.json"]) == ExitCode.USAGE_ERROR
    assert Path("result.json").read_text() == "keep this"
    assert "cannot save report" in capsys.readouterr().err
