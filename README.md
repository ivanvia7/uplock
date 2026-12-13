# uplock

Upgrade the dependencies of a uv project, relock, run the tests, and open a PR that explains each changelog.

Status: early development, not released.

## Develop

```sh
uv sync
uv run ruff format --check . && uv run ruff check . && uv run mypy --strict src tests && uv run pytest
```
