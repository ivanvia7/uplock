"""Exit codes uplock returns, so CI can tell a failed test from a network error."""

from enum import IntEnum


class ExitCode(IntEnum):
    """Process exit status; scripts and CI read this number."""

    OK = 0
    TESTS_FAILED = 1
    USAGE_ERROR = 2
    NETWORK_ERROR = 3
