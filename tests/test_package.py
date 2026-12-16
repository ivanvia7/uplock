from uplock import main
from uplock.exit_codes import ExitCode


def test_main_runs() -> None:
    assert main() == ExitCode.OK
