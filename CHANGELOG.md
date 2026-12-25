# Changelog

## Unreleased

- Preview dependency upgrades, run baseline tests and roll back individual failures.
- Link release notes and optionally summarize the latest release with Claude.
- Create a pull request locally on trusted projects or save a report in a read-only Action.
- Refuse untracked dependency files and staged changes even when the working file matches HEAD.
- Return exit code 2 for missing, unreadable or syntactically invalid project TOML.
- Keep automated publishing paused because saved lockfiles cannot be verified independently.
