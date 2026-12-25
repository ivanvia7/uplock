# uplock

Upgrade the dependencies of a uv project, relock, run the tests, and open a PR that explains each changelog.

Status: early development, not released. Days 1 to 10 of 11 are done: upgrades, rollback, changelogs, pull request and GitHub Action work.

## Usage

> [!WARNING]
> **Run `uplock --pr` only in repositories whose code and tests you trust.**
> Uplock holds your GitHub write token and any configured Anthropic key while it runs the project's tests.
> It passes only `PATH` and `HOME` to test commands, but they still run as your user.
> Depending on your system, malicious code could read credentials from the parent process or files in your home directory.
> To preview upgrades without running project tests, use `uplock --dry-run` with credentials unset.

Run inside a uv project that uses pytest:

```sh
uplock --dry-run  # print the upgrades, change nothing
uplock            # upgrade and test on the branch uplock/upgrade
uplock --pr       # also push the branch and open or update one pull request

uplock --save result.json     # upgrade and test, then save the result; needs no secrets
uplock --publish result.json  # validate only; publishing is paused
```

`--pr` needs `UPLOCK_GITHUB_TOKEN` and `UPLOCK_GITHUB_REPOSITORY` (`owner/name`).

`UPLOCK_ANTHROPIC_API_KEY` is optional. With it, changelog text is sent to Anthropic and Claude explains each one. Without it, uplock prints only the links.

### Exit codes

| Code | Meaning |
|---|---|
| 0 | The command completed. With `--save`, this means uplock wrote the report, even if every upgrade failed. |
| 1 | In normal or `--pr` mode, uplock undid at least one upgrade after `uv lock` or tests failed. A failed-only saved result also returns 1 with `--publish`. |
| 2 | Uplock stopped because of a configuration, project, Git or validation error, failing baseline tests, or the publishing pause. |
| 3 | A PyPI lookup or GitHub pull request failed. |

For example, if the original tests pass but the `httpx` upgrade breaks them, `uplock` exits with 1. Running `uplock --save result.json` in the same scenario exits with 0 and writes this report.

```json
{
  "succeeded": {},
  "failed": {"httpx>=0.27": "httpx>=0.28.1"}
}
```

In CI, check the exit code first. After a successful save, inspect `failed` for upgrades that were rolled back. If both objects are empty, there was nothing to upgrade.

## Package sources and privacy

Use uplock only when you can share dependency names with public PyPI. Even `--dry-run` sends names to PyPI to check versions. If you use private packages or cannot confirm which index uv uses, skip the run.

Before planning upgrades, uplock checks these settings in the current directory. A match stops the run with exit code 2 before any PyPI lookup.

| File | Settings that stop the run |
|---|---|
| `pyproject.toml` | `index`, `index-url` or `extra-index-url` under `[tool.uv]`, or a uv workspace |
| `uv.toml` | Top-level `index`, `index-url` or `extra-index-url`. An unreadable or malformed file also stops the run. |

Uplock checks both files when both exist. It skips direct URL dependencies and names listed in `[tool.uv.sources]` when looking up versions.

All modes stop if any of these environment variables has a nonempty value, even if it points to public PyPI.

- `UV_INDEX`, `UV_DEFAULT_INDEX`, `UV_INDEX_URL`, `UV_EXTRA_INDEX_URL`
- `UV_FIND_LINKS`, `UV_CONFIG_FILE`

Uplock does not inspect parent directories, user or system configuration, or other source settings. Passing these checks cannot prove that a dependency is public.

Automated publishing is paused. The test job cannot independently prove that its own lockfile matches the approved upgrades. `--publish` exits with code 2 for successful upgrades before writing files or opening a PR. The Action rejects `mode: publish` before downloading artifacts.

## A real run

uplock upgraded 3 of its own packages in 15.5 seconds and ran its 92 tests 4 times:

| Part | Seconds |
|---|---|
| find the new versions | 0.7 |
| read the changelogs | 0.8 |
| test before the upgrade | 4.5 |
| upgrade and test, one package at a time | 9.5 |

On every push, CI also runs `uplock --dry-run` on 5 public projects: typer, fastapi, starlette, uvicorn and pydantic-settings.

## GitHub Action

```yaml
on:
  schedule:
    - cron: "0 6 * * 1"
  workflow_dispatch:

permissions: {}

jobs:
  test:
    runs-on: ubuntu-latest
    permissions:
      contents: read
    steps:
      - uses: actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1  # v7.0.1
        with:
          persist-credentials: false
      - uses: ivanvia7/uplock@main
        with:
          mode: test
```

The read-only test job uploads `result.json` for review. It does not publish changes.

## Develop

```sh
uv sync
uv run ruff format --check . && uv run ruff check . && uv run mypy --strict src tests && uv run pytest
```
