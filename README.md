# uplock

[![CI](https://github.com/ivanvia7/uplock/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/ivanvia7/uplock/actions/workflows/ci.yml)

Upgrade a uv project one dependency at a time. Uplock runs pytest before it starts and after each change. If a lock or test fails, it restores the last passing `pyproject.toml` and `uv.lock`, then tries the next upgrade.

![Uplock keeps the Rich upgrade and restores httpx after a deliberately failing test.](docs/uplock-demo.gif)

The CLI can open a pull request from a trusted local project. See [the pull request Uplock opened for its own dependencies](https://github.com/ivanvia7/uplock/pull/1).

The GitHub Action only produces a report. Publishing dependency changes from that report is paused.

## What happens when one upgrade fails?

The demo test deliberately requires httpx 0.27.2. Uplock restores that version and keeps Rich 15.0.0 on `uplock/upgrade`. Running the same example with `--save result.json` produces this report.

```json
{
  "succeeded": {"rich==13.9.4": "rich==15.0.0"},
  "failed": {"httpx==0.27.2": "httpx==0.29.0"}
}
```

Uplock restores only `pyproject.toml` and `uv.lock`. If your tests create or change other files, those changes stay. Review the diff before merging.

## Install the CLI

Use Python 3.11 or later with Git and [uv](https://docs.astral.sh/uv/) on your PATH. In a virtual environment, run:

```sh
python -m pip install uplock
uplock --help
```

From a trusted uv project with public dependencies, run `uplock --dry-run` to preview changes. The preview sends dependency names to PyPI.

## Quickstart from source

You need Python 3.11 or later, Git and [uv](https://docs.astral.sh/uv/). Start with a trusted Git project that uses pytest and public PyPI packages. Run these commands in a shell without Uplock credentials.

```sh
git clone https://github.com/ivanvia7/uplock.git
cd uplock
uv sync --locked
uv run --locked uplock --dry-run
```

That previews Uplock’s own dependencies. To try another project, keep the same shell and run the installed CLI from the target directory.

```sh
UPLOCK="$PWD/.venv/bin/uplock"
cd /path/to/your/project
"$UPLOCK" --dry-run
```

Preview leaves the project files alone. It sends package names to PyPI and can fetch changelogs from GitHub. Read [package sources and privacy](#package-sources-and-privacy) before using it with other projects.

## Running upgrades

Use the CLI from your activated environment or substitute `"$UPLOCK"` for `uplock` below. Commit the dependency files first, including any existing lockfile. Start from the branch you want to upgrade. If `uplock/upgrade` already exists, review its work before starting another run.

> [!WARNING]
> **Use trusted repositories for every mode that runs tests.**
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

Choose a new report filename for each `--save` run. The directory must exist. Uplock refuses existing files, symlinks, and the names `pyproject.toml` and `uv.lock`. If a file appears at that path during the run, Uplock preserves it and exits with code 2. Review the upgrade branch for changes in that case.

`--pr` needs `UPLOCK_GITHUB_TOKEN` and `UPLOCK_GITHUB_REPOSITORY` (`owner/name`).

`UPLOCK_ANTHROPIC_API_KEY` is optional. With it, changelog text is sent to Anthropic and Claude explains each one. Without it, uplock prints only the links.

### Exit codes

| Code | Meaning |
|---|---|
| 0 | The command completed. With `--save`, this means uplock wrote the report, even if every upgrade failed. |
| 1 | In normal or `--pr` mode, uplock undid at least one upgrade after `uv lock` or tests failed. A failed-only saved result also returns 1 with `--publish`. |
| 2 | Uplock stopped because of a configuration, project, Git, report file or validation error, failing baseline tests, or the publishing pause. |
| 3 | A PyPI lookup or GitHub pull request failed. |

For a single upgrade, if the original tests pass but the `httpx` upgrade breaks them, `uplock` exits with 1. Running `uplock --save result.json` in the same scenario exits with 0 and writes this report.

```json
{
  "succeeded": {},
  "failed": {"httpx>=0.27": "httpx>=0.28.1"}
}
```

In CI, check the exit code first. After a successful save, inspect `failed` for upgrades that were rolled back. If both objects are empty, there was nothing to upgrade.

## Which dependencies are considered?

Uplock checks project dependencies, optional dependencies and dependency groups. It considers the latest PyPI version for requirements with `>=`, `==` or `~=`. If that version falls outside the remaining bounds, Uplock skips the change. It does not search older releases for a match. Wildcard and arbitrary pins are skipped. A passing run covers only the tests and environment you used.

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

In an earlier run, Uplock upgraded 3 of its own packages in 15.5 seconds and ran its 92 tests 4 times:

| Part | Seconds |
|---|---|
| find the new versions | 0.7 |
| read the changelogs | 0.8 |
| test before the upgrade | 4.5 |
| upgrade and test, one package at a time | 9.5 |

On every push, CI also runs `uplock --dry-run` on 5 public projects: typer, fastapi, starlette, uvicorn and pydantic-settings.

## GitHub Action

Use this example only where the workflow can access the repository. The example tracks the development branch. Pin a reviewed commit before relying on it in CI.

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
      - uses: ivanvia7/uplock@9fad1830fbf7c1c3c7967404082dd8fba2c6ce3e
        with:
          mode: test
```

The read-only test job uploads `result.json` for review. It does not publish changes.

## Develop

```sh
uv sync --locked
uv run --locked ruff format --check .
uv run --locked ruff check .
uv run --locked mypy --strict src tests
uv run --locked pytest
uv run --locked pytest -m integration --no-cov
```

## Feedback and contributions

Tried the preview? Tell us which upgrade you expected and what you saw. See [Contributing](https://github.com/ivanvia7/uplock/blob/main/CONTRIBUTING.md) for reproduction steps and [Security](https://github.com/ivanvia7/uplock/blob/main/SECURITY.md) for sensitive reports.

[Changelog](https://github.com/ivanvia7/uplock/blob/main/CHANGELOG.md) · [MIT license](https://github.com/ivanvia7/uplock/blob/main/LICENSE)
