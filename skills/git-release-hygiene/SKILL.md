---
name: git-release-hygiene
description: Pre-push verification checklist preventing secret leaks, build cache commits, and broken cross-platform CI.
metadata:
  promptSignals:
    phrases:
      - 'pre-push check'
      - 'release hygiene'
      - 'clean git history'
    allOf:
      - [git, push, secrets]
---
# Git Release & Pre-Push Hygiene

1. Run `git status --short` and verify `.env`, API keys, `.sqlite`/`.db`, `__pycache__`, and `.ruff_cache` are ignored or absent before staging.
2. Inspect staged diff (`git diff --cached`) to confirm no internal scratch notes, hardcoded credentials, or local machine paths are included.
3. Re-run unit tests and linters after final edits before pushing to remote branches.
