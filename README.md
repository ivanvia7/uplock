# uplock

Upgrade the dependencies of a uv project, relock, run the tests, and open a PR that explains each changelog.

Status: early development, not released. Days 1 to 10 of 11 are done: upgrades, rollback, changelogs, pull request and GitHub Action work.

## Usage

Run inside a uv project that uses pytest:

```sh
uplock --dry-run  # print the upgrades, change nothing
uplock            # upgrade and test on the branch uplock/upgrade
uplock --pr       # also push the branch and open or update one pull request

uplock --save result.json     # upgrade and test, then save the result; needs no secrets
uplock --publish result.json  # open the pull request from that file; runs no tests
```

`--pr` and `--publish` need `UPLOCK_GITHUB_TOKEN` and `UPLOCK_GITHUB_REPOSITORY` (`owner/name`).

`UPLOCK_ANTHROPIC_API_KEY` is optional. With it, changelog text is sent to Anthropic and Claude explains each one. Without it, uplock prints only the links.

Exit codes:

- 0: ok
- 1: at least one upgrade failed `uv lock` or the tests and was undone
- 2: bad setting, unsupported project, tests already failing, or a git command failed
- 3: PyPI or GitHub cannot be reached, or GitHub refused the pull request

## A real run

uplock upgraded 3 of its own packages in 15.5 seconds and ran its 92 tests 4 times:

| Part | Seconds |
|---|---|
| find the new versions | 0.7 |
| read the changelogs | 0.8 |
| test before the upgrade | 4.5 |
| upgrade and test, one package at a time | 9.5 |

On every push, CI also runs `uplock --dry-run` on 5 public projects: typer, fastapi, starlette, uvicorn and pydantic-settings.

Not supported yet: uv workspaces and custom package indexes.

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

  publish:
    needs: test
    runs-on: ubuntu-latest
    permissions:
      contents: write
      pull-requests: write
    steps:
      - uses: actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1  # v7.0.1
      - uses: ivanvia7/uplock@main
        with:
          mode: publish
```

The `test` job runs your tests and never gets a token that can write, or the Claude key. The `publish` job has them, but never runs your code.

The repository must also allow GitHub Actions to create pull requests (Settings, Actions, General).

## Develop

```sh
uv sync
uv run ruff format --check . && uv run ruff check . && uv run mypy --strict src tests && uv run pytest
```
