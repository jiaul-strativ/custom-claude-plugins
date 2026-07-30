---
name: merge-pr
description: >
  Merge an open Bitbucket Cloud pull request by id or URL. Use when the user asks
  to "merge a PR", "merge pull request <n>", "squash-merge a PR", or "land PR <n>"
  in a Bitbucket-hosted repo (origin remote on bitbucket.org). Supports the
  merge_commit, squash, and fast_forward strategies. Not for GitHub repos.
---

# Merge a Bitbucket Pull Request

Engine: `${CLAUDE_PLUGIN_ROOT}/scripts/bb_merge.py` (Python3 stdlib, no deps).

**Merging writes the PR's commits into the destination branch — it is hard to
undo. ALWAYS confirm the exact PR, strategy, and destination with the user
before the non-dry-run merge.**

## Step 1 — Verify this is a Bitbucket repo

Run `git remote get-url origin`. Derive workspace + slug from it
(`git@bitbucket.org:<ws>/<slug>.git` or `https://bitbucket.org/<ws>/<slug>`).
If the host is not `bitbucket.org`, STOP and tell the user this plugin is
Bitbucket-only.

## Step 2 — Get the PR and merge options

Ask for the PR (bare number or Bitbucket PR URL). Confirm the merge strategy:

- `--strategy merge_commit` (default) — create a merge commit
- `--strategy squash` — squash all commits into one
- `--strategy fast_forward` — fast-forward the destination

Optionally `--close-source` / `--no-close-source` to control the source branch
(omit to keep the PR's existing setting). Consider running the `get-pr` skill
first to show the user the PR state and reviewer approvals before merging.

## Step 3 — Confirm, then merge

Show the PR id, strategy, and destination branch, and get explicit confirmation.
Preview first with `--dry-run`:

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/bb_merge.py" \
  --workspace "<ws>" --slug "<slug>" --pr-id "<id-or-url>" \
  --strategy <merge_commit|squash|fast_forward> \
  [--close-source | --no-close-source] --dry-run
```

On confirmation, run the same command **without** `--dry-run`. The engine merges
and prints the resulting PR summary (state `MERGED`). Relay it to the user.

## Errors

- Non-Bitbucket origin → stop in Step 1.
- Engine exits 1 with a message on stderr. Surface it verbatim:
  - 401/403 → verify the API token has the `pullrequest:write` Bitbucket scope.
  - 404 → the PR id does not exist in this repo (or the token cannot see it).
  - 409 → the PR is not mergeable (merge conflicts or unmet merge checks);
    resolve those and retry.

## Credentials

Same as the other `bb_tool` skills — an Atlassian API token with the Bitbucket
**Pull requests: Write** scope, in `~/.config/bb_tool/config.toml` (keyed by
workspace) or via `BB_EMAIL` / `BB_API_TOKEN` env vars.
