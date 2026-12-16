"""Upgrade uv project dependencies and explain the changes."""

import sys

from pydantic import ValidationError

from uplock.exit_codes import ExitCode
from uplock.settings import Settings


def main() -> int:
    """Console entry point; its return value becomes the process exit code"""
    try:
        Settings()
    except ValidationError as error:
        sys.stderr.write(f"uplock: bad setting\n{error}\n")
        return ExitCode.USAGE_ERROR

    return ExitCode.OK
