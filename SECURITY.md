# Security

Use Uplock only with projects you trust and dependency names you can disclose to PyPI. The [README](README.md#package-sources-and-privacy) lists the settings Uplock checks and the ones it cannot see.

Project tests run as your operating system user. The read-only Action produces a report for review. Treat the report as untrusted input. Never pass it to a privileged workflow that writes files or pushes commits.

## Reporting a concern

Use **Security → Report a vulnerability** on GitHub if available. Otherwise, ask the maintainer for a private channel without disclosing details in a public issue. Include the commit, operating system, affected command and a minimal example using invented package names. Remove credentials, private URLs and identifying data.
