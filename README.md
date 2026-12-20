# uplock

Upgrade the dependencies of a uv project, relock, run the tests, and open a PR that explains each changelog.

Status: early development, not released.

## Usage

Run inside a uv project to print the bumps it would make; nothing is changed yet:

```sh
uplock --dry-run
```

Exit codes: 0 ok, 2 bad setting or missing `--dry-run`, 3 PyPI unreachable.

## Develop

```sh
uv sync
uv run ruff format --check . && uv run ruff check . && uv run mypy --strict src tests && uv run pytest
```
