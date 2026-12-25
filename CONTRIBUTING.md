# Contributing

Start with the [development commands](README.md#develop). Unit tests use fakes for external services. Integration tests run Git and uv in temporary directories.

For a bug fix, include a small test that fails before the change and passes afterward. Describe what happens to both dependency files, the exit code and any network requests. Use sample data and leave credentials unset.

For a first trial, run the [quickstart](README.md#quickstart-from-source) and tell us whether the preview matches the changes you expected. If a package is missing, include a sanitized requirement and the reason you expected an upgrade.

Report security concerns through [SECURITY.md](SECURITY.md).
