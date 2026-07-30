---
name: request-changes
description: >
  Request changes on a Bitbucket Cloud pull request by id or URL — marks you as
  requesting changes (a review status others can see). Use when the user asks to
  "request changes on PR <n>", "mark a PR as needs-changes", or "block a PR
  pending fixes" in a Bitbucket-hosted repo (origin remote on bitbucket.org).
  Not for GitHub repos.
---

# Request changes on a Bitbucket Pull Request

Engine: `${CLAUDE_PLUGIN_ROOT}/scripts/bb_request_changes.py` (Python3 stdlib, no deps).

This records **your** review status as "changes requested" on the PR — a visible,
outward-facing action. **Confirm the exact PR with the user before posting.**
To leave specific feedback, add comments in Bitbucket separately; this endpoint
only sets the status.

## Step 1 — Verify this is a Bitbucket repo

Run `git remote get-url origin`. Derive workspace + slug from it
(`git@bitbucket.org:<ws>/<slug>.git` or `https://bitbucket.org/<ws>/<slug>`).
If the host is not `bitbucket.org`, STOP and tell the user this plugin is
Bitbucket-only.

## Step 2 — Get the PR id

Ask for the PR (bare number or Bitbucket PR URL) if not given. The engine parses
both via `--pr-id`.

## Step 3 — Confirm, then request changes

Show the PR id and get explicit confirmation. Preview first with `--dry-run`:

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/bb_request_changes.py" \
  --workspace "<ws>" --slug "<slug>" --pr-id "<id-or-url>" --dry-run
```

On confirmation, run the same command **without** `--dry-run`. The engine posts
the request and prints the resulting status (`changes_requested`). Relay it to
the user.

## Errors

- Non-Bitbucket origin → stop in Step 1.
- Engine exits 1 with a message on stderr. Surface it verbatim:
  - 401/403 → verify the API token has the `pullrequest:write` Bitbucket scope.
  - 404 → the PR id does not exist in this repo (or the token cannot see it).

## Credentials

Same as the other `bb_tool` skills — an Atlassian API token with the Bitbucket
**Pull requests: Write** scope, in `~/.config/bb_tool/config.toml` (keyed by
workspace) or via `BB_EMAIL` / `BB_API_TOKEN` env vars.
