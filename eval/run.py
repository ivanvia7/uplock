"""Score Claude on 10 real changelogs. It costs money, so run it by hand."""

import json
import sys
from pathlib import Path

import httpx

from uplock import claude_client, github_headers
from uplock.changelog import GitHubClient
from uplock.settings import Settings
from uplock.summary import summarize

settings = Settings()
claude = claude_client(settings.anthropic_api_key)
if claude is None:
    sys.exit("Set UPLOCK_ANTHROPIC_API_KEY first.")

github = GitHubClient(httpx.Client(headers=github_headers(settings.github_token)))
cases = json.loads(Path("eval/changelogs.json").read_text())
right = 0


for case in cases:
    name = f"{case['repo']} {case['version']}"
    changelog = github.release(case["repo"], case["version"])
    if changelog is None:
        sys.exit(f"No release page for {name}.")

    answer = summarize(claude, changelog.text, settings)

    if answer.breaking == case["breaking"]:
        right += 1
        mark = "ok   "
    else:
        mark = "WRONG"

    sys.stdout.write(f"{mark} {name}: breaking={answer.breaking} {answer.summary}\n")

sys.stdout.write(f"\nScore: {right} of {len(cases)}\n")
