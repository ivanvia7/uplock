import os
import sys
from pathlib import Path

from uplock.runner import SubprocessRunner, clean_env


def test_clean_env_drops_tokens_and_keys() -> None:
    environ = {
        "PATH": "/usr/bin",
        "HOME": "/home/ivan",
        "GITHUB_TOKEN": "ghp_fake",
        "ANTHROPIC_API_KEY": "sk-fake",
    }

    assert clean_env(environ) == {"PATH": "/usr/bin", "HOME": "/home/ivan"}


def test_clean_env_skips_missing_home() -> None:
    environ = {
        "PATH": "/usr/bin",
        "GITHUB_TOKEN": "ghp_fake",
        "ANTHROPIC_API_KEY": "sk-fake",
    }

    assert clean_env(environ) == {"PATH": "/usr/bin"}


def test_subprocess_runner_hides_tokens(tmp_path: Path) -> None:
    runner = SubprocessRunner({"PATH": os.environ["PATH"], "GITHUB_TOKEN": "ghp_fake"})
    check = "import os, sys; sys.exit('GITHUB_TOKEN' in os.environ)"

    assert runner.run([sys.executable, "-c", check], tmp_path)


def test_subprocess_runner_reports_failure(tmp_path: Path) -> None:
    runner = SubprocessRunner({"PATH": os.environ["PATH"]})

    assert not runner.run([sys.executable, "-c", "raise SystemExit(1)"], tmp_path)
