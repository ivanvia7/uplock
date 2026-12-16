import pytest

from uplock import main
from uplock.exit_codes import ExitCode


def test_main_runs() -> None:
    assert main() == ExitCode.OK


def test_bad_setting_exit_2(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("UPLOCK_PYPI_TIMEOUT_SECONDS", "0")

    assert main() == ExitCode.USAGE_ERROR
    captured = capsys.readouterr()
    assert "uplock: bad setting" in captured.err
